from __future__ import annotations

import logging
import tempfile
import uuid
import io
import json
from pathlib import Path
import zipfile

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
import os
from .activity import LocalActivity, client_identifier

from .analyzer import analyze_source
from .github import RepositoryError, parse_repository_url
from .services.git import GitService
from .ask import explain_symbol
from .graph import architecture_view, build_graph, file_view, impact_report, neighborhood_view, search_symbols
from .models import (
    AnalysisIndexEntry,
    AnalysisResult,
    AnalyzeRequest,
    AskRequest,
    AskResponse,
    ExplainRequest,
    FileView,
    GitCheckRequest,
    GitCheckResult,
    GraphView,
    ImpactReport,
    KnowledgeView,
    ModelAnswer,
    RetrievalRequest,
    RetrievalResponse,
    SymbolView,
)
from .providers import ProviderError, configured_providers
from .services.orchestrator import Orchestrator
from .services.embedding import EmbeddingError
from .store import InvalidAnalysisId, InvalidFilePath, safe_relative_path
from .services.features import discover_features
from .services.sandbox import worker_status
from .services.test_jobs import jobs_for, JobBusy

logger = logging.getLogger("codebase-xray")
router = APIRouter()


@router.post('/api/workspaces', status_code=201)
def register_workspace(request: dict):
    from . import main
    if not main.CLOUD:
        raise HTTPException(404, 'Workspaces are managed by the hosted backend')
    from .workspaces import WorkspaceService
    if set(request) != {'installation_id'} or not isinstance(request['installation_id'], str):
        raise HTTPException(400, 'An installation ID is required')
    try:
        return WorkspaceService(main.store.db).create(request['installation_id'])
    except ValueError as error:
        raise HTTPException(400, str(error)) from None


@router.get('/api/workspace')
def workspace_info():
    store = _store()
    return {'workspace_id': getattr(store, 'workspace_id', None)}


def _test_jobs():
    if os.getenv('XRAY_CLOUD') == '1':
        from .cloud_tests import CloudTestJobs
        manager = CloudTestJobs(_store())
        if not manager.status()['available']:
            raise HTTPException(503, detail='AWS test execution is not configured yet')
        return manager
    return jobs_for(_store().directory.parent / 'test-runs')


@router.get('/api/testing/status')
def testing_status():
    if os.getenv('XRAY_CLOUD') == '1':
        from .cloud_tests import CloudTestJobs
        return CloudTestJobs(_store()).status()
    return worker_status()


@router.get('/api/analyses/{analysis_id}/features')
def feature_candidates(analysis_id: str):
    return discover_features(_load_analysis(analysis_id), javascript=os.getenv('XRAY_CLOUD') == '1')


@router.post('/api/analyses/{analysis_id}/test-runs', status_code=202)
def start_feature_tests(analysis_id: str):
    try:
        return _test_jobs().start(_load_analysis(analysis_id))
    except JobBusy as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except RepositoryError as exc:
        raise HTTPException(503, detail=str(exc)) from exc


@router.get('/api/analyses/{analysis_id}/test-runs')
def feature_test_history(analysis_id: str):
    _load_analysis(analysis_id)
    try:
        return _test_jobs().list(analysis_id)
    except RepositoryError as exc:
        raise HTTPException(503, detail=str(exc)) from exc


@router.get('/api/test-runs/{run_id}')
def feature_test_result(run_id: str):
    try:
        job = _test_jobs().get(run_id)
    except RepositoryError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    if not job:
        raise HTTPException(404, detail='Test run not found')
    return job


@router.post('/api/test-runs/{run_id}/cancel')
def cancel_feature_tests(run_id: str):
    try:
        result = _test_jobs().cancel(run_id)
    except RepositoryError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    if not result:
        raise HTTPException(404, detail='Test run not found')
    return result


@router.get('/api/test-runs/{run_id}/generated-tests.zip')
def generated_test_bundle(run_id: str):
    job = feature_test_result(run_id)
    generation = job.get('generation') or {}
    if not generation.get('files'):
        raise HTTPException(404, detail='This run has no generated test files')
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for file in generation['files']:
            name = Path(file['path'])
            if name.is_absolute() or '..' in name.parts or name.parts[0] != '__xray_generated__':
                raise HTTPException(400, detail='Invalid generated artifact path')
            archive.writestr(name.as_posix(), file['code'])
        for name in ['harness.py', 'harness.cjs']:
            archive.writestr('__xray_generated__/' + name, generation.get('harness_files', {}).get(name) or (Path(__file__).parent / 'test_harness' / name).read_text())
        for name in ['runtime/package.json', 'runtime/package-lock.json']:
            if name in generation.get('harness_files', {}):
                archive.writestr('__xray_generated__/' + name, generation['harness_files'][name])
        archive.writestr('__xray_generated__/functions.json', json.dumps(generation.get('function_spans', {})))
        archive.writestr('__xray_generated__/module-functions.json', json.dumps(generation.get('module_functions', {})))
        archive.writestr('generation-evidence.json', json.dumps({'repository': job['repository'], 'commit_sha': job['commit_sha'],
            'provider': generation.get('provider'), 'model': generation.get('model'),
            'generator_version': generation.get('generator_version'), 'prompt_sha256': generation.get('prompt_sha256'),
            'uncovered': generation.get('uncovered', []),
            'checks': [{k:v for k,v in file.items() if k != 'code'} for file in generation['files']], 'notice': generation.get('notice')}, indent=2))
        archive.writestr('README.txt', 'AI-inferred unit checks; review their assumptions. Use the recorded repository commit.\n'
            'Extract into that checkout and run from its root. Python: python -m pytest __xray_generated__\n'
            'JavaScript: node --experimental-vm-modules --test __xray_generated__/*.test.cjs\n'
            'TypeScript/React: npm ci --prefix __xray_generated__/runtime (trusted pinned dependencies only).\n'
            'Set XRAY_RUNTIME_MODULES to the absolute path of __xray_generated__/runtime/node_modules, then use the Node command above.\n'
            'React checks use the prepared React 19 runtime with jsdom and mocked external dependencies. No browser end-to-end tests or TypeScript type checking.\n'
            'Helpers isolate source functions and mock external services. This is not complete application/end-to-end coverage.\n')
    return Response(output.getvalue(), media_type='application/zip', headers={'Content-Disposition': f'attachment; filename="xray-tests-{run_id}.zip"'})


def _store():
    from . import main
    if main.CLOUD:
        from .workspaces import current_workspace
        workspace = current_workspace.get()
        if workspace is None:
            raise HTTPException(401, 'Workspace access is required')
        return main.store.for_workspace(workspace)
    return main.store


def _orchestrator() -> Orchestrator:
    store = _store()
    return Orchestrator(store.directory, artifacts=store if hasattr(store, 'get_artifact') else None)


def _activity():
    store = _store()
    return store if hasattr(store, 'history') else LocalActivity(store.directory.parent / 'history')


def _record(result, http_request, kind, payload):
    return _activity().record(result.repository, client_identifier(http_request.headers.get('x-xray-client-id')),
                              kind, payload, result.analysis_id)


@router.get('/api/analyses/{analysis_id}/history')
def analysis_history(analysis_id: str, request: Request):
    result = _load_analysis(analysis_id)
    return _activity().history(result.repository, client_identifier(request.headers.get('x-xray-client-id')))


@router.post('/api/scan-jobs', status_code=202)
def queue_scan(request: AnalyzeRequest, http_request: Request):
    if not hasattr(_store(), 'enqueue_scan'):
        raise HTTPException(400, detail='Queued scans are only enabled in cloud mode')
    try:
        parse_repository_url(request.repository_url)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return _store().enqueue_scan(request.repository_url, http_request.headers.get('x-xray-client-id'))


@router.get('/api/scan-jobs/{job_id}')
def scan_status(job_id: str, request: Request):
    if not hasattr(_store(), 'get_job'):
        raise HTTPException(404, detail='Cloud job not found')
    try:
        job = _store().get_job(job_id)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    if not job or not getattr(_store(), 'workspace_id', None) and job['client'] != client_identifier(request.headers.get('x-xray-client-id')):
        raise HTTPException(404, detail='Cloud job not found')
    return job


def _analysis_or_404(analysis_id: str) -> str:
    try:
        return _store().validate(analysis_id)
    except InvalidAnalysisId as exc:
        raise HTTPException(status_code=400, detail="Analysis id must be 12 hex characters") from exc


def _load_analysis(analysis_id: str) -> AnalysisResult:
    _analysis_or_404(analysis_id)
    result = _store().load_analysis(analysis_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Analysis was not found")
    return result


def _graph_or_404(analysis_id: str):
    _analysis_or_404(analysis_id)
    try:
        document = _store().load_graph(analysis_id)
    except InvalidAnalysisId as exc:
        raise HTTPException(status_code=400, detail="Analysis id must be 12 hex characters") from exc
    if document is None:
        raise HTTPException(status_code=404, detail="Analysis was not found")
    return document


@router.get("/api/analyses", response_model=list[AnalysisIndexEntry])
def list_analyses() -> list[AnalysisIndexEntry]:
    return _store().list_analyses()


@router.post("/api/analyze", response_model=AnalysisResult)
def analyze(request: AnalyzeRequest) -> AnalysisResult:
    if os.getenv('XRAY_CLOUD') == '1':
        raise HTTPException(409, detail='Use the queued cloud-analysis endpoint')
    try:
        owner, repo = parse_repository_url(request.repository_url)
        with tempfile.TemporaryDirectory(prefix="codebase-xray-") as temporary:
            from pathlib import Path

            root = Path(temporary)
            branch = GitService().download(owner, repo, root)
            source_roots = [item for item in (root / "source").iterdir() if item.is_dir()]
            source = source_roots[0] if source_roots else root / "source"
            logger.info("Analysing %s/%s (%s)", owner, repo, branch)
            result = analyze_source(source, f"{owner}/{repo}", branch)
            result.analysis_id = uuid.uuid4().hex[:12]
            _store().save_analysis(result)
            try:
                document = build_graph(result)
                document.analysis_id = result.analysis_id
                _store().save_graph(document)
            except Exception:
                logger.exception("Graph cache was not written for %s", result.analysis_id)
            try:
                _orchestrator().index(result)
            except Exception:
                logger.exception("Knowledge index was not written for %s", result.analysis_id)
            return result
    except RepositoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Unexpected analysis failure")
        raise HTTPException(status_code=500, detail="Analysis failed unexpectedly. Check the server logs")


@router.get("/api/analyses/{analysis_id}", response_model=AnalysisResult)
def get_analysis(analysis_id: str) -> AnalysisResult:
    return _load_analysis(analysis_id)


@router.get("/api/analyses/{analysis_id}/knowledge", response_model=KnowledgeView)
def get_knowledge(analysis_id: str) -> KnowledgeView:
    try:
        return _orchestrator().index(_load_analysis(analysis_id))
    except EmbeddingError as error:
        raise HTTPException(503, detail=str(error)) from error


@router.post("/api/analyses/{analysis_id}/retrieve", response_model=RetrievalResponse)
def retrieve_analysis(analysis_id: str, request: RetrievalRequest, http_request: Request) -> RetrievalResponse:
    result = _load_analysis(analysis_id)
    if not request.question.strip():
        raise HTTPException(400, detail='Enter a search question')
    try:
        response = _orchestrator().retrieve(result, request.question.strip(), request.k)
    except EmbeddingError as error:
        raise HTTPException(503, detail=str(error)) from error
    _record(result, http_request, 'search', response.model_dump())
    return response


@router.get("/api/analyses/{analysis_id}/symbols", response_model=list[SymbolView])
def find_symbols(analysis_id: str, http_request: Request, q: str = Query("", max_length=200)) -> list[SymbolView]:
    hits = search_symbols(_graph_or_404(analysis_id), q)
    if q:
        _record(_load_analysis(analysis_id), http_request, 'symbol_search', {'query': q, 'matches': len(hits)})
    return hits


@router.get("/api/analyses/{analysis_id}/graph", response_model=GraphView)
def get_graph(analysis_id: str, view: str = Query("architecture"), symbol_id: str | None = None, depth: int = Query(1)) -> GraphView:
    document = _graph_or_404(analysis_id)
    if view == "neighborhood":
        if not symbol_id:
            raise HTTPException(status_code=400, detail="symbol_id is required for a neighborhood graph")
        neighborhood = neighborhood_view(document, symbol_id, depth)
        if neighborhood is None:
            raise HTTPException(status_code=404, detail="Symbol was not found in this analysis")
        return neighborhood
    if view != "architecture":
        raise HTTPException(status_code=400, detail="view must be architecture or neighborhood")
    return architecture_view(document)


@router.post("/api/analyses/{analysis_id}/explain", response_model=ModelAnswer)
def explain_analysis_symbol(analysis_id: str, request: ExplainRequest) -> ModelAnswer:
    document = _graph_or_404(analysis_id)
    report = impact_report(document, request.symbol_id, depth=1)
    if report is None:
        raise HTTPException(status_code=404, detail="Symbol was not found in this analysis")
    try:
        return explain_symbol(report, request.provider)
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/analyses/{analysis_id}/impact/{symbol_id:path}", response_model=ImpactReport)
def get_impact(analysis_id: str, symbol_id: str, http_request: Request, depth: int = Query(1)) -> ImpactReport:
    document = _graph_or_404(analysis_id)
    report = impact_report(document, symbol_id, depth)
    if report is None:
        raise HTTPException(status_code=404, detail="Symbol was not found in this analysis")
    _record(_load_analysis(analysis_id), http_request, 'impact', {'symbol_id': symbol_id, 'depth': depth})
    return report


@router.get("/api/providers")
def list_providers() -> list[dict[str, str | bool]]:
    return configured_providers()


@router.post("/api/analyses/{analysis_id}/ask", response_model=AskResponse)
def ask_analysis(analysis_id: str, request: AskRequest, http_request: Request) -> AskResponse:
    try:
        result = _load_analysis(analysis_id)
        answer = _orchestrator().ask(result, request.question.strip(), request.provider, request.compare_with)
        _record(result, http_request, 'question', answer.model_dump())
        return answer
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/analyses/{analysis_id}/file", response_model=FileView)
def get_file(analysis_id: str, path: str = Query(..., min_length=1)) -> FileView:
    try:
        relative = safe_relative_path(path)
    except InvalidFilePath as exc:
        raise HTTPException(status_code=400, detail="File path must stay inside the analysis") from exc
    viewed = file_view(_graph_or_404(analysis_id), relative)
    if viewed is None:
        raise HTTPException(status_code=404, detail="File was not found in this analysis")
    return viewed


@router.post("/api/git/check", response_model=GitCheckResult)
def git_check(request: GitCheckRequest) -> GitCheckResult:
    """Run pull-request metadata, diff, CI, and pytest through the Git service."""
    if os.getenv('XRAY_CLOUD') == '1':
        raise HTTPException(503, detail='Cloud test workers are not enabled yet')
    try:
        logger.info("Running CI check for %s", request.target)
        return GitService().check(request.target, request.branch, request.base)
    except RepositoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Unexpected CI check failure")
        raise HTTPException(status_code=500, detail="The CI check failed unexpectedly. Check the server logs")
