from __future__ import annotations

import re

from .graph import suggested_test_path
from .models import AnalysisResult, AskResponse, Citation, ModelAnswer
from .providers import ProviderError, complete

STOP = {"the", "and", "for", "with", "this", "that", "what", "how", "does", "use", "used", "from", "are", "all", "about", "repo", "repository"}
TOPIC_TERMS = {
    "database": ["sqlite", "sqlalchemy", "postgres", "postgresql", "mysql", "mongo", "mongodb", "redis", "prisma", "database", "db"],
    "db": ["sqlite", "sqlalchemy", "postgres", "mysql", "mongo", "redis", "prisma", "database"],
    "sql": ["sqlite", "sqlalchemy", "postgres", "mysql", "prisma"],
    "orm": ["prisma", "sqlalchemy", "typeorm", "orm"],
    "gitignore": ["gitignore", ".env", "node_modules", "pycache"],
    "ignore": ["gitignore", ".env", "node_modules"],
    "hidden": ["gitignore", ".env", "node_modules"],
    "backend": ["fastapi", "flask", "django", "express", "backend", "uvicorn", "python", "javascript"],
    "server": ["fastapi", "express", "flask", "uvicorn"],
    "made": ["fastapi", "flask", "django", "express", "uvicorn", "python", "javascript", "typescript", "framework"],
    "built": ["fastapi", "flask", "django", "express", "uvicorn", "python", "javascript", "framework"],
    "stack": ["fastapi", "flask", "django", "express", "uvicorn", "python", "javascript", "framework"],
    "framework": ["fastapi", "flask", "django", "express", "uvicorn"],
}
FRAMEWORKS = ("fastapi", "flask", "django", "express", "uvicorn", "starlette", "nestjs")


def question_terms(question: str) -> set[str]:
    terms = {token for token in re.findall(r"[a-z0-9_.]+", question.lower()) if len(token) > 2 and token not in STOP}
    expanded = set(terms)
    skip = set() if _asks_about_backend(question) else {"made", "built"}
    for token in list(terms):
        if token in skip:
            continue
        expanded.update(TOPIC_TERMS.get(token, []))
    return expanded


def _line_hits(text: str, terms: set[str], limit: int = 12) -> list[tuple[int, str]]:
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        lowered = line.lower()
        if terms and any(term in lowered for term in terms):
            hits.append((number, line.strip()))
        if len(hits) >= limit:
            break
    return hits


def _vector_lines(result: AnalysisResult, question: str, retrieved=None) -> list[str]:
    if retrieved is None:
        from .services.orchestrator import Orchestrator
        retrieved = Orchestrator().retrieve(result, question).chunks
    lines: list[str] = []
    for chunk in retrieved:
        for offset, line in enumerate(chunk.text.splitlines()):
            if line.strip() and chunk.start_line + offset <= chunk.end_line:
                lines.append(f"[{chunk.path}:{chunk.start_line + offset}] {line.strip()}")
    return lines


def _is_dependency(path: str) -> bool:
    name = path.lower()
    return name.endswith(("requirements.txt", "package.json", "pyproject.toml")) or "requirement" in name


def _framework_evidence(result: AnalysisResult) -> tuple[list, list[tuple[str, int, str]], list[str]]:
    imports = []
    dependencies: list[tuple[str, int, str]] = []
    names: list[str] = []

    def add(name: str) -> None:
        if name not in names:
            names.append(name)

    for item in result.imports:
        for name in FRAMEWORKS:
            if name in item.imported_name.lower():
                imports.append(item)
                add(name)
                break
    for document in result.documents:
        if not _is_dependency(document.path):
            continue
        for number, line in enumerate(document.text.splitlines()[:40], 1):
            stripped = line.strip()
            if not stripped:
                continue
            matched = [name for name in FRAMEWORKS if name in stripped.lower()]
            if matched:
                dependencies.append((document.path, number, stripped))
            for name in matched:
                add(name)
    return imports, dependencies, names


def _stack_lines(result: AnalysisResult) -> list[str]:
    language = result.summary.primary_language or "unknown"
    imports, _matched, names = _framework_evidence(result)
    framework = f" Frameworks: {', '.join(names)}." if names else ""
    lines = [
        f"[scan-summary:1] Primary language: {language}. Files: {result.summary.files}. Classes: {result.summary.classes}. Functions: {result.summary.functions}. Branch: {result.default_branch}.{framework}"
    ]
    for document in result.documents:
        if not _is_dependency(document.path):
            continue
        for number, line in enumerate(document.text.splitlines()[:20], 1):
            if line.strip():
                lines.append(f"[{document.path}:{number}] {line.strip()}")
    for item in imports:
        lines.append(f"[{item.file_path}:{item.line}] import {item.imported_name}")
    return lines


def _question_tokens(question: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9_.]+", question.lower()) if len(token) > 2 and token not in STOP}


def _asks_about_backend(question: str) -> bool:
    return bool(_question_tokens(question) & {"backend", "server", "stack", "framework", "language"})


def _asks_about_gitignore(question: str) -> bool:
    return any("gitignore" in token for token in _question_tokens(question))


def stack_facts(result: AnalysisResult) -> ModelAnswer | None:
    language = result.summary.primary_language
    imports, dependencies, names = _framework_evidence(result)
    if not language and not names and not dependencies:
        return None
    sentences: list[str] = []
    citations: list[Citation] = []
    seen: set[tuple[str, int | None]] = set()

    def cite(path: str, line: int) -> None:
        key = (path, line)
        if key in seen:
            return
        seen.add(key)
        citations.append(Citation(path=path, line=line))

    if language:
        sentences.append(
            f"The backend is {language}. That is the primary language of the source files in this scan, so it is the strongest evidence for what the repository is built with."
        )
    if names:
        sentences.append(
            "The same scan finds these frameworks and servers: "
            + ", ".join(names)
            + ". They appear in dependency files or import statements, which is how the project starts its backend."
        )
    for path, line, text in dependencies[:8]:
        cite(path, line)
        sentences.append(f"{path} lists {text} at line {line}.")
    for item in imports:
        cite(item.file_path, item.line)
        sentences.append(f"{item.file_path} imports {item.imported_name} at line {item.line}.")
    if language and not citations:
        extension = {"Python": ".py", "JavaScript": ".js", "TypeScript": ".ts"}.get(language)
        source = next((path for path in result.files if extension and path.endswith(extension)), None)
        if source:
            cite(source, 1)
            sentences.append(f"One of the {language} source files is {source}.")
    if not names and not dependencies:
        sentences.append(
            "No FastAPI, Flask, Django, Express, Uvicorn, Starlette, or NestJS import was found in the dependency files that were saved. The language above is what the scan can support."
        )
    return ModelAnswer(answer="\n\n".join(sentences), citations=citations[:6], provider="offline", refused=False, mode="grounded")


def _gitignore_lines(result: AnalysisResult) -> list[str]:
    lines: list[str] = []
    for document in result.documents:
        if not document.path.lower().endswith(".gitignore"):
            continue
        for number, line in enumerate(document.text.splitlines()[:40], 1):
            if line.strip():
                lines.append(f"[{document.path}:{number}] {line.strip()}")
    return lines


def gitignore_facts(result: AnalysisResult) -> ModelAnswer | None:
    quoted: list[tuple[str, int, str]] = []
    for document in result.documents:
        if not document.path.lower().endswith(".gitignore"):
            continue
        for number, line in enumerate(document.text.splitlines()[:40], 1):
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                quoted.append((document.path, number, stripped))
    if not quoted:
        return None
    citations = [Citation(path=path, line=number) for path, number, _text in quoted[:6]]
    listed = " ".join(f"{path} line {number} ignores {text}." for path, number, text in quoted[:8])
    answer = (
        "The .gitignore file is the list of paths Git leaves out of the repository. "
        f"In this scan it is made up of these patterns: {listed} "
        "Each pattern hides matching files from commits. Comment lines were skipped. "
        "These saved lines are the evidence for what the gitignore contains."
    )
    return ModelAnswer(answer=answer, citations=citations, provider="offline", refused=False, mode="grounded")


def _mentions_gitignore(answer: ModelAnswer, patterns: list[str]) -> bool:
    if any(item.path.lower().endswith(".gitignore") for item in answer.citations):
        return True
    blob = answer.answer.lower()
    return any(pattern.lower() in blob for pattern in patterns)


def _with_topic_facts(answer: ModelAnswer, result: AnalysisResult, question: str) -> ModelAnswer:
    if answer.mode == "baseline":
        return answer
    if _asks_about_gitignore(question):
        facts = gitignore_facts(result)
        patterns = []
        if facts is not None:
            patterns = [text for _document in result.documents if _document.path.lower().endswith(".gitignore") for _number, line in enumerate(_document.text.splitlines(), 1) if (text := line.strip()) and not text.startswith("#")]
        if facts is not None and (answer.refused or not _mentions_gitignore(answer, patterns)):
            return ModelAnswer(answer=facts.answer, citations=facts.citations, provider=answer.provider, refused=False, mode=answer.mode)
        return answer
    if not answer.refused or not _asks_about_backend(question):
        return answer
    facts = stack_facts(result)
    if facts is None:
        return answer
    return ModelAnswer(answer=facts.answer, citations=facts.citations, provider=answer.provider, refused=False, mode=answer.mode)


def pack_context(result: AnalysisResult, question: str, baseline: bool = False, retrieved=None, semantic=False) -> str:
    if baseline:
        return f"Repository: {result.repository}\nNo source files, documents, or symbols were provided.\nQuestion: {question}"
    if retrieved is None:
        from .services.orchestrator import Orchestrator
        retrieval = Orchestrator().retrieve(result, question)
        retrieved, semantic = retrieval.chunks, retrieval.search_mode == 'semantic'
    terms = question_terms(question)
    lines = [
        f"Repository: {result.repository}",
        f"Branch: {result.default_branch}",
        f"Primary language: {result.summary.primary_language or 'unknown'}",
        f"Files: {result.summary.files}. Source files: {result.summary.source_files}.",
        "Question: " + question,
        "",
        "Context lines are prefixed with [path:line]. The scan-summary line and dependency imports are evidence for what the backend is built with.",
    ]
    seen: set[str] = set()
    topic_lines = _gitignore_lines(result) if _asks_about_gitignore(question) else []
    vector_lines = _vector_lines(result, question, retrieved)
    if semantic and vector_lines:
        lines.extend(['Retrieved source evidence (semantic):', *vector_lines, 'End retrieved evidence.'])
        seen.update(vector_lines)
    for line in [*topic_lines, *(vector_lines if not semantic else [])]:
        if line not in seen:
            seen.add(line)
            lines.append(line)
    for line in _stack_lines(result) if _asks_about_backend(question) else []:
        if line not in seen:
            seen.add(line)
            lines.append(line)
    if semantic or len(lines) > 8:
        return "\n".join(lines)[:12000]
    for document in result.documents:
        hits = _line_hits(document.text, terms) or [(number, line.strip()) for number, line in enumerate(document.text.splitlines()[:8], 1) if line.strip()]
        if not hits:
            continue
        lines.append(f"## document: {document.path}")
        lines.extend(f"[{document.path}:{number}] {line}" for number, line in hits[:12])
    import_hits = []
    for item in result.imports:
        blob = f"{item.imported_name} {item.file_path}".lower()
        if not terms or any(term in blob for term in terms):
            import_hits.append(f"[{item.file_path}:{item.line}] import {item.imported_name}")
    if import_hits:
        lines.append("## imports")
        lines.extend(import_hits[:40])
    symbol_hits = []
    for symbol in result.symbols:
        blob = f"{symbol.name} {symbol.file_path} {symbol.parent or ''}".lower()
        if terms and any(term in blob for term in terms):
            symbol_hits.append(f"[{symbol.file_path}:{symbol.start_line}] {symbol.kind} {symbol.parent + '.' if symbol.parent else ''}{symbol.name}")
    if symbol_hits:
        lines.append("## symbols")
        lines.extend(symbol_hits[:40])
    if result.warnings:
        lines.append("## warnings")
        lines.extend(result.warnings[:5])
    return "\n".join(lines)[:12000]


def _offline_prose(question: str, evidence: list[tuple[str, int, str]]) -> str:
    grouped: dict[str, list[tuple[int, str]]] = {}
    for path, line, text in evidence:
        grouped.setdefault(path, []).append((line, text))
    paragraphs = [
        f"The saved scan can answer “{question}” from the excerpts below. Nothing outside those lines is added.",
    ]
    for path, rows in grouped.items():
        details = " ".join(f"Line {line} says “{text}”." for line, text in rows)
        paragraphs.append(f"In {path}, {details}")
    paragraphs.append("Those files are the citations for this answer. Open them at the listed lines to see the same evidence.")
    return "\n\n".join(paragraphs)


def lengthen_grounded(answer: ModelAnswer, prompt: str) -> ModelAnswer:
    """Turn a short grounded reply into a few paragraphs built from the prompt excerpts."""
    if answer.mode == "baseline" or answer.refused:
        return answer
    if len(re.findall(r"[A-Za-z0-9_']+", answer.answer)) >= 80:
        return answer
    evidence: list[tuple[str, int, str]] = []
    seen: set[tuple[str, int]] = set()
    for line in prompt.splitlines():
        match = re.match(r"\[([^:\]]+):(\d+)\]\s*(.*)", line)
        if not match or match.group(1) == "scan-summary":
            continue
        path, line_no, text = match.group(1), int(match.group(2)), match.group(3).strip()
        if not text or (path, line_no) in seen:
            continue
        seen.add((path, line_no))
        evidence.append((path, line_no, text))
        if len(evidence) >= 6:
            break
    if not evidence:
        return answer
    question = ""
    for line in prompt.splitlines():
        if line.startswith("Question: "):
            question = line.removeprefix("Question: ")
            break
    opening = answer.answer.strip()
    body = _offline_prose(question or "this question", evidence)
    citations = list(answer.citations)
    cited = {(item.path, item.line) for item in citations}
    for path, line_no, _text in evidence:
        if (path, line_no) not in cited:
            citations.append(Citation(path=path, line=line_no))
            cited.add((path, line_no))
    return ModelAnswer(
        answer=f"{opening}\n\n{body}",
        citations=citations[:8],
        provider=answer.provider,
        refused=False,
        mode=answer.mode,
    )


def offline_answer(prompt: str, mode: str) -> ModelAnswer:
    if mode == "baseline" or "No source files" in prompt:
        return ModelAnswer(
            answer="Only the repository name was provided, so this answer cannot cite files from the scan.",
            provider="offline",
            refused=True,
            mode=mode,
        )
    question = ""
    for line in prompt.splitlines():
        if line.startswith("Question: "):
            question = line.removeprefix("Question: ")
            break
    terms = question_terms(question)
    citations: list[Citation] = []
    evidence: list[tuple[str, int, str]] = []
    seen: set[tuple[str, int | None]] = set()
    semantic_evidence = False
    for line in prompt.splitlines():
        if line == 'Retrieved source evidence (semantic):':
            semantic_evidence = True
            continue
        if line == 'End retrieved evidence.':
            semantic_evidence = False
            continue
        match = re.match(r"\[([^:\]]+):(\d+)\]\s*(.*)", line)
        if not match:
            continue
        path, line_no, text = match.group(1), int(match.group(2)), match.group(3).strip()
        if path == "scan-summary":
            continue
        if not semantic_evidence and terms and not any(term in text.lower() or term in path.lower() for term in terms):
            continue
        key = (path, line_no)
        if key in seen:
            continue
        seen.add(key)
        citations.append(Citation(path=path, line=line_no))
        evidence.append((path, line_no, text))
        if len(citations) >= 6:
            break
    if not evidence:
        return ModelAnswer(answer="Not in this scan. The saved excerpts do not contain an answer.", provider="offline", refused=True, mode=mode)
    return ModelAnswer(answer=_offline_prose(question, evidence), citations=citations, provider="offline", refused=False, mode=mode)


def answer_question(result: AnalysisResult, question: str, provider: str, compare_with: str | None = None, *, context: str | None = None) -> AskResponse:
    grounded = context if context is not None else pack_context(result, question, baseline=False)
    answers = [lengthen_grounded(_with_topic_facts(complete(provider, grounded, "grounded"), result, question), grounded)]
    if compare_with == "without-rag":
        answers.append(answer_baseline(result, question, provider))
    elif compare_with:
        if compare_with == provider:
            raise ProviderError("Choose a different provider to compare")
        answers.append(lengthen_grounded(_with_topic_facts(complete(compare_with, grounded, "grounded"), result, question), grounded))
    return AskResponse(question=question, answers=answers)


def answer_baseline(result: AnalysisResult, question: str, provider: str) -> ModelAnswer:
    return complete(provider, pack_context(result, question, baseline=True), "baseline")


def _pytest_command(test_path: str) -> str:
    return f"python -m pytest {test_path}"


def _with_pytest(action: str, paths: list[str]) -> str:
    python_paths = [path for path in paths if path.endswith(".py")]
    if not python_paths:
        return action
    return f"{action} and run {_pytest_command(' '.join(python_paths))}"


def test_guidance(report) -> str:
    """Test files, conventional path, and pytest command taken only from the impact graph."""
    symbol = report.symbol
    name = symbol.name
    suggested = suggested_test_path(symbol.file_path or "")
    covered: list[str] = []
    existing: list[str] = []
    seen: set[str] = set()
    for item in report.tests:
        path = item.file_path
        if not path or path in seen:
            continue
        seen.add(path)
        existing.append(path)
        covered.append(f"{path} ({item.reason})")
    if covered:
        coverage = f"Tests already covering {name}: {'; '.join(covered)}."
    else:
        coverage = f"Tests already covering {name}: none."
    if not suggested:
        return f"{coverage} The graph has no source file, so it cannot suggest a new test path or a pytest command."
    if not existing:
        setup = _with_pytest(f"create {suggested}", [suggested])
    else:
        extend = _with_pytest(f"extend {' and '.join(existing)}", existing)
        if suggested in existing:
            setup = extend
        else:
            setup = f"{extend}, or {_with_pytest(f'create {suggested}', [suggested])}"
    return "\n".join(
        [
            coverage,
            f"A new test should live in {suggested}.",
            f"To set up and run a test for this feature, {setup}.",
        ]
    )


def symbol_prompt(report) -> str:
    symbol = report.symbol
    lines = [
        f"Repository: {report.symbol.file_path}",
        "Question: What does this function do, which files call it, and which tests cover it?",
        "Write plain prose from the evidence. Explain what the saved code does, then name each caller and its file. "
        "End with the test paragraph below, copied exactly. Use only the evidence below. Do not invent callers or a test path.",
        f"[{symbol.file_path}:{symbol.start_line}] {symbol.kind} {symbol.parent + '.' if symbol.parent else ''}{symbol.name}",
    ]
    if symbol.snippet:
        for offset, line in enumerate(symbol.snippet.splitlines()):
            if line.strip():
                lines.append(f"[{symbol.file_path}:{symbol.start_line + offset}] {line.strip()}")
    direct = [item for item in report.callers if item.depth == 1]
    if direct:
        lines.append("Callers:")
        for item in direct:
            lines.append(f"[{item.file_path}:{item.line or 1}] {item.name} calls {symbol.name}")
    else:
        lines.append("Callers: none resolved")
    lines.append("Test evidence from the graph. Use only these test files and this suggested path. Do not invent a test path.")
    lines.append(test_guidance(report))
    seen_tests: set[str] = set()
    for item in report.tests:
        if not item.file_path or item.file_path in seen_tests:
            continue
        seen_tests.add(item.file_path)
        lines.append(f"[{item.file_path}:{item.line or 1}] {item.file_path} linked because {item.reason}")
    suggested = suggested_test_path(symbol.file_path or "")
    if suggested:
        lines.append(f"Suggested test path: {suggested}")
    if suggested.endswith(".py"):
        lines.append(f"Pytest command: {_pytest_command(suggested)}")
    return "\n".join(lines)


def _offline_symbol(report) -> ModelAnswer:
    symbol = report.symbol
    direct = [item for item in report.callers if item.depth == 1 and item.file_path]
    if direct:
        called = " ".join(f"{item.name} in {item.file_path} calls it{f' at line {item.line}' if item.line else ''}." for item in direct)
        caller_sentence = f"The graph resolves these callers. {called} A change to {symbol.name} should be checked against each of those files."
    else:
        caller_sentence = f"No resolved caller was found in the graph, so the scan cannot name another file that invokes {symbol.name}."
    place = f"inside {symbol.parent}, " if symbol.parent else ""
    snippet = ""
    if symbol.snippet:
        snippet = f" The saved code, starting at line {symbol.start_line}, is: {symbol.snippet.strip()} That snippet is the evidence for what the function does."
    citations = [Citation(path=symbol.file_path, line=symbol.start_line)] if symbol.file_path else []
    citations.extend(Citation(path=item.file_path, line=item.line) for item in direct if item.file_path)
    return ModelAnswer(
        answer=(
            f"{symbol.name} is a {symbol.kind} {place}in {symbol.file_path}.{snippet}\n\n{caller_sentence}"
        ),
        citations=citations,
        provider="offline",
        refused=False,
        mode="grounded",
    )


def _attach_test_guidance(answer: ModelAnswer, report) -> ModelAnswer:
    guidance = test_guidance(report)
    text = answer.answer.strip()
    if guidance not in text:
        text = f"{text}\n\n{guidance}" if text else guidance
    citations = list(answer.citations)
    cited = {item.path for item in citations}
    for item in report.tests:
        if item.file_path and item.file_path not in cited:
            citations.append(Citation(path=item.file_path, line=item.line))
            cited.add(item.file_path)
    return ModelAnswer(
        answer=text,
        citations=citations,
        provider=answer.provider,
        refused=answer.refused,
        mode=answer.mode,
    )


def explain_symbol(report, provider: str) -> ModelAnswer:
    prompt = symbol_prompt(report)
    if provider == "offline":
        answer = _offline_symbol(report)
    else:
        answer = complete(provider, prompt, "grounded")
    return _attach_test_guidance(answer, report)
