# AI Codebase X-Ray

## macOS desktop preview

The `e-app` branch includes an Apple Silicon macOS app with a bundled local backend and a hosted AWS mode. Version 0.8 adds a shared team access key and repository question/search history. See [desktop setup](desktop/README.md) and [AWS deployment, storage and monitoring](infra/README.md). Build the installer with `npm run desktop:dmg` after installing the desktop build dependencies.

Paste a public GitHub URL in the app or local browser UI. The backend clones it temporarily, scans the code, and saves a structured analysis. You can reopen scans, ask cited questions, inspect graphs and review impact. In AWS mode, cloning and analysis run on AWS; the Mac does not clone the repository. **Generate & run tests** creates missing Python/JavaScript unit tests automatically and executes them in a private Fargate task. Code, assumptions, results and history are saved; GitHub is not modified. Failing AI-inferred checks require review. Built-in mode uses a configured local Docker worker. See [AWS test execution and limits](infra/TEST_EXECUTION.md).

## Run locally

From this project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8001
```

Open <http://127.0.0.1:8001>. API documentation is available at <http://127.0.0.1:8001/docs>.

After the first installation:

```bash
./run_demo.sh
```

## What you can do

### Analyze a repository

The start screen contains repository entry and saved scans. Opening or scanning a repository navigates to its own workspace, with Tests / Pull request tabs and RAG Q&A first, followed by code exploration, impact analysis and activity. Use **← Repositories** to switch scans. Workspace URLs use `#/analysis/ANALYSIS_ID`, so reload and Back/Forward retain the selected scan. The hosted pull-request check remains unavailable; use the AWS test runner.

Paste a public GitHub URL and choose **Analyze repository**. The server performs a shallow Git clone in a temporary directory. If Git is unavailable, it downloads a GitHub archive instead, then deletes the checkout. The scan covers Python, JavaScript, and TypeScript, using Tree-sitter for classes, functions, methods, imports, tests, and `CONTAINS`, `IMPORTS`, `CALLS`, and `INHERITS` relationships.

The page shows the repository name, a saved 12-character analysis id, the primary language, the branch, and counts for files, folders, source files, classes, functions, imports, and tests. It also lists files, symbols with file and line, those relationship edges, and any warnings.

### Reopen a scan

Choose a repository in **Saved scans**, or expand **Open by analysis ID**, paste its 12-character id and choose **Open saved analysis**.

### Ask a question

After a scan, ask about the repository. The answer shows file citations. **Compare** can send the same question to a second provider, or run **Without RAG** (the same model, with only the repository name). Selecting a symbol also shows a short RAG explanation from the chosen provider.

The scan keeps short excerpts of the README, `.gitignore`, dependency files, and compose files, and retrieval uses the saved knowledge chunks for the grounded answer.

### Review a symbol

Search a function, class or method in **Impact map**. The review shows the containing file and line range, a snippet, callers, callees, base classes, imports, tests, risk flags, files to review, and unresolved calls. **Include callers of callers** widens the neighborhood.

The symbol reply also lists tests the graph already links (file and reason), the conventional path for a new test of that source file, and the pytest command for the file to create or extend. Offline excerpts build that paragraph from the graph. GPT, Claude, Gemini, and Grok receive the same test files and suggested path in the prompt.

The neighborhood map shows the selected symbol, callers, callees, class, tests, and imports. **Import map** is the architecture view. Opening a review file shows its symbols, imports, importers, and tests.

### Run pytest on a pull request

On the same page, paste a pull request URL, or a repository URL plus a branch. The base branch defaults to `main`. Choose **Run check**.

The page shows the pull request title, author, state, and head → base (or ref → base), the commit count and ahead/behind, changed files, GitHub Actions and check runs when GitHub returns them, the pytest command, exit code, stdout, and stderr, and the contents of changed files. The server clones that ref, runs `python -m pytest`, then deletes the checkout. This check is separate from the saved scan.

## How data is stored

In local browser mode, analyses are JSON files under `data/analyses/` (ignored by Git). The desktop built-in mode uses its Application Support folder. In AWS mode, private S3 stores these artifacts and DynamoDB stores metadata and repository/device history pointers.

- `{id}.json` is the analysis.
- `{id}.graph.json` is a graph cache. NetworkX is built from that JSON.
- `{id}.knowledge.json` holds document, import, and symbol chunks with local-hash vectors (`local-hash-v1`). Retrieval ranks those chunks by cosine similarity.

Questions, answers with citations, retrieval searches, symbol searches and impact requests are recorded by repository and device. The activity panel reopens that history across scans of the same repository. There is no per-user login; device pseudonyms are not authenticated account isolation. See [cloud data handling](infra/README.md).

## Model providers

The question dropdown always includes **Offline excerpts**. It also lists a cloud provider when its key is set in `.env`:

| Provider | Environment variable | Default model |
| --- | --- | --- |
| GPT | `OPENAI_API_KEY` | `gpt-4o-mini` |
| Claude | `ANTHROPIC_API_KEY` | `claude-3-5-haiku-20241022` |
| Gemini | `GEMINI_API_KEY` | `gemini-3.8-flash` |
| Grok | `XAI_API_KEY` | `grok-3` |

Keys stay on the server.

To score a name-only baseline against the scan-backed answer:

```bash
python -m eval.run_eval --provider offline
```

## Configuration

Copy `.env.example` to `.env` if you need a GitHub token for higher API limits, or keys for the cloud models. The app loads this file automatically. Do not commit tokens. Public repositories can be analysed without a token, but a token is recommended for repeated demonstrations. The same token is used when the pull-request check calls GitHub.
