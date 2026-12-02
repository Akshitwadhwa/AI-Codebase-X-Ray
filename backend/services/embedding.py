from __future__ import annotations

import hashlib
import math
import re
import json
import os
import urllib.error
import urllib.request

from ..ask import STOP, TOPIC_TERMS
from ..providers import ProviderError

EMBEDDING_NAME = "local-hash-v1"
DIMENSION = 256
MAX_INPUT_BYTES = 6000
MAX_BATCH = 32


class EmbeddingError(ProviderError):
    """Embeddings failed; never silently substitute another vector space."""


def _tokens(text: str) -> list[str]:
    found = re.findall(r"[a-z0-9_.]+", text.lower())
    expanded: list[str] = []
    for token in found:
        if len(token) <= 2 or token in STOP:
            continue
        expanded.append(token)
        expanded.extend(TOPIC_TERMS.get(token, []))
        for key, values in TOPIC_TERMS.items():
            if key in token:
                expanded.append(key)
                expanded.extend(values)
    return expanded


def _bucket(token: str) -> tuple[int, float]:
    digest = hashlib.sha1(token.encode("utf-8")).digest()
    index = int.from_bytes(digest[:4], "big") % DIMENSION
    sign = 1.0 if digest[4] % 2 == 0 else -1.0
    return index, sign


class EmbeddingService:
    """Learned OpenAI embeddings, with an explicit offline hash baseline."""

    def __init__(self, provider=None, model=None, dimension=None, api_key=None):
        self.api_key = api_key if api_key is not None else os.getenv('OPENAI_API_KEY', '').strip()
        selected = provider or os.getenv('XRAY_EMBEDDING_PROVIDER', 'auto')
        self.provider = ('openai' if self.api_key else 'hash') if selected == 'auto' else selected
        if self.provider not in {'hash', 'openai'}:
            raise EmbeddingError('XRAY_EMBEDDING_PROVIDER must be auto, openai or hash')
        self.semantic = self.provider == 'openai'
        self.model = model or os.getenv('XRAY_EMBEDDING_MODEL', 'text-embedding-3-small') if self.semantic else EMBEDDING_NAME
        try:
            self.dimension = int(dimension or os.getenv('XRAY_EMBEDDING_DIMENSIONS', '512')) if self.semantic else DIMENSION
        except ValueError:
            raise EmbeddingError('XRAY_EMBEDDING_DIMENSIONS must be an integer') from None
        if not 1 <= self.dimension <= 3072:
            raise EmbeddingError('Embedding dimensions must be between 1 and 3072')
        self.name = f'openai:{self.model}:{self.dimension}:v1' if self.semantic else EMBEDDING_NAME

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise EmbeddingError('Embedding inputs must be non-empty text')
        if self.semantic:
            return self._openai(texts)
        return self._hash(texts)

    def _hash(self, texts):
        vectors: list[list[float]] = []
        for text in texts:
            raw = [0.0] * DIMENSION
            for token in _tokens(text):
                index, sign = _bucket(token)
                raw[index] += sign
            norm = math.sqrt(sum(value * value for value in raw)) or 1.0
            vectors.append([round(value / norm, 6) for value in raw])
        return vectors

    def _openai(self, texts):
        if not self.api_key:
            raise EmbeddingError('Semantic search requires OPENAI_API_KEY on the backend, or select hash for offline retrieval')
        vectors = []
        for start in range(0, len(texts), MAX_BATCH):
            batch = [text.encode('utf-8')[:MAX_INPUT_BYTES].decode('utf-8', errors='ignore') for text in texts[start:start + MAX_BATCH]]
            payload = {'model': self.model, 'dimensions': self.dimension, 'input': batch, 'encoding_format': 'float'}
            request = urllib.request.Request('https://api.openai.com/v1/embeddings', data=json.dumps(payload).encode(),
                headers={'Authorization': f'Bearer {self.api_key}', 'Content-Type': 'application/json'})
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    body = json.loads(response.read(8_000_001))
            except urllib.error.HTTPError as error:
                raise EmbeddingError(f'Embedding provider returned HTTP {error.code}; check the server model, key and quota') from None
            except (urllib.error.URLError, TimeoutError, ValueError):
                raise EmbeddingError('Could not obtain semantic embeddings; check the provider connection') from None
            try:
                rows = body['data']
                if len(rows) != len(batch) or {row['index'] for row in rows} != set(range(len(batch))):
                    raise ValueError('Missing or duplicated embedding rows')
                for row in sorted(rows, key=lambda item: item['index']):
                    vector = row['embedding']
                    if len(vector) != self.dimension or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vector):
                        raise ValueError('Invalid embedding dimensions/values')
                    norm = math.hypot(*vector)
                    if not math.isfinite(norm) or norm <= 0:
                        raise ValueError('Invalid embedding norm')
                    vectors.append([round(value / norm, 8) for value in vector])
            except (KeyError, TypeError, ValueError):
                raise EmbeddingError('The embedding provider returned an invalid vector response') from None
        return vectors

    def embed_query(self, question: str) -> list[float]:
        return self.embed_texts([question])[0]
