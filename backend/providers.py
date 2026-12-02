from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from .models import Citation, ModelAnswer

SYSTEM = (
    "You answer questions about one scanned software repository. "
    "Use only the context, including the scan-summary line and dependency or framework import lines. "
    "When the context contains the answer, write about 160 to 220 words in three short paragraphs. "
    "The first paragraph answers the question directly. "
    "The second paragraph walks through the files and line numbers that support it, quoting the important lines. "
    "The third paragraph says how those pieces fit together, and names anything the scan does not show. "
    "If the question asks what the backend is made of and the scan-summary names a language or framework, "
    "explain that in the same three paragraphs, cite the matching lines, and set refused to false. "
    "If the context does not contain the answer, set refused to true and use one short paragraph to say what is missing. "
    "Do not invent files, frameworks, callers, or behavior. "
    "Return one JSON object and no other text: "
    '{"answer": "...", "citations": [{"path": "file", "line": 1}], "refused": false}. '
    "The answer field is plain prose. Every citation path must appear in the context. line is 1-based or null."
)

PROVIDER_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "grok": "XAI_API_KEY",
}


class ProviderError(RuntimeError):
    """The selected model could not be called."""


_GEMINI_DEFAULT = "gemini-3.8-flash"
_RETIRED_GEMINI = {"gemini-2.0-flash", "gemini-2.0-flash-001"}


def _gemini_model_id() -> str:
    """Return the Gemini model id, replacing the retired 2.0 Flash default."""
    raw = os.getenv("GEMINI_MODEL", "").strip()
    if raw.startswith("models/"):
        raw = raw[len("models/") :]
    if not raw or raw in _RETIRED_GEMINI:
        return _GEMINI_DEFAULT
    return raw


def _gemini_answer_text(body: dict) -> str:
    """Use the answer text and skip Gemini thought parts."""
    parts = body["candidates"][0]["content"]["parts"]
    texts = []
    for part in parts:
        if not isinstance(part, dict) or part.get("thought"):
            continue
        text = part.get("text")
        if isinstance(text, str) and text.strip():
            texts.append(text)
    if not texts:
        raise KeyError("text")
    return texts[-1]


def configured_providers() -> list[dict[str, str | bool]]:
    providers = [{"id": "offline", "label": "Evidence excerpts (no chat model)", "configured": True}]
    labels = {"openai": "GPT", "anthropic": "Claude", "gemini": "Gemini", "grok": "Grok"}
    for provider, env_name in PROVIDER_ENV.items():
        providers.append({"id": provider, "label": labels[provider], "configured": bool(os.getenv(env_name, "").strip())})
    return providers


def _post_json(url: str, payload: dict, headers: dict[str, str]) -> dict:
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise ProviderError(f"{exc.code} from the model provider. {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ProviderError("Could not reach the model provider") from exc


def _openai_compatible(base_url: str, env_name: str, model: str, prompt: str) -> str:
    key = os.getenv(env_name, "").strip()
    if not key:
        raise ProviderError(f"Set {env_name} in .env")
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 1200,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
    }
    body = _post_json(f"{base_url}/chat/completions", payload, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError("The model provider returned an unexpected response") from exc


def _complete_remote(provider: str, prompt: str) -> str:
    if provider == "openai":
        return _openai_compatible("https://api.openai.com/v1", "OPENAI_API_KEY", os.getenv("OPENAI_MODEL", "gpt-4o-mini"), prompt)
    if provider == "grok":
        return _openai_compatible("https://api.x.ai/v1", "XAI_API_KEY", os.getenv("XAI_MODEL", "grok-3"), prompt)
    if provider == "anthropic":
        key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if not key:
            raise ProviderError("Set ANTHROPIC_API_KEY in .env")
        body = _post_json(
            "https://api.anthropic.com/v1/messages",
            {
                "model": os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-20241022"),
                "max_tokens": 1200,
                "temperature": 0.2,
                "system": SYSTEM,
                "messages": [{"role": "user", "content": prompt}],
            },
            {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        )
        try:
            return body["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("The model provider returned an unexpected response") from exc
    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key:
            raise ProviderError("Set GEMINI_API_KEY in .env")
        model = _gemini_model_id()
        generation: dict = {"maxOutputTokens": 1200}
        if model.startswith("gemini-3"):
            generation["thinkingConfig"] = {"thinkingLevel": "low"}
        else:
            generation["temperature"] = 0.2
        payload = {
            "contents": [{"parts": [{"text": SYSTEM + "\n\n" + prompt}]}],
            "generationConfig": generation,
        }
        body = _post_json(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
            payload,
            {"Content-Type": "application/json"},
        )
        try:
            return _gemini_answer_text(body)
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("The model provider returned an unexpected response") from exc
    raise ProviderError("Choose offline, openai, anthropic, gemini, or grok")


def parse_model_json(text: str, provider: str, mode: str) -> ModelAnswer:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        try:
            data = json.loads(cleaned[start : end + 1]) if start >= 0 and end > start else {}
        except json.JSONDecodeError:
            data = {}
    if not data:
        return ModelAnswer(answer=text.strip() or "The model returned an empty answer.", provider=provider, refused=False, mode=mode)
    citations = []
    for item in data.get("citations") or []:
        if isinstance(item, dict) and item.get("path"):
            line = item.get("line")
            citations.append(Citation(path=str(item["path"]), line=line if isinstance(line, int) else None))
    return ModelAnswer(
        answer=str(data.get("answer") or "").strip() or "The model returned no answer text.",
        citations=citations,
        provider=provider,
        refused=bool(data.get("refused")),
        mode=mode,
    )


def complete(provider: str, prompt: str, mode: str) -> ModelAnswer:
    if provider == "offline":
        from .ask import offline_answer

        return offline_answer(prompt, mode)
    return parse_model_json(_complete_remote(provider, prompt), provider, mode)
