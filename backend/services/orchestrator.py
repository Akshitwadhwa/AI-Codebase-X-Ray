from __future__ import annotations

from pathlib import Path

from ..ask import answer_question, pack_context
from ..models import AnalysisResult, AskResponse, KnowledgeView, RetrievalResponse
from .embedding import EmbeddingService
from .knowledge import KnowledgeService
from .retrieval import RetrievalService


class Orchestrator:
    """One request moves from the knowledge index through embedding and retrieval."""

    def __init__(self, directory: Path | None = None, artifacts=None, embedding=None, strategy=None) -> None:
        self.embedding = embedding or EmbeddingService()
        self.knowledge = KnowledgeService(directory, self.embedding, artifacts)
        self.retrieval = RetrievalService(self.knowledge, self.embedding, strategy)

    def index(self, result: AnalysisResult) -> KnowledgeView:
        return self.knowledge.index(result).view()

    def retrieve(self, result: AnalysisResult, question: str, k: int = 8) -> RetrievalResponse:
        found = self.retrieval.retrieve(self.knowledge.index(result), question, k)
        return RetrievalResponse(question=question, embedding=self.embedding.name, chunks=found,
            search_mode='semantic' if self.embedding.semantic else 'hash', strategy=self.retrieval.strategy)

    def ask(self, result: AnalysisResult, question: str, provider: str, compare_with: str | None = None) -> AskResponse:
        found = self.retrieve(result, question)
        context = pack_context(result, question, retrieved=found.chunks, semantic=self.embedding.semantic)
        answer = answer_question(result, question, provider, compare_with, context=context)
        return answer.model_copy(update={'embedding': found.embedding, 'search_mode': found.search_mode,
            'retrieval_strategy': found.strategy, 'retrieved_chunks': len(found.chunks)})
