# Working on AI Codebase X-Ray

Start new work from the latest `main`. It contains the backend, frontend, desktop shell, AWS infrastructure, semantic-search evaluation and automated tests. Saved scans, generated user tests, model keys, private AWS deployment manifests and installer builds are stored separately and are not part of a source clone.

## Clone and run the browser development interface

Install Git and Python 3.12 or later. The current local validation uses Python 3.14. GitHub write access is required to push to this repository; the owner must add teammates as collaborators if they do not already have access.

```bash
git clone https://github.com/Akshitwadhwa/AI-Codebase-X-Ray.git
cd AI-Codebase-X-Ray
git switch main
git pull --ff-only origin main
```

On macOS/Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8001
```

On Windows, use PowerShell from the project folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8001
```

Open <http://127.0.0.1:8001>. FastAPI serves the frontend directly, so this browser workflow does not require a separate frontend server or npm installation. The Windows commands describe source development; this branch's packaged desktop build is configured for Apple Silicon macOS.

Keep `.env` private. Empty model keys permit the labelled hash-search baseline and evidence excerpts. For trained semantic search and GPT answers on a local backend, configure your own `OPENAI_API_KEY` in `.env`. `XRAY_EMBEDDING_PROVIDER=auto` selects the trained provider when that key exists. Never put keys in frontend files or commit them.

Local runs create their own `data/` and do not automatically load AWS scans/history. Desktop 0.9.0 connects to the configured AWS backend and registers an anonymous workspace automatically. No team key or login is required. A workspace token is encrypted by the operating system and attached only to API requests at that backend origin. AWS retains the model keys; teammates do not need AWS credentials to use the app. See [AWS operations](infra/README.md) for deployment work requiring separately authorised AWS access.

## Check changes

From the project root, using the virtual environment's Python:

```bash
python -m pytest -q
```

Activate the environment first, or replace `python` with `.venv/bin/python` on macOS/Linux or `.\.venv\Scripts\python.exe` on Windows. `requirements-dev.txt` includes the AWS SDK and Moto mocks, so cloud regression tests run without real AWS credentials. Tests use the deterministic hash provider and mocked model calls; they do not require paid model requests. Optional local-container integration tests need a prepared Docker worker and are skipped when that integration is not enabled.

For desktop/JavaScript checks, install Node.js 22.12 or later:

```bash
npm ci
npm run desktop:check
```

See [desktop documentation](desktop/README.md) for the Electron workspace smoke test and macOS installer build. Running `python -m eval.run_retrieval_eval` is a separate paid-provider experiment requiring a configured OpenAI key; its small synthetic results are documented in [the evaluation report](eval/semantic_search_results.md).

## Make a change and share it

Use a branch per task so teammates can work independently:

```bash
git switch main
git pull --ff-only origin main
git switch -c feature/your-change
# Make changes and run the relevant checks.
git add path/to/changed-file
git diff --cached
git commit -m "Describe the resulting behavior"
git push -u origin feature/your-change
```

Open a pull request into `main`. For continued work on `e-app`, update it from `main` before editing: `git switch e-app`, `git fetch origin`, then `git merge origin/main`. Review and resolve any conflicts before committing. Keeping a branch current reduces conflicts; no workflow can guarantee that future overlapping edits will never conflict. Avoid force pushes to shared branches.

Commit application source, tests, dependency manifests, sanitised `.env.example`, infrastructure templates/scripts and documentation. Keep `.env`, `.aws/`, `desktop-config.json`, private deployment/verification JSON, `data/`, logs, virtual environments, `node_modules/`, signing keys and installer outputs out of Git. The existing `.gitignore` excludes these local files. Inspect `git status` and the staged diff before each push.
