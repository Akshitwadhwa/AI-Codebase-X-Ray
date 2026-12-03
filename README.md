# AI Codebase X-Ray

The public [Mac and Windows download website](https://production.donn00vcpdsrw.amplifyapp.com) is hosted on AWS Amplify with no website login. See [website deployment and user-isolation limits](website/README.md). Desktop 0.9.0 creates a private anonymous workspace automatically, with no account or key entry.

## Desktop preview

The `main` branch includes the desktop/AWS implementation, trained semantic search and repository-wide test history. Windows and Apple Silicon macOS apps default to AWS and automatically register separate workspaces. Version 0.9 stores its secret token using OS encryption and enforces ownership for scans, questions, graphs, retrieval and test reports. macOS also has an optional bundled local backend. See [teammate setup and contribution workflow](CONTRIBUTING.md), [desktop setup](desktop/README.md) and [AWS deployment, storage and monitoring](infra/README.md). Build the installer with `npm run desktop:dmg` after installing the desktop build dependencies.

Paste a public GitHub URL in the app or local browser UI. The backend clones it temporarily, scans the code, and saves a structured analysis. You can reopen scans, ask cited questions, inspect graphs and review impact. In AWS mode, cloning and analysis run on AWS; the Mac does not clone the repository. **Generate & run tests** creates missing Python, JavaScript, TypeScript and React component unit tests automatically and executes them in a private Fargate task. Code, assumptions, results and history are saved; GitHub is not modified. Failing AI-inferred checks require review. Built-in mode uses a configured local Docker worker. See [AWS test execution and limits](infra/TEST_EXECUTION.md).

In hosted mode, **Previous test runs** shows the latest 20 runs across saved scans of the same repository within your workspace. Each entry identifies its source scan and tested commit. A report from another scan describes that revision, not the newly scanned code. Empty history and loading errors have explicit messages. Local built-in history remains scoped to its scan.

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

The scan keeps source-symbol snippets and short excerpts of the README, `.gitignore`, dependency files, and compose files. Retrieval uses the saved knowledge chunks for the grounded answer. Expand **Search repository code** in the RAG area to search directly in natural language and inspect source snippets with file/line citations. The interface reports the actual retrieval model and strategy; similarity scores are ranking signals, not confidence probabilities.

With a configured OpenAI key, code chunks and questions use `text-embedding-3-small` embeddings (512 dimensions). This supports meaning-based search even when a question uses different words from the source. The same saved index supplies Q&A context. Without an embedding key, an explicitly labelled keyword/hash baseline remains available. A failed configured provider returns an error rather than silently switching to that baseline.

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
- `{id}.knowledge.json` holds document, import, and symbol chunks with embedding vectors, model identity, dimensions, schema version and content fingerprint. Retrieval ranks those chunks by cosine similarity. Old or incompatible indexes rebuild on their next use; unchanged indexes are reused.

The current index is bounded to 400 chunks, with source snippets capped at 5,000 UTF-8 bytes. It covers the excerpts saved by the scanner, not every line in a large repository. Vectors stay in local/S3 JSON and use exact cosine search; a separate vector database has not been introduced.

Questions, answers with citations, retrieval searches, symbol searches and impact requests are recorded by repository and device. The activity panel reopens that history across scans of the same repository. There is no user login. Hosted requests use a private workspace bearer token; a device ID alone grants no access. New installations cannot list or read another workspace’s records. See [cloud data handling](infra/README.md).

## Model providers

The question dropdown always includes **Evidence excerpts (no chat model)**. This option formats retrieved evidence without a chat-model call; semantic retrieval can still call the embedding provider. The dropdown also lists a cloud chat provider when its key is set in `.env`:

| Provider | Environment variable | Default model |
| --- | --- | --- |
| GPT | `OPENAI_API_KEY` | `gpt-4o-mini` |
| Claude | `ANTHROPIC_API_KEY` | `claude-3-5-haiku-20241022` |
| Gemini | `GEMINI_API_KEY` | `gemini-3.8-flash` |
| Grok | `XAI_API_KEY` | `grok-3` |

Keys stay on the server.

Embedding configuration is separate from the chat model:

```dotenv
XRAY_EMBEDDING_PROVIDER=auto
XRAY_EMBEDDING_MODEL=text-embedding-3-small
XRAY_EMBEDDING_DIMENSIONS=512
```

`auto` selects OpenAI when `OPENAI_API_KEY` exists, otherwise the hash baseline. Set `XRAY_EMBEDDING_PROVIDER=hash` for fully local retrieval, or `openai` to require trained embeddings. Trained retrieval defaults to `semantic`; optional `XRAY_RETRIEVAL_STRATEGY=hybrid` combines semantic ranking with exact token matches. Changing the model/dimensions invalidates the saved vector cache. Indexed excerpts and search queries are sent to OpenAI when using that provider; the API key stays on the backend (AWS Secrets Manager in hosted mode).

The [retrieval experiment](eval/semantic_search_results.md) compares the hash baseline, trained semantic search and hybrid search on ten labelled synthetic cases. Reproduce it with `python -m eval.run_retrieval_eval` and a configured OpenAI key. This small fixture is an initial comparison, not a general accuracy claim.

To score a name-only baseline against the scan-backed answer:

```bash
python -m eval.run_eval --provider offline
```

## Configuration

Copy `.env.example` to `.env` if you need a GitHub token for higher API limits, or keys for the cloud models. The app loads this file automatically. Do not commit tokens. Public repositories can be analysed without a token, but a token is recommended for repeated demonstrations. The same token is used when the pull-request check calls GitHub.
