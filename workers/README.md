# Restricted feature testing

Hosted mode uses a separate AWS queue, coordinator and private Fargate test task; Docker Desktop is not required by app users. Hosted mode automatically generates missing Python/JavaScript unit tests and saves source-linked code, assumptions and results. Failed inferred expectations require review. See [AWS execution, deployment and limits](../infra/TEST_EXECUTION.md). The instructions below apply to built-in local mode.

## Use in the Mac app

1. Install and start Docker Desktop.
2. Choose **App → Set Up Test Worker**. First setup downloads a trusted Python base image and pytest. Repository code is not used to build this image.
3. Scan or reopen a repository and open **Feature discovery and restricted tests**.
4. Review the candidates and click **Run Python tests**.
5. Inspect progress, the tested commit SHA, matching cases, warnings, logs, and saved run history.

For source development, run `npm run worker:build`. The image must exist on the machine running FastAPI. When connecting AWS, worker setup belongs on the backend, not the client.

## Automation and scope

In built-in local mode, static analysis identifies module candidates and Python HTTP routes during a fresh run. Test associations use resolved imports and matching filenames. Associations are file-level, not proof that each business behaviour is covered. The existing Python suite runs once, then case results are associated with candidates. Unmatched features are never marked passed. Automatic generation and JavaScript execution are available in hosted AWS mode. TypeScript execution remains future work.

A run clones a fresh checkout, records its exact SHA, stages a bounded snapshot, and analyses that snapshot. The earlier saved scan may be older. `.git`, `.env*`, known key files, binaries, and symlinks are excluded. Test outputs remain untrusted evidence, not independent certification.

## Worker restrictions

- No host bind mounts or Docker socket. Input is streamed as a bounded archive into disposable temporary storage.
- Non-root UID/GID 10001; read-only root filesystem; all capabilities dropped; no new privileges; default Docker seccomp restrictions retained.
- Network disabled; no host API credentials forwarded.
- One CPU, 512 MB memory/swap ceiling, 64 processes, 128 MB temporary storage, file-size limits, 120-second test timeout, and bounded logs/reports.
- Reports are parsed as data, never extracted onto the host.
- Containers are removed after success, failure, timeout, or cancellation. Known interrupted jobs are marked and cleaned on restart.

This is a hardened local baseline, not a security certification or a complete public multi-tenant service. Use an updated Docker runtime. Public deployment needs a dedicated worker environment, additional isolation, access control, and a reviewed configuration.

## Dependencies and limitations

The default image contains Python 3.12 and pytest only. No repository Dockerfile or dependency installer runs on the host or during test execution. Missing dependencies produce collection errors. To support a particular project, prepare a reviewed image with its dependencies and the same trusted runner/label; set `XRAY_TEST_IMAGE` on the backend. Runs record the immutable image ID.

The new flow works in the desktop app. Its older combined PR-check UI remains disabled; web PR-test execution also delegates to Docker with no host-pytest fallback.

One background feature job runs at a time per backend process. JSON reports live in `data/test-runs/` or the desktop Application Support `test-runs/` directory. Cancellation waits for an ongoing clone operation, then stops the test container. AWS should replace this in-process scheduler with a durable queue.

## APIs

- `GET /api/testing/status`
- `GET /api/analyses/{id}/features`
- `POST /api/analyses/{id}/test-runs`
- `GET /api/analyses/{id}/test-runs`
- `GET /api/test-runs/{run_id}`
- `POST /api/test-runs/{run_id}/cancel`

## Validation

```bash
npm run worker:build
XRAY_TEST_INTEGRATION=1 .venv/bin/python -m pytest -q
```

Controlled Docker fixtures check non-root execution, denied root-filesystem writes, blocked networking, absent host credentials/socket, report collection, timeout, and cleanup. These checks do not prove resistance to container-runtime vulnerabilities or all possible malicious repositories.
