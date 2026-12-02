# Public desktop download website

The existing product-tour design is hosted on **AWS Amplify Hosting**:

<https://production.donn00vcpdsrw.amplifyapp.com>

Visitors need no account or website login. Mac and Windows buttons download the actual published installers from versioned paths on this AWS site. A static `downloads.json` records their release versions, byte sizes and SHA-256 hashes. The page does not depend on visitor GitHub API requests, and contains no backend access key or model credentials. Source/release links still lead to GitHub.

The portable source retains the approved design, including its latest compact laptop styling. The illustrative product tour does not perform real repository scans. Source scanning and test execution happen in the desktop application against its configured backend.

## Preview

From the repository root:

```bash
python3 -m http.server 18771 --bind 127.0.0.1 --directory website
```

Open <http://127.0.0.1:18771>. No build or npm dependencies are required. The versioned binary paths are hosted on AWS and are not copied into this source folder, so a local preview displays the links but does not serve installers.

## Publish and verify

Use authorised AWS CLI credentials and GitHub CLI access to the public releases. Install the cloud dependencies in the project's virtual environment.

```bash
.venv/bin/python infra/deploy_website.py
.venv/bin/python infra/verify_website.py
```

The publisher reuses the existing Amplify app, disables basic authentication, verifies release hashes, and uploads only five public website files plus the two installers. Signed upload URLs remain in memory. Local binaries stay under ignored `desktop/release/`; private deployment/verification state stays under ignored `infra/.website-*.json`. New release versions can be selected with `--mac-tag` and `--windows-tag`. A changed binary requires a new versioned path. Use `--resume` to observe a deployment already started rather than creating another app.

Amplify manages HTTPS delivery and caching separately from the ECS analysis API. An initial direct CloudFront provisioning attempt was refused by AWS pending account verification; Amplify's managed hosting was successfully used instead. No changes to the live analysis service or shared backend key are needed for this portal.

Verification checks anonymous access, security headers, both complete installer hashes and ten parallel range requests. That small concurrency check does not establish production capacity or app-level user isolation. Download requests are not verified installation counts or a reliable count of unique people; no installation tracking or visitor login has been implemented.

## Downloads, jobs and data privacy

Every visitor downloads the same application binary. Each normal desktop profile creates its own stable random client ID and local data/configuration. The current hosted API is still a **shared team preview**: saved analyses are listed globally, and test history is shared by repository. Question/search activity is grouped by device ID; that ID is not an authenticated ownership boundary. Public download availability does not make backend records private to individual users. Hosted setup still requires a team access key supplied privately by the demo administrator.

Private workspaces without a visible login screen would require a separate backend change:

1. Issue a random installation/workspace ID and a secret access token; keep the token in the operating system credential store and its hash on the server.
2. Store scan metadata, questions, generated tests, execution reports and S3 artifacts under that workspace.
3. Enforce workspace ownership on every list, read, download, start and cancel endpoint. Include the workspace in cache/history keys and test-history pointers.
4. Carry workspace and job IDs through SQS workers, with per-workspace quotas and bounded global concurrency.
5. Verify with two independent clients that neither can list, read or cancel the other's jobs or artifacts, including when an object ID is known.

Those ownership controls are planned, not implemented by this static-site deployment. Current scans use separate job IDs/temporary workspaces, SQS has one trusted scan worker, the API scales from one to two tasks, and cloud tests use one global execution slot. Ten simultaneous downloads do not consume those analysis/test slots. Ten test requests would need queued admission and bounded worker scaling; current test admission reports busy while the single global slot is occupied.
