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

Verification checks anonymous access, security headers, both complete installer hashes and ten parallel range requests. That small concurrency check does not establish production capacity or app-level user isolation. Download requests are not verified installation counts or a reliable count of unique people; workspace registrations record first-launch activations, but do not establish a count of unique people. No visitor login or installation analytics dashboard is provided.

## Downloads, jobs and data privacy

Every visitor downloads the same application binary. Desktop 0.9.0 automatically registers an anonymous installation/workspace and encrypts its secret access token with OS-backed Electron safeStorage. No login or manual key setup is required. Workspace tokens are hashed on the server; IDs alone grant no access.

Scans, graph/knowledge artifacts, question history, generated tests and execution reports are stored under workspace-specific S3/DynamoDB prefixes. Ownership applies to every API list, read, source-search, download and cancellation request. SQS jobs carry the workspace ID through analysis and test workers. Cross-scan history remains available only within that workspace. Legacy shared data was copied to the existing owner's workspace by an administrator; new installations start empty.

Basic demo limits are 30 scan attempts, 300 model/search attempts and 10 test-start attempts per workspace per day, plus registration limits. These counters are atomic and expire through DynamoDB TTL. This is an anonymous demo identity, not an authenticated human account or a production security certification. Removing local credentials loses access unless a backup is available.

Current SQS scanning has one trusted worker; the API scales from one to two tasks, and cloud tests use one global execution slot. Ten simultaneous downloads do not consume those workers. Further parallel test execution needs bounded worker scaling/admission. Verified live behavior includes two independent workspace tokens, a real scan/semantic Q&A/test job, and denial of cross-workspace report reads, downloads and cancellation.
