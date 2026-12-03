# AI Codebase X-Ray — Project Status and Next Steps

## TypeScript and React test execution — 3 December 2026

Hosted test snapshots now retain `.ts`, `.tsx` and `.jsx` sources. The coordinator detects these languages, selects bounded behavioral units, and generates source-linked tests. The prepared worker transforms actual TypeScript/JSX with esbuild and runs React 19 components in jsdom using DOM Testing Library queries and React act for rendering, clicks and changes. External services, CSS imports and unavailable UI libraries use explicit mocks. Configuration, type declarations and application entrypoints are not counted as behavioral tests. These are inferred unit/component checks, not browser end-to-end tests, type checking, visual validation or complete feature coverage.

Unsupported runtimes now finish as `unsupported`, naming the detected language/framework and stating that no tests were submitted or executed. Supported repositories without a selectable unit finish as `no_tests`. A live scan/test request for `google/uuid` returned the Go-specific unsupported message without starting a task. Existing Jest/Vitest/typed suites are not executed directly by this node:test runner; supported source can receive generated unit checks.

A complete ARM64 worker image was built by the manual GitHub Actions workflow without AWS credentials, verified by content digests and published through the operator AWS profile. The API deployment is successful and the test stack is updated. Existing AWS-connected Windows/Mac 0.9.0 apps receive the interface on reload; no installer rebuild is required. `infra/verify_react_tests.py` exercises typed source, React state/callback behavior, Node isolation and a controlled formatted failure in the real private task.

Validation: 114 Python checks passed (two optional Docker integration checks skipped), 22 desktop/UI checks passed, and three worker-loader/reporter checks passed locally and on the ARM64 build runner. Private Fargate validation passed with three successful checks plus one intentionally failed case preserved with a nonzero exit code. The task retained UID 10001, no effective capabilities, no model/IAM credentials, read-only source/root and blocked general egress.

The fresh RetroGroove-Focus run `28a78029a7e5464d9107b7c56bb86d08` tested revision `33243a7e8ae95655f8c50b61cf669ecaf7b17e71`: seven generated files executed 24 checks, with 23 passed and 1 requiring review. Dark-mode callbacks, timer text, queue actions, settings callbacks, vinyl interactions and Audius utility/API behavior were checked with mocks. The remaining GrainOverlay style assertion saw an empty jsdom CSS value and needs browser/source review; it is not a confirmed defect. LofiGirlOverlay generation was rejected for invalid mock setup and remains explicitly uncovered. Other unselected application behavior is also uncovered.

An earlier 26-case run exposed terminal colour codes making XML diagnostics unreadable. The reporter now strips terminal formatting and replaces invalid XML controls, and the collector can read older ANSI-formatted reports. The original raw report and a pre-recovery report backup were retained; all original cases were recovered as 18 passes/eight review failures with a recorded recovery event. No assertions or outcomes were rewritten. The latest run above is a separate source-generated suite using stricter component-loader instructions. Generated code, assumptions, results, logs and reproducible dependency manifests remain workspace-scoped and downloadable; GitHub source repositories are not modified.

## Automatic private workspaces — desktop 0.9.0, 2 December 2026

Replaced the shared-key setup with anonymous installation registration. Windows and macOS default to the public AWS origin and automatically obtain separate workspace IDs and secret bearer tokens. Tokens are encrypted with asynchronous Electron safeStorage (DPAPI on Windows / Keychain-backed storage on macOS); only SHA-256 token hashes are stored in DynamoDB. Credentials are origin-bound, are not exposed to the renderer, and are stripped from external/redirect requests. No login or access-key field is required. Existing encrypted credentials are preserved on failures rather than replaced with an empty workspace.

API request context, S3/DynamoDB namespaces and both SQS worker protocols enforce workspace ownership for scans, graphs, retrieval, questions, activity, test reports, suite downloads and cancellation. Cross-scan repository history remains available within each workspace. Per-workspace demo quotas and registration limits use atomic expiring counters. Private Fargate tasks retain their existing isolation and receive only run-scoped S3 capabilities; the global one-test-at-a-time execution limit remains.

The administrator migration copied 29 legacy scans, 19 test runs and 50 history events into the existing Mac owner's private workspace without deleting originals. The app consumed and encrypted its one-time import; plaintext migration credentials were removed. New installations start empty. The prior Mac app was backed up, 0.9.0 installed, and its saved repository, seven budgetgurugram reports and history verified through the native UI without a setup prompt.

Validation: 106 Python tests passed (two optional integration tests skipped), 21 desktop checks passed, and GitHub Actions built/ran the Windows installer on Windows with automatic workspace creation and encrypted credential storage verified. Live AWS checks registered two independent installations, completed a real scan/semantic Q&A and a 27-case test job, and denied cross-workspace reads, downloads and cancellation. Generated checks retained their review-required result. Both 0.9.0 installers are published in the GitHub release and mirrored to the no-login AWS download portal. This is not a production security or load certification; accountless recovery depends on retaining local credentials/backups.

## Public AWS download portal — 2 December 2026

Published the existing product-tour website on AWS Amplify at `https://production.donn00vcpdsrw.amplifyapp.com`, with both app/branch basic authentication disabled and no website sign-in control. The approved design and latest compact laptop styling are preserved. The FAQ now describes the trained semantic retrieval already implemented in the backend. Mac 0.8.2 ARM64 DMG and Windows 0.8.3 x64 EXE are mirrored from the public GitHub releases to versioned paths on the same AWS site. The static download manifest avoids per-visitor GitHub API lookup/rate limits. No team key or model credentials are published.

Verified anonymous HTTPS access, security headers, complete hashes for both installers, ten simultaneous 1 KiB range requests and the live browser interface. This is a bounded download check, not a production load test. Deployment and verification are reproducible with `infra/deploy_website.py` and `infra/verify_website.py`; private state and local binaries are ignored by Git. A direct CloudFront distribution attempt required account verification; the failed empty setup was cleaned up after Amplify succeeded.

Multi-user backend ownership is not implemented by this deployment. Client IDs group activity, saved analyses/test reports remain shared, and the demo backend still needs privately supplied team configuration. The website README specifies a no-login anonymous-workspace token and ownership plan. The existing one-scan-worker / one-test-slot limits remain; downloading installers does not consume those workers.

## Repository-wide AWS test history — 2 December 2026

Fixed empty history when reopening the same repository through a new saved scan. Hosted test history now uses repository pointers and returns the latest 20 runs across scans, with original scan/commit labels and a warning that a report from another scan applies to its tested revision. Reports, generated suites and original metadata stay in place. Batched reads use the original run metadata, including status/commit updates from the existing coordinator. Local history remains per scan. Empty results and load errors are explicit, and Refresh worker retries history without replacing a displayed report.

The repeatable `infra/migrate_test_history.py --apply` migration indexes legacy runs without changing reports or executing tests. Validation: 99 Python tests passed (two optional integration tests skipped), and 14 desktop/Node checks passed. Regression coverage includes legacy migration/pagination/idempotence, repository isolation, live metadata from older workers, ordering/deduplication and UI report/empty/error states.

AWS deployment completed successfully, including the CloudFormation-managed DynamoDB batch-read permission. Migration indexed 19 existing run pointers without rewriting reports. Live API and Electron checks opened the newer `budgetgurugram` scan and verified all seven repository runs, the older report's eight generated files and 26 passed / one failed result, generated-code visibility and preservation of the displayed report on refresh. Another repository's history remained isolated, and trained semantic retrieval remained available. No repository tests were initiated for this fix. Hosted desktop users receive the update on reload without a new DMG.

## Trained semantic retrieval — 2 December 2026

Code search and grounded Q&A now share a persisted, versioned knowledge index. With the server's OpenAI key, `text-embedding-3-small` produces 512-dimensional document/query vectors. Natural-language source search is available in the RAG panel with snippets, file/line citations and the actual model/strategy label. The hash baseline remains explicitly labelled for key-free local use; embedding-provider errors do not silently downgrade retrieval. Q&A reuses the stored index rather than rebuilding an unpersisted index on every question. Evidence excerpts require no chat model, but semantic retrieval still calls OpenAI.

Index schema/model/dimension/content checks rebuild stale caches on use. Document windows and source snippets retain real line numbers. Indexes interleave symbols, documentation and imports, capped at 400 chunks and 5,000 source bytes per chunk. This is excerpt-based coverage with JSON vectors and exact cosine ranking, not full-file coverage, Chroma/FAISS or Neo4j. Optional hybrid retrieval uses reciprocal-rank fusion; semantic-only remains the default.

Validation: 96 Python tests passed, two optional integration tests skipped; all 12 desktop/Node checks passed. A real Electron browser against an isolated FastAPI fixture exercised code search, cited results, repository switching and the existing workspace flow with trained embeddings. A real ten-case synthetic retrieval experiment measured first-result file hits of 8/10 for semantic retrieval versus 1/10 for the hash baseline. This small fixture is not proof of general accuracy; see `eval/semantic_search_results.md` for all metrics and reproduction.

AWS rollout completed successfully using the existing AWS-managed OpenAI key; model keys remain server-only. Live checks migrated an old 101-chunk hash index to trained embeddings and verified S3 persistence/cache reuse, cited Q&A, context-free baseline and saved history. “Which routine stops the map’s ongoing motion?” retrieved `pauseMap` at `js/main.js:615`. A fresh AWS scan also built its graph and 142-chunk semantic index successfully. An Electron browser against the live endpoint verified code search and Q&A metadata. These checks did not run repository tests.

The source image preserves the installed runtime/dependencies and overlays compatible backend/frontend changes after verifying requirements files. Desktop users in hosted mode receive the cloud interface on reload without a new DMG. Earlier entries describe their historical state.

## Desktop 0.8.2 repository workspace — 1 December 2026

The start screen now shows repository entry and saved scans only. New and saved analyses open a separate workspace with a compact URL bar, Tests / Pull request tabs and RAG Q&A at the top. The code overview, impact map and repository activity remain below. A Repositories button returns home; hash routes preserve the selected analysis on reload and browser Back/Forward. Asynchronous responses are scoped to their selected repository so old answers, impact data and PR results cannot replace a newly opened scan. Hosted PR execution remains unavailable and explicitly disabled; AWS test generation/execution is unchanged.

Validation: the 12 desktop/Node checks passed. A real Electron browser against an isolated FastAPI fixture verified home-screen isolation, saved/new scans, Q&A, impact analysis, section links, Back/Forward, deep-link reload, delayed-response isolation, error handling and mobile layout. The bundled local app and live AWS navigation were also verified. The 0.8.2 Apple Silicon DMG checksum and bundled asset hashes passed; the installed app was replaced and reopened with its settings/device ID preserved. AWS rollout completed successfully. The previous app is retained in desktop/release/backups.

The frontend-only cloud image was created by infra/build_ui_image.py using the existing ECR image plus a frontend layer, retaining its runtime/backend. This avoids requiring a local Docker daemon for UI-only updates; backend/dependency changes still need a full image build.

## Desktop 0.8.1 header cleanup — 1 December 2026

Removed the Phase 2 / Impact Review badge and its status dot above the main heading. The AWS interface was deployed successfully and the live HTML was checked. The Apple Silicon 0.8.1 DMG was rebuilt and its checksum verified; packaged local and AWS-connected startup checks passed, as did the 12 desktop/Node checks. The installed app on this Mac was replaced and reopened, preserving its backend settings and device ID. The previous installed app was retained in desktop/release/backups for rollback. The new installer is desktop/release/AI-Codebase-X-Ray-0.8.1-arm64.dmg.

## Automatic test generation — 26–27 November 2026

Hosted **Generate & run tests** no longer requires a manually committed test.py. The coordinator detects executable existing suites and generates missing Python/JavaScript unit tests from selected actual source. Small CommonJS/ESM/browser modules and isolated functions are supported. The private Fargate image now includes Python/Pytest and Node.js/node:test. TypeScript/JSX, browser end-to-end tests, full coverage and arbitrary dependency installation remain future work.

The trusted generator obtains its OpenAI key from the selected Secrets Manager secret; test tasks still have no IAM task role or model credentials. Generation uses a separate configurable OPENAI_TEST_MODEL (default gpt-4.1), bounded modules/calls and fixed source loaders. Repository/model code runs only in the restricted worker, never in the API or coordinator. Large datasets are omitted from generated-only unit snapshots, with warnings.

Generated code, assumptions, source SHA, loader files, prompt hash, cases and logs are saved. The interface previews code and downloads a reproducible suite ZIP. GitHub is never modified. Failed generated checks produce review_required, preserving the original exit code/cases; no execution-driven assertion rewriting is used to force a pass. Unselected modules remain uncovered. Older milestone entries below describe the behavior at that time and are superseded by this entry.

Verification: 81 Python checks passed, including local Docker integration; 12 desktop/Node checks passed. Live Fargate checks verified Python and JavaScript UID/capability restrictions, missing credentials, blocked public-network access and read-only source/root. Python failure, timeout, cancellation and task cleanup were also verified against the new image. The existing-suite demo still ran its two Python tests successfully.

An Electron smoke test clicked **Generate & run tests** for the screenshot repository (Akshitwadhwa/budgetgurugram), which had no test suite. The real AWS coordinator generated eight files and executed 28 JavaScript checks at commit c2038fbcc7b00e14200cd119bc9a5e9e40492c9c: 25 passed, three failed and require review of inferred expectations or test setup. These are not three confirmed defects. Assertions were preserved. The UI displayed the saved generated code, provider and counts; the authenticated ZIP download matched the recorded loaders/code and commit, and the task stopped. Older reports remain in history, including intermediate loader-compatibility failures fixed during development. The API rollout is successful and the test stack is updated. Existing hosted Mac apps can force reload to get this UI; a new DMG is unnecessary.


## AWS Python test execution — 26 November 2026

Hosted feature testing now has a dedicated SQS queue, trusted coordinator and a private Fargate task per run. The coordinator pins the fresh checkout SHA, discovers feature/test associations without importing repository code, stages a sanitized snapshot, starts the task, persists reports and handles cancellation. DynamoDB stores the run index and a lease limiting the team to one active run; S3 stores detailed results and bounded logs. Execution tasks stop after their run. Docker Desktop is needed for developer image builds, not for using the hosted app.

The dedicated test VPC has no general internet route. Private endpoints support only image pulling, controlled S3 input/report exchange and logging. Test tasks have no IAM task role, model keys or GitHub credentials. A trusted bootstrap runs repository tests as UID 10001 with cleared effective capabilities, `no_new_privs`, read-only source/root filesystem and bounded resources/time. The image contains Python 3.12 and pytest; dependencies are not installed from repository build scripts.

Validation: 70 Python tests passed, including local Docker integration; eight UI/desktop tests passed. Actual Fargate checks verified unprivileged execution, credential isolation, blocked general egress, read-only root, passing/failing tests, timeout, cancellation and task cleanup. The real AWS coordinator scanned `navdeep-G/samplemod`, ran its two tests successfully, and saved the exact SHA, image digest, logs and report. The live API queue/history flow and coordinator cancellation were verified. An Electron smoke test clicked **Run Python tests**, waited for the AWS run to complete, and confirmed that the run button was enabled and saved history loaded. See `infra/TEST_EXECUTION.md` for deployment, verification and limits.

This runs existing Python tests and maps static evidence to feature candidates. It does not generate missing tests, install arbitrary dependencies, prove complete feature coverage or execute JavaScript tests. AI-search enhancements remain a later step; this work does not change existing model-key configuration. Earlier milestone descriptions below retain their original status.

Follow-up: a data-heavy repository without Python test files previously failed on the staging file limit before test discovery. The coordinator now checks for tests first and reports `no_tests` without staging datasets. The interface loads the latest report automatically, preserves it on worker refresh, and reports case counts and pre-execution errors. Hosted responses use `Cache-Control: no-store` to avoid obsolete status scripts. Regression checks: 72 Python tests and ten UI/desktop checks passed.

Live verification reran the affected commit and obtained `no_tests` without an execution task or staging error. The Mac UI automatically displayed that latest report. The demo repository's two existing tests also passed after this change; the original failed history entry remains preserved.

## AWS analysis and desktop 0.8 — 26 November 2026

The `e-app` branch now deploys the FastAPI API and a separate trusted scan worker to AWS ECS Fargate in Mumbai. The Mac app connects over managed HTTPS using a shared team key; there is no user login. SQS queues scans, private versioned S3 stores analyses/graphs/knowledge and activity payloads, DynamoDB stores jobs and metadata, and Secrets Manager holds configured model keys. CloudWatch provides structured request logs, worker logs, metrics, a dashboard and a queue-age alarm. Earlier local scans were copied to cloud storage without deleting originals.

Repository activity records questions, full answers and citations, retrieval queries, symbol searches and impact requests. The UI shows the latest 30 events for that repository and stable device pseudonym across its scans. This is shared-team access, not authenticated per-user isolation. The original hash-vector retrieval and NetworkX graph implementation remain; this change does not add semantic embeddings or Neo4j.

Validation: 64 Python tests passed with local Docker integration enabled; five desktop configuration/header tests passed. A real AWS scan of `psf/requests`, graph retrieval, offline answer, GPT answer, access-key rejection and device-scoped durable history were checked. The desktop cloud connection also passed a smoke test, including configured GPT, the graph module and disabled unsupported CI controls. A public-DNS diagnostic was used because this network's router cached an early missing endpoint; the Mac app uses secure DNS for generated ECS addresses without changing macOS settings.

Cloud repository test execution is deliberately not enabled yet. Local Docker tests still work in built-in mode. The next stage is a separate restricted Fargate test execution path; the trusted API and analysis worker never execute repository tests. This is a paid team-preview deployment; production hardening, per-user ownership, quotas and load testing remain. See `infra/README.md` and `desktop/README.md`.

Follow-up: corrected the cloud testing panel so it explains that AWS tests are not enabled, instead of instructing hosted users to start Docker Desktop. Unsupported cloud test history no longer overwrites the worker status. Two additional frontend regression checks cover local and cloud behavior (seven desktop/UI checks total).

The entries below describe earlier milestones.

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
