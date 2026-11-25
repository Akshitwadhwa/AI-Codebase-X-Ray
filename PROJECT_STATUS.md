# AI Codebase X-Ray — Project Status and Next Steps

## Restricted feature testing — desktop 0.7

The `e-app` branch now discovers module/route candidates, associates existing Python test files using static evidence, and runs those tests in a restricted Docker worker. Features with no tests are explicitly flagged; no complete business-feature coverage or automatic test generation is claimed. Runs record the fresh checkout SHA, pinned worker image ID, progress, test cases, logs, and warnings, with cancellation and local report history. Docker Desktop and the prepared image are required for local execution. The app menu can build the trusted base worker. AWS hosting is still pending. See `workers/README.md`.

Verification: 58 Python tests passed with Docker integration enabled, including controlled isolation, failure, timeout, cancellation, cleanup, and API-to-worker report checks. Three desktop configuration tests also passed. A dependency deprecation warning remains in the existing TestClient stack. These results do not certify arbitrary untrusted workloads or AWS deployment.

## macOS desktop preview — 26 November 2026

Branch `e-app` adds an Electron macOS application and an Apple Silicon DMG. It bundles the Python backend and frontend, starts a separate loopback backend automatically, and persists desktop analyses in Application Support. There is no login. App-menu settings support a future HTTPS-hosted backend; AWS is not deployed yet. Developer credentials and existing analysis files are excluded from the installer.

Repository scanning, graph review, retrieval, offline answers, and optional configured model providers are available. PR test execution is disabled in the desktop preview until a suitable worker environment is available. See `desktop/README.md` for installation, credential configuration, build instructions, and known limitations.

Validation: 46 Python tests and 3 desktop configuration tests passed. The frozen backend analysed the public `psf/requests` repository, built a graph, saved and listed its analysis, and answered an offline question. The packaged app also passed startup and saved-history endpoint checks. These checks do not validate AWS or Intel Mac distribution.

## Project purpose

AI Codebase X-Ray is a developer-focused DevOps assistant that analyses an unfamiliar software repository. It converts repository source code into structured engineering knowledge so that developers can understand the architecture, trace dependencies, estimate change impact, and later validate changes through automated quality checks.

The system is designed around a clear separation of responsibilities:

```text
Browser frontend → FastAPI backend → repository analysis → structured evidence
                                                ↓
                              graph, retrieval, AI reasoning, and DevOps checks
```

## What has been completed: Phase 1

Phase 1 is the first working vertical slice. The user enters a public GitHub repository URL in the browser and requests an analysis.

### Implemented capabilities

- React-style browser interface using `frontend/index.html`, `frontend/app.js`, and `frontend/styles.css`.
- FastAPI service in `backend/main.py`.
- Server-side repository ingestion through Git clone, with GitHub archive fallback.
- Temporary repository workspace owned by the backend. The user's device does not need to clone the repository.
- Repository scanner that ignores directories such as `.git`, `node_modules`, virtual environments, `dist`, `build`, and coverage output.
- Language detection for Python, JavaScript, and TypeScript.
- Tree-sitter parsing for language-aware source analysis.
- Extraction of files, folders, classes, functions, methods, imports, and tests.
- Relationship extraction for `CONTAINS`, `IMPORTS`, `CALLS`, and `INHERITS`.
- Structured JSON result saved under `data/analyses/`.
- Basic automated tests in `tests/test_analyzer.py`.
- Environment configuration through `.env.example` and optional `GITHUB_TOKEN` support.

### Phase 1 output

The backend returns a repository summary and an `analysis_id`. The structured result provides the evidence needed by later phases, including files, symbols, source locations, language counts, tests, and relationship records.

## Phase 2: graph and impact review

Phase 2 does not repeat repository ingestion or parsing. It reads a saved Phase 1 analysis and turns symbols, imports, and relationships into a queryable review graph.

```text
Phase 1 JSON → graph builder → graph API → browser map and impact analysis
```

### Phase 2 deliverables

1. Persist every completed analysis using its `analysis_id`, and reload it with `GET /api/analyses` and `GET /api/analyses/{analysis_id}`.
2. Create graph nodes for repositories, folders, files, classes, functions, and methods. Imports and tests stay edges and flags, not extra node types.
3. Create graph edges for `CONTAINS`, `IMPORTS`, `CALLS`, and `INHERITS`. Call and base edges are resolved to symbol ids with a confidence, or kept as unresolved evidence.
4. NetworkX is the only graph store. `{analysis_id}.json` is the source of truth and `{analysis_id}.graph.json` is a cache.
5. Backend endpoints:
   - `GET /api/analyses/{analysis_id}/graph?view=architecture|neighborhood`
   - `GET /api/analyses/{analysis_id}/impact/{symbol_id}`
   - `GET /api/analyses/{analysis_id}/file?path=`
   - `GET /api/analyses/{analysis_id}/symbols?q=`
6. A React Flow neighborhood map on the existing static page.
7. A symbol-selection view that shows the containing file and class, callers, callees, imports, tests, and parent classes.
8. An evidence-backed impact report: review files with reasons, snippets, and deterministic risk flags.

### Phase 2 demonstration

The mentor demo should select a function such as `process_payment()` and show:

- the file and class that contain it;
- functions or services that call it;
- imported or dependent modules;
- related tests;
- a list of files that may need review after a change.

## Services

The HTTP API in `backend/gateway.py` is the only entry from the browser. One request then moves through:

- `backend/services/knowledge.py` stores document, import, and symbol chunks, with their vectors, in `data/analyses/{id}.knowledge.json`.
- `backend/services/embedding.py` builds a local vector for each chunk and for the question. The name is `local-hash-v1`. A cloud or Ollama embedder can replace that class later.
- `backend/services/retrieval.py` ranks chunks by cosine similarity.
- `backend/services/orchestrator.py` runs index, then retrieve, then the existing answer step. Cloud model calls stay in `backend/providers.py`.

`GET /api/analyses/{id}/knowledge` reports the index. `POST /api/analyses/{id}/retrieve` returns the ranked chunks without calling a model.

## Grounded questions

- The scan stores capped excerpts of README, `.gitignore`, dependency manifests, and compose files on the same analysis JSON.
- `POST /api/analyses/{id}/ask` packs that evidence and calls one provider: offline excerpts, GPT, Claude, Gemini, or Grok.
- The page shows the answer and file citations. Compare sends the same question to a second provider.
- `eval/run_eval.py` scores a name-only baseline against the grounded answer. The checked-in `eval/results.md` is the offline run.

## Later project phases

### Phase 3 — Broader grounded code Q&A

- Split AST-aware code and documentation into chunks.
- Generate embeddings using a configurable embedding model.
- Store vectors in ChromaDB, with a modular interface for FAISS later.
- Retrieve relevant chunks with file and line metadata.
- Add an LLM service using Ollama locally or another provider through configuration.
- Return answers with citations and a confidence or insufficient-evidence warning.

### Phase 4 — Change intelligence and test support

- Compare a selected change or pull request with graph relationships.
- Estimate affected components and risk areas.
- Generate test skeletons and test suggestions from the changed symbols.
- Connect recommendations to existing tests and coverage information.

### Phase 5 — DevOps validation

- Add isolated workers for lint, test, build, and security checks.
- Add job status, logs, timings, and stored artifacts.
- Introduce an orchestrator or CrewAI workflow for retrieval, impact, QA, and report agents.
- Add quality gates such as pass, fail, or review required.
- Produce a CI or pull-request report while keeping human approval before merge or deployment.

## Current architecture

```text
React frontend
      ↓
FastAPI application and API gateway
      ↓
Repository ingestion and scanner
      ↓
Tree-sitter extraction
      ↓
Structured JSON evidence
      ↓ Phase 2
Knowledge graph and graph API
      ↓ Later phases
RAG, LLM, agents, tests, CI, and reports
```

## Current folder structure

```text
AI-Codebase-X-Ray/
├── backend/          FastAPI routes and repository analyzer
├── frontend/         Browser interface
├── tests/            Automated tests
├── data/             Generated analysis data (not committed)
├── requirements.txt  Python dependencies
├── run_demo.sh       Local demo launcher
├── README.md         Quick-start instructions
└── PROJECT_STATUS.md This project status and roadmap
```

## Running the current demo

From this project folder:

```bash
cd /Users/Lenovo/Desktop/sem-7/idt/AI-Codebase-X-Ray
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8001
```

Then open <http://127.0.0.1:8001>. The API documentation is available at <http://127.0.0.1:8001/docs>.

## Definition of done for Phase 2

Phase 2 is complete when a user can open an existing Phase 1 analysis, view its interactive architecture graph, select a class or function, request an impact analysis, and receive related callers, dependencies, affected files, and tests through the browser.

## Safety and scope

The system should remain explainable and user-controlled. It should show the evidence behind an answer, isolate automated checks, avoid silently modifying repositories, and require explicit human approval before any merge or deployment action.
