# AI Codebase X-Ray for Windows and macOS

Desktop preview source is included in `main`; see [contribution setup](../CONTRIBUTING.md) for a fresh clone. There is no login. The Apple Silicon DMG includes Electron, the Python runtime, FastAPI, parsers, and frontend. Users do not need to start a server or install Python. Public GitHub ingestion needs internet access; the current graph library also loads from a CDN.

## Install

Download version **0.9.0** from <https://production.donn00vcpdsrw.amplifyapp.com>. Windows uses the x64 EXE; Apple Silicon macOS uses the ARM64 DMG. Install over the previous version to preserve app data. No Python, Docker, AWS key, team key or login is required for hosted use.

On first launch the app connects to AWS, generates an installation ID, and receives a new workspace ID and secret token. Windows DPAPI or macOS Keychain-backed Electron safeStorage encrypts the credential on disk. Future launches reuse it. Every API request is scoped to that workspace, including scans, knowledge indexes, questions, test reports, generated-suite downloads and cancellation. A fresh installation starts with an empty workspace.

Installers are unsigned demo builds; macOS is not notarized. This Mac artifact targets Apple Silicon. Existing 0.8.x clients need this installer update because their shared-key setup flow is bundled in the desktop shell. Cloud UI-only updates after upgrading still load on reload.

## Local data and configuration

In optional built-in macOS mode, the app starts its own backend on a dynamically selected loopback port and stops it when you quit. It does not depend on the browser server at port 8001.

Use **App → Open Data Folder** for:

- `analyses/`: scans, graph caches, and knowledge indexes.
- `backend.env`: optional provider credentials and scanner limits. Edit locally and restart the app. No developer credentials or repository `.env` are shipped in the installer.
- `desktop-config.json`: backend selection.
- `backend.log`: backend diagnostics.

Default path: `~/Library/Application Support/AI Codebase X-Ray/`. Desktop history starts separately from the source checkout. To reuse earlier local scans, quit the app and copy the JSON files from the source checkout's `data/analyses/` into this `analyses/` directory. Keep the original files.

Evidence excerpts need no chat model; trained retrieval can still call the embedding provider. Built-in mode can use the explicit hash baseline without cloud model keys. To enable GPT, add a valid `OPENAI_API_KEY` to `backend.env`. Keys configured for a hosted backend belong on that server instead.

Version 0.7 adds feature discovery and restricted Python test execution. Install and start Docker Desktop, choose **App → Set Up Test Worker**, then use **Feature discovery and restricted tests** on an analysis. Test reports and progress are saved in `test-runs/`. The default worker has Python and pytest only; extra project dependencies require a prepared image. The older combined PR-check UI remains disabled in the desktop app. See [worker setup and limitations](../workers/README.md).

## Connect AWS

AWS is the default. **App → Backend Settings** is an advanced option for changing the backend origin; no access-key field exists. Each backend origin gets its own encrypted workspace credential. macOS can also use the built-in backend. Model keys remain in AWS Secrets Manager.

`workspace-credentials.json` contains encrypted credentials, never a plaintext token. Keep it and the OS credential store when updating. Losing both local credentials and their backups loses anonymous workspace access; there is no account/password recovery flow. A rejected saved credential is preserved rather than silently replaced with a new empty workspace.

The administrator-only `infra/migrate_workspace.py` copies legacy shared records into a chosen owner's private workspace without deleting originals. Its one-time private import is encrypted and removed when the app starts. Other installations do not inherit that legacy history. Do not distribute your credential file to teammates.

Hosted analysis, cited semantic search, private activity and Python/JavaScript test generation are available. Tests run in a private Fargate task. Reports from other scans of the same repository remain visible within your workspace. Tests are bounded unit checks with inferred expectations, not complete feature validation. See [cloud test execution](../infra/TEST_EXECUTION.md).

For generated ECS `.on.aws` addresses, the app uses Cloudflare DNS over HTTPS with system DNS fallback, through [Electron's resolver](https://www.electronjs.org/docs/latest/api/app#appconfigurehostresolveroptions). This avoids stale router DNS responses without changing macOS network settings. Other hosted domains use the default resolver.

In hosted mode, frontend and backend fixes are deployed to AWS. Use **View → Reload** (⌘R) to load the updated interface; these fixes do not require another DMG. Changes to the desktop shell or bundled local backend require a new installer. The feature-testing panel shows the AWS queue/worker status; local Docker setup instructions apply only in built-in mode. See [cloud test execution and limits](../infra/TEST_EXECUTION.md).

## Build

Use Node.js 22.12+ (or a current supported LTS), Python 3.14, and macOS on the target architecture:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -r desktop/requirements-build.txt
npm ci
npm run desktop:check
npm run desktop:dmg
```

For development: `npm run desktop:dev`. It uses the repository's `.venv` but keeps desktop data and credentials separate. `npm run desktop:pack` produces the `.app` without a DMG.

## Verify the repository workspace UI

Start the isolated fixture API from the project root:

```bash
.venv/bin/python desktop/tests/workspace_fixture.py
```

In another terminal:

```bash
node_modules/.bin/electron desktop/tests/workspace.smoke.cjs
```

This checks both screens, saved/new scan navigation, offline Q&A, impact analysis, browser Back/Forward, deep-link reload, delayed-response isolation, error handling and mobile layout. The test uses isolated fixture analyses and stubs repository ingestion; it does not run untrusted repository code or modify your saved app data.
