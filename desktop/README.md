# AI Codebase X-Ray for macOS

Desktop preview source is included in `main`; see [contribution setup](../CONTRIBUTING.md) for a fresh clone. There is no login. The Apple Silicon DMG includes Electron, the Python runtime, FastAPI, parsers, and frontend. Users do not need to start a server or install Python. Public GitHub ingestion needs internet access; the current graph library also loads from a CDN.

## Install

Open `desktop/release/AI-Codebase-X-Ray-0.8.2-arm64.dmg`, drag the application to Applications, and launch it. Replace the previous app when updating; data in Application Support is preserved. Version 0.8.2 adds a start screen with repository entry and saved scans, followed by a separate workspace with tests, pull-request availability and RAG at the top. Code exploration, impact analysis and activity remain below. Workspace links support reload and Back/Forward navigation. The earlier Phase 2 badge stays removed. This development build is unsigned and not notarized. macOS may require approving it in System Settings → Privacy & Security. A signed/notarized build is required for wider distribution. This artifact targets Apple Silicon Macs; Intel needs a separate build with an Intel Python runtime.

## Local data and configuration

The app starts its own backend on a dynamically selected loopback port and stops it when you quit. It does not depend on the browser server at port 8001.

Use **App → Open Data Folder** for:

- `analyses/`: scans, graph caches, and knowledge indexes.
- `backend.env`: optional provider credentials and scanner limits. Edit locally and restart the app. No developer credentials or repository `.env` are shipped in the installer.
- `desktop-config.json`: backend selection.
- `backend.log`: backend diagnostics.

Default path: `~/Library/Application Support/AI Codebase X-Ray/`. Desktop history starts separately from the source checkout. To reuse earlier local scans, quit the app and copy the JSON files from the source checkout's `data/analyses/` into this `analyses/` directory. Keep the original files.

Offline excerpts work without cloud model keys. To enable GPT, add a valid `OPENAI_API_KEY` to `backend.env`. Keys configured for a hosted backend belong on that server instead.

Version 0.7 adds feature discovery and restricted Python test execution. Install and start Docker Desktop, choose **App → Set Up Test Worker**, then use **Feature discovery and restricted tests** on an analysis. Test reports and progress are saved in `test-runs/`. The default worker has Python and pytest only; extra project dependencies require a prepared image. The older combined PR-check UI remains disabled in the desktop app. See [worker setup and limitations](../workers/README.md).

## Connect AWS

Choose **App → Backend Settings**, select **Hosted backend (AWS)**, and enter the HTTPS origin and shared team access key. Save and restart. No user login is required. The app automatically attaches the team key only to that backend and uses a stable device ID for repository activity history. Model keys remain in AWS Secrets Manager. See [AWS deployment and connection commands](../infra/README.md); the private configuration script can connect this Mac without printing keys. Existing scans can be imported through the deployment script. Hosted analysis, graphs, retrieval, questions, history and automatic Python/JavaScript test generation are available. **Generate & run tests** creates missing tests in a temporary workspace, runs them in a private Fargate task and saves code, assumptions and results. Failed inferred checks are flagged for review. No test file needs to be committed to GitHub. Hosted UI updates load from AWS: use **View → Force Reload** (⌘⇧R) if the old panel is visible; this cloud update does not need a new DMG. Local Docker tests remain available in built-in mode.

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
