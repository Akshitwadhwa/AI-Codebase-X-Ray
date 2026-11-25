# AI Codebase X-Ray for macOS

Desktop preview on branch `e-app`. There is no login. The Apple Silicon DMG includes Electron, the Python runtime, FastAPI, parsers, and frontend. Users do not need to start a server or install Python. Public GitHub ingestion needs internet access; the current graph library also loads from a CDN.

## Install

Open `desktop/release/AI-Codebase-X-Ray-0.7.0-arm64.dmg`, drag the application to Applications, and launch it. This development build is unsigned and not notarized. macOS may require approving it in System Settings → Privacy & Security. A signed/notarized build is required for wider distribution. This artifact targets Apple Silicon Macs; Intel needs a separate build with an Intel Python runtime.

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

## Connect AWS later

Choose **App → Backend Settings**, select **Hosted backend (AWS)**, and enter the HTTPS origin, for example `https://api.example.com`. Save and restart. The hosted FastAPI service must expose the existing API and serve the frontend at `/`. Local history does not automatically migrate to the hosted backend. AWS deployment is not included in this change.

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
