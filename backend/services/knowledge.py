from __future__ import annotations

import json
import hashlib
import math
from pathlib import Path

from ..models import AnalysisResult, KnowledgeView
from .embedding import EmbeddingService

MAX_CHUNKS = 400
WINDOW = 8
INDEX_VERSION = 2
MAX_CHUNK_BYTES = 5000


class KnowledgeChunk:
    def __init__(self, path: str, start_line: int, end_line: int, kind: str, text: str, vector: list[float] | None = None) -> None:
        self.path = path
        self.start_line = start_line
        self.end_line = end_line
        self.kind = kind
        self.text = text
        self.vector = vector or []


class KnowledgeIndex:
    def __init__(self, analysis_id: str, chunks: list[KnowledgeChunk], embedding: str, dimension: int, content_hash: str = '') -> None:
        self.analysis_id = analysis_id
        self.chunks = chunks
        self.embedding = embedding
        self.dimension = dimension
        self.content_hash = content_hash

    def view(self) -> KnowledgeView:
        paths = list(dict.fromkeys(chunk.path for chunk in self.chunks))
        return KnowledgeView(
            analysis_id=self.analysis_id,
            embedding=self.embedding,
            dimension=self.dimension,
            documents=len({chunk.path for chunk in self.chunks if chunk.kind == "document"}),
            chunks=len(self.chunks),
            paths=paths[:80],
            search_mode='semantic' if self.embedding.startswith('openai:') else 'hash',
        )


def _windows(text: str) -> list[tuple[int, int, str]]:
    rows = text.splitlines()
    if not rows:
        return []
    windows: list[tuple[int, int, str]] = []
    start = 0
    while start < len(rows):
        end = min(len(rows), start + WINDOW)
        first, last = start, end
        while first < last and not rows[first].strip():
            first += 1
        while last > first and not rows[last - 1].strip():
            last -= 1
        body = '\n'.join(rows[first:last])
        if body:
            windows.append((first + 1, last, body))
        if end == len(rows):
            break
        start += WINDOW
    return windows


def build_chunks(result: AnalysisResult) -> list[KnowledgeChunk]:
    documents, symbols, imports = [], [], []
    def chunk(path, start, end, kind, text):
        text = text.encode('utf-8')[:MAX_CHUNK_BYTES].decode('utf-8', errors='ignore').rstrip()
        if not text:
            return None
        return KnowledgeChunk(path, start, min(end, start + len(text.splitlines()) - 1), kind, text)
    for document in result.documents:
        for start, end, body in _windows(document.text):
            documents.append(chunk(document.path, start, end, 'document', body))
    for item in result.imports:
        imports.append(chunk(item.file_path, item.line, item.line, 'import', f'import {item.imported_name}'))
    for symbol in result.symbols:
        label = f"{symbol.kind} {symbol.parent + '.' if symbol.parent else ''}{symbol.name}"
        # Keep the snippet aligned to its real source lines; labels aren't source lines.
        symbols.append(chunk(symbol.file_path, symbol.start_line, symbol.end_line, 'symbol', symbol.snippet or label))
    chunks = []
    groups = [symbols, documents, imports]
    # A large README/import list must not consume the entire code budget.
    for offset in range(max(map(len, groups), default=0)):
        for group in groups:
            if offset < len(group) and group[offset] is not None:
                chunks.append(group[offset])
                if len(chunks) == MAX_CHUNKS:
                    return chunks
    return chunks


def content_hash(chunks):
    data = [[c.path, c.start_line, c.end_line, c.kind, c.text] for c in chunks]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


class KnowledgeService:
    def __init__(self, directory: Path | None = None, embedding: EmbeddingService | None = None, artifacts=None) -> None:
        self.directory = directory
        self.embedding = embedding or EmbeddingService()
        self.artifacts = artifacts

    def _path(self, analysis_id: str) -> Path | None:
        if self.directory is None or not analysis_id:
            return None
        return self.directory / f"{analysis_id}.knowledge.json"

    def index(self, result: AnalysisResult) -> KnowledgeIndex:
        chunks = build_chunks(result)
        fingerprint = content_hash(chunks)
        cached = self.load(result.analysis_id or '', fingerprint)
        if cached is not None:
            return cached
        vectors = self.embedding.embed_texts([f'{chunk.path}\n{chunk.kind}\n{chunk.text}' for chunk in chunks]) if chunks else []
        if len(vectors) != len(chunks):
            raise ValueError('Embedding count does not match the source chunks')
        for chunk, vector in zip(chunks, vectors):
            chunk.vector = vector
        knowledge = KnowledgeIndex(result.analysis_id or '', chunks, self.embedding.name, self.embedding.dimension, fingerprint)
        self.save(knowledge)
        return knowledge

    def save(self, knowledge: KnowledgeIndex) -> None:
        path = self._path(knowledge.analysis_id)
        if path is None and self.artifacts is None:
            return
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "analysis_id": knowledge.analysis_id,
            'index_version': INDEX_VERSION,
            'content_hash': knowledge.content_hash,
            "embedding": knowledge.embedding,
            "dimension": knowledge.dimension,
            "chunks": [
                {
                    "path": chunk.path,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                    "kind": chunk.kind,
                    "text": chunk.text,
                    "vector": chunk.vector,
                }
                for chunk in knowledge.chunks
            ],
        }
        if self.artifacts is not None:
            self.artifacts.put_artifact(knowledge.analysis_id, 'knowledge', payload)
        else:
            path.write_text(json.dumps(payload), encoding="utf-8")

    def load(self, analysis_id: str, fingerprint: str | None = None) -> KnowledgeIndex | None:
        path = self._path(analysis_id)
        if self.artifacts is not None:
            payload = self.artifacts.get_artifact(analysis_id, 'knowledge')
            if payload is None:
                return None
        else:
            if path is None or not path.is_file():
                return None
            try:
                payload = json.loads(path.read_text(encoding='utf-8'))
            except (ValueError, OSError):
                return None
        if (payload.get('index_version') != INDEX_VERSION or payload.get('embedding') != self.embedding.name
                or payload.get('dimension') != self.embedding.dimension
                or fingerprint is not None and payload.get('content_hash') != fingerprint):
            return None
        try:
            chunks = []
            for item in payload.get('chunks', []):
                vector = item['vector']
                if (len(vector) != self.embedding.dimension or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vector)
                        or not math.hypot(*vector)):
                    return None
                chunks.append(KnowledgeChunk(item['path'], item['start_line'], item['end_line'], item['kind'], item['text'], vector))
        except (KeyError, TypeError, ValueError):
            return None
        if payload.get('content_hash') != content_hash(chunks):
            return None
        return KnowledgeIndex(payload.get('analysis_id') or analysis_id, chunks, payload['embedding'], payload['dimension'], payload['content_hash'])
