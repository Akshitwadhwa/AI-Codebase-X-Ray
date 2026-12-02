from __future__ import annotations
import math
import os
import re

from ..models import RetrievedChunk
from .embedding import EmbeddingService
from .knowledge import KnowledgeIndex, KnowledgeService
from .embedding import EmbeddingError

MIN_SCORE = 0.08


def cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    denominator = math.hypot(*left) * math.hypot(*right)
    return sum(a * b for a, b in zip(left, right)) / denominator if denominator else 0.0


def terms(text):
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    ignored = {'the', 'and', 'for', 'with', 'this', 'that', 'what', 'how', 'does', 'where', 'which', 'are', 'from', 'can', 'repository', 'repo'}
    return {word for word in re.findall(r'[a-z0-9]+', text.lower()) if len(word) > 2 and word not in ignored}


class RetrievalService:
    def __init__(self, knowledge: KnowledgeService | None = None, embedding: EmbeddingService | None = None, strategy: str | None = None) -> None:
        self.embedding = embedding or EmbeddingService()
        self.knowledge = knowledge or KnowledgeService(embedding=self.embedding)
        self.strategy = strategy or os.getenv('XRAY_RETRIEVAL_STRATEGY', 'semantic' if self.embedding.semantic else 'lexical')
        valid = {'semantic', 'hybrid'} if self.embedding.semantic else {'lexical'}
        if self.strategy not in valid:
            raise EmbeddingError('Use semantic/hybrid with a trained provider, or lexical with the hash provider')

    def retrieve(self, index: KnowledgeIndex, question: str, k: int = 8) -> list[RetrievedChunk]:
        if not question.strip():
            raise EmbeddingError('Enter a non-empty search question')
        if index.embedding != self.embedding.name or index.dimension != self.embedding.dimension:
            raise EmbeddingError('The index and query use different embedding models; rebuild the index')
        if not index.chunks:
            return []
        query = self.embedding.embed_query(question)
        try:
            threshold = float(os.getenv('XRAY_RETRIEVAL_MIN_SCORE', '0.25' if self.embedding.semantic else str(MIN_SCORE)))
        except ValueError:
            raise EmbeddingError('XRAY_RETRIEVAL_MIN_SCORE must be a number') from None
        if not math.isfinite(threshold) or not -1 <= threshold <= 1:
            raise EmbeddingError('XRAY_RETRIEVAL_MIN_SCORE must be between -1 and 1')
        similarities = [cosine(query, chunk.vector) for chunk in index.chunks]
        dense = sorted((i for i, value in enumerate(similarities) if value >= threshold), key=lambda i: -similarities[i])
        sources = {i: ['semantic' if self.embedding.semantic else 'lexical'] for i in dense}
        ranks = {i: similarities[i] for i in dense}
        if self.strategy == 'hybrid':
            query_terms = terms(question)
            lexical = {i: len(query_terms & terms(chunk.path + ' ' + chunk.text)) for i, chunk in enumerate(index.chunks)}
            sparse = sorted((i for i in lexical if lexical[i]), key=lambda i: -lexical[i])
            ranks = {i: 1 / (60 + rank) for rank, i in enumerate(dense, 1)}
            for rank, i in enumerate(sparse, 1):
                ranks[i] = ranks.get(i, 0) + .6 / (60 + rank)
                sources.setdefault(i, []).append('lexical')
        ranked = []
        for i in sorted(ranks, key=lambda i: -ranks[i])[:k]:
            chunk = index.chunks[i]
            ranked.append(RetrievedChunk(
                path=chunk.path,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                kind=chunk.kind,
                text=chunk.text,
                score=round(similarities[i], 4),
                rank_score=round(ranks[i], 8),
                match_source=sources[i],
            ))
        return ranked
