from __future__ import annotations

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    repository_url: str = Field(..., min_length=1, description="Public GitHub repository URL")


class Symbol(BaseModel):
    name: str
    kind: str
    file_path: str
    start_line: int
    end_line: int
    parent: str | None = None
    symbol_id: str | None = None
    snippet: str | None = None


class ImportRecord(BaseModel):
    file_path: str
    imported_name: str
    line: int
    resolved_file: str | None = None


class Relationship(BaseModel):
    source: str
    target: str
    kind: str
    line: int | None = None


class AnalysisSummary(BaseModel):
    files: int
    folders: int
    source_files: int
    languages: dict[str, int]
    primary_language: str | None = None
    classes: int
    functions: int
    imports: int
    tests: int


class DocumentExcerpt(BaseModel):
    path: str
    text: str


class AnalysisResult(BaseModel):
    analysis_id: str | None = None
    repository: str
    default_branch: str
    summary: AnalysisSummary
    files: list[str]
    symbols: list[Symbol]
    imports: list[ImportRecord]
    relationships: list[Relationship]
    documents: list[DocumentExcerpt] = []
    warnings: list[str] = []


class Citation(BaseModel):
    path: str
    line: int | None = None


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    provider: str = "offline"
    compare_with: str | None = None


class ExplainRequest(BaseModel):
    symbol_id: str = Field(..., min_length=1, max_length=500)
    provider: str = "offline"


class ModelAnswer(BaseModel):
    answer: str
    citations: list[Citation] = []
    provider: str
    refused: bool = False
    mode: str


class AskResponse(BaseModel):
    question: str
    answers: list[ModelAnswer]
    embedding: str | None = None
    search_mode: str | None = None
    retrieval_strategy: str | None = None
    retrieved_chunks: int = 0


class RetrievedChunk(BaseModel):
    path: str
    start_line: int
    end_line: int
    kind: str
    text: str
    score: float
    rank_score: float | None = None
    match_source: list[str] = Field(default_factory=list)


class RetrievalRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    k: int = Field(8, ge=1, le=20)


class RetrievalResponse(BaseModel):
    question: str
    embedding: str
    chunks: list[RetrievedChunk]
    search_mode: str = 'hash'
    strategy: str = 'lexical'


class KnowledgeView(BaseModel):
    analysis_id: str
    embedding: str
    dimension: int
    documents: int
    chunks: int
    paths: list[str]
    search_mode: str = 'hash'


class GraphNode(BaseModel):
    id: str
    kind: str
    name: str
    file_path: str | None = None
    parent: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    snippet: str | None = None
    is_test: bool = False
    symbol_count: int = 0


class GraphEdge(BaseModel):
    source: str
    target: str
    kind: str
    confidence: str | None = None
    line: int | None = None
    raw: str | None = None


class UnresolvedRef(BaseModel):
    source: str
    raw: str
    kind: str
    line: int | None = None
    candidates: list[str] = []


class GraphDocument(BaseModel):
    analysis_id: str
    repository: str
    default_branch: str
    warnings: list[str] = []
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    unresolved: list[UnresolvedRef] = []


class SymbolView(BaseModel):
    symbol_id: str
    name: str
    kind: str
    file_path: str | None = None
    parent: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    snippet: str | None = None


class EvidenceLink(BaseModel):
    symbol_id: str | None = None
    name: str
    kind: str | None = None
    file_path: str | None = None
    raw: str | None = None
    confidence: str | None = None
    line: int | None = None
    depth: int = 1
    reason: str
    snippet: str | None = None


class ReviewFile(BaseModel):
    path: str
    reasons: list[str]


class RiskFlag(BaseModel):
    code: str
    message: str


class ImpactReport(BaseModel):
    symbol_id: str
    symbol: SymbolView
    callers: list[EvidenceLink]
    callees: list[EvidenceLink]
    bases: list[EvidenceLink]
    imports: list[EvidenceLink]
    tests: list[EvidenceLink]
    review_files: list[ReviewFile]
    risk: list[RiskFlag]
    unresolved: list[EvidenceLink]
    warnings: list[str] = []
    depth: int = 1


class ViewNode(BaseModel):
    id: str
    label: str
    kind: str
    file_path: str | None = None
    role: str | None = None
    is_test: bool = False
    symbol_count: int = 0
    depth: int | None = None


class ViewEdge(BaseModel):
    source: str
    target: str
    kind: str
    confidence: str | None = None
    label: str


class GraphView(BaseModel):
    view: str
    truncated: bool = False
    nodes: list[ViewNode]
    edges: list[ViewEdge]


class FileView(BaseModel):
    path: str
    is_test: bool
    symbols: list[SymbolView]
    imports: list[EvidenceLink]
    imported_by: list[EvidenceLink]
    tests: list[EvidenceLink]


class AnalysisIndexEntry(BaseModel):
    analysis_id: str
    repository: str
    default_branch: str
    primary_language: str | None = None
    files: int
    functions: int


class GitCheckRequest(BaseModel):
    target: str = Field(..., min_length=1, max_length=500, description="Pull request URL or repository URL")
    branch: str | None = Field(None, max_length=200, description="Branch name when target is a repository URL")
    base: str | None = Field(None, max_length=200, description="Base branch for a repository diff. Defaults to main")


class PullRequestInfo(BaseModel):
    number: int
    title: str
    state: str
    html_url: str
    author: str
    base_ref: str
    base_sha: str
    head_ref: str
    head_sha: str
    head_repository: str
    body: str = ""


class DiffFile(BaseModel):
    path: str
    status: str
    additions: int = 0
    deletions: int = 0
    patch: str | None = None


class DiffResult(BaseModel):
    base: str
    head: str
    status: str
    ahead_by: int = 0
    behind_by: int = 0
    total_commits: int = 0
    head_sha: str | None = None
    truncated: bool = False
    files: list[DiffFile] = []


class FileAtRef(BaseModel):
    path: str
    ref: str
    content: str
    size: int
    truncated: bool = False


class CiRun(BaseModel):
    id: int
    name: str
    status: str | None = None
    conclusion: str | None = None
    html_url: str = ""
    head_sha: str = ""
    head_branch: str | None = None
    event: str | None = None
    source: str


class CiReport(BaseModel):
    ref: str
    available: bool
    runs: list[CiRun] = []


class PytestResult(BaseModel):
    repository: str
    ref: str
    exit_code: int
    stdout: str
    stderr: str
    command: str
    stdout_truncated: bool = False
    stderr_truncated: bool = False


class GitCheckResult(BaseModel):
    repository: str
    base: str
    ref: str
    head_sha: str
    pull_request: PullRequestInfo | None = None
    diff: DiffResult
    files: list[FileAtRef] = []
    ci: CiReport
    pytest: PytestResult
    warnings: list[str] = []
