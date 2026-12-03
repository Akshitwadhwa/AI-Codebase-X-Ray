# AWS analysis deployment

Windows and macOS desktop clients automatically connect to the hosted API and register private anonymous workspaces. No login or team-key entry is required. The API issues a random workspace token, stores only its SHA-256 hash, and authorises every protected request using that token. The desktop encrypts it using OS-backed safeStorage and attaches it only to API requests at its configured HTTPS origin. Model keys remain in Secrets Manager.

```mermaid
flowchart LR
    Mac[Desktop app with encrypted workspace token] -->|HTTPS and bearer token| API[Workspace-authorised FastAPI on ECS Fargate]
    API -->|Scan job| Q[SQS]
    Q --> Worker[Trusted analysis worker on Fargate]
    Worker -->|Shallow clone| GH[Public GitHub repository]
    Worker --> Data[S3 artifacts and DynamoDB metadata]
    API --> Data
    API --> Models[Configured GPT or other model API]
    Secrets[AWS Secrets Manager] --> API
    API --> CW[CloudWatch logs and metrics]
    Worker --> CW
```

## Stored data

| Service | Data / purpose |
| --- | --- |
| S3 | Private, encrypted, versioned analysis, graph and knowledge JSON; questions, answers, citations and search events. |
| DynamoDB | Scan jobs, saved-analysis listing, and pointers to repository history. On-demand capacity and point-in-time recovery are enabled. |
| SQS | Durable scan queue and dead-letter queue. One worker processes one scan at a time. |
| Secrets Manager | Model API keys and optional GitHub token. The legacy team key may remain for rollback, but the current API does not accept it. The API fetches keys at startup; redeploy after rotating them. |
| CloudWatch | Request IDs, paths, status and duration; worker errors; 14-day diagnostic logs, Container Insights, dashboard and queue-age alarm. No alarm email notification is configured. |
| ECR | ARM64 Linux images. Secrets and local data are excluded from the build. |

Source checkouts are temporary and removed after scanning. Knowledge indexes use OpenAI `text-embedding-3-small` (512 dimensions) when the server has an OpenAI key. Without that key, the UI explicitly identifies keyword/hash retrieval. Source excerpts and queries are sent to OpenAI for embeddings; credentials stay in Secrets Manager. The same durable index powers source search and grounded Q&A. Old/model-incompatible indexes rebuild lazily; unchanged indexes are reused. Indexes are bounded to 400 excerpt chunks, stored as JSON in S3 and ranked by exact cosine search. There is no separate vector database. Graphs are JSON loaded through NetworkX, not Neo4j.

Secrets Manager can also configure `XRAY_EMBEDDING_PROVIDER`, `XRAY_EMBEDDING_MODEL`, `XRAY_EMBEDDING_DIMENSIONS`, `XRAY_RETRIEVAL_STRATEGY` and `XRAY_RETRIEVAL_MIN_SCORE`. Defaults are `auto`, `text-embedding-3-small`, `512`, `semantic` for trained vectors (otherwise `lexical`), and a similarity threshold of `0.25` for trained vectors (`0.08` for hash). Redeploy after changing startup configuration. A configured embedding failure is reported; it does not silently downgrade to hash retrieval.

History is grouped by workspace and repository across scans. The newest 30 activity events and 20 repository test runs are shown. Saved-analysis listings, analysis/graph/knowledge reads, source queries, questions, test results, generated-suite downloads and cancellation are all workspace-scoped. IDs alone do not authorise access, and a token from another workspace receives no data for a known object ID.

S3 artifacts use `workspaces/{workspace_id}/...`; DynamoDB partitions use `WS#{workspace_id}#...`. Private test inputs use `test-inputs/{workspace_id}/...` so the existing one-day expiry still applies. Both SQS job types carry a workspace ID and trusted workers bind the store to it. The untrusted Fargate execution task still has no task IAM role or model credentials; it receives only run-scoped signed capabilities.

The server registry has token hashes and installation IDs; it has no plaintext workspace tokens. Demo rate limits are 20 registrations/minute/IP, 200 registrations/day globally, and 30 scan attempts, 300 model/search attempts and 10 test-start attempts/workspace/day. DynamoDB counters are atomic and expire through TTL. These limits do not replace production abuse review or a full load test. The global single-test slot is unchanged.

To preserve existing shared records, an authorised administrator can run `infra/migrate_workspace.py --apply` for the original desktop profile. It copies analyses, reports and activity into that owner's workspace without deleting originals, and writes a private one-time import for the desktop to encrypt and consume. It refuses to replace an already established workspace. After successful handoff, remove the administrator checkpoint. New installations never inherit shared legacy records automatically.

## First deployment

Requires AWS CLI v2 login, Docker Desktop, and Python with cloud dependencies. AWS browser-login credentials also require `botocore[crt]` in the deployment environment.

```bash
aws login --profile default
.venv/bin/python -m pip install -r requirements-cloud.txt 'botocore[crt]'
```

Create the foundation stack using two public subnets in your VPC. Substitute your IDs; the VPC must have an internet gateway and those subnets must route to it.

```bash
aws cloudformation create-stack \
  --region ap-south-1 --stack-name codebase-xray-cloud \
  --template-body file://infra/cloudformation.json \
  --capabilities CAPABILITY_IAM \
  --parameters ParameterKey=VpcId,ParameterValue=YOUR_VPC_ID \
    'ParameterKey=SubnetIds,ParameterValue="YOUR_SUBNET_A,YOUR_SUBNET_B"'

docker build --platform linux/arm64 -t xray-cloud:staging .
.venv/bin/python infra/deploy.py --load-local-model-keys --import-local
```

The script creates/updates the managed ECS Express HTTPS API and independent Fargate scan worker. `--load-local-model-keys` copies only allowlisted, nonempty model/GitHub settings from `.env` and then the Mac app's `backend.env` into Secrets Manager, preserving other existing secret fields. `--import-local` stages saved analyses in legacy administrative storage without deleting originals; use the explicit owner migration to make them available in a private workspace. `--reuse-image` skips the Docker push and uses the current stack image.

Details are saved in ignored `infra/.deployment.json`. The installer contains no account credentials or team key.

## Source updates without Docker Desktop

For HTML/CSS/JavaScript changes, the helper below appends frontend assets to the currently deployed image in ECR. It verifies the base config digest and retains the runtime, backend, entrypoint and dependencies. Optional `--include-backend` also overlays Python/CJS backend source after checking that both requirements files match the base image. It does not execute repository code or embed local credentials. Runtime, dependency, resource or file-deletion changes require the normal full Docker build.

```bash
.venv/bin/python infra/build_ui_image.py --output /private/tmp/xray-ui-image.json
# For compatible backend source changes, add --include-backend.
# Use the image URI recorded in that non-secret JSON:
.venv/bin/python infra/deploy.py --image IMAGE_URI --skip-endpoint-check
```

## Verify and connect this Mac

```bash
.venv/bin/python infra/verify.py
.venv/bin/python infra/configure_desktop.py
```

Verification registers two independent anonymous workspaces, scans a public repository, checks graph/semantic Q&A/history, and verifies that another token cannot access its data. Run `infra/verify_workspaces.py --run-tests --public-dns` to additionally generate/execute one real bounded test job and check report/download/cancellation isolation. Results go to ignored `infra/.workspace-verification.json`; no tokens are printed or saved in that report. The old `infra/verify.py` entry point forwards to this verifier. `infra/verify_tests.py` remains a privileged low-level worker diagnostic using AWS IAM.

On a network with stale DNS, deployment can use `--skip-endpoint-check` to wait for AWS's deployment completion, followed by the explicit public-DNS verification above. The desktop uses secure DNS for generated ECS addresses as documented in its README.

Install desktop 0.9.0 or later. It uses the public backend origin and sets up its own workspace automatically. Advanced **Backend Settings** can change the origin or select built-in mode on macOS; there is no key field. An origin change provisions separate credentials and does not transfer history. Do not share credential files between users.

## Monitoring and costs

Open CloudWatch dashboard `codebase-xray-cloud-monitoring`, the stack's log group, or the ECS cluster in the selected region. Investigate errors using the scan job ID. A queue-age alarm indicates scans waiting over five minutes. API CPU scaling allows one to two tasks; the scan worker stays at one task and must be scaled separately.

This is an always-running paid setup: Fargate tasks, the load balancer, public IPv4 addresses, Secrets Manager, logs and data services can incur charges when the app is closed. Model calls are billed by the provider; the models themselves are not hosted on AWS. Set an AWS Budget. The scripts never automatically delete resources. Deleting only the foundation stack does not remove the separately managed Express API; S3, DynamoDB and Secrets Manager are deliberately retained to protect saved data.

## Isolated cloud tests

The separate test queue/coordinator launches a private Fargate task for each Python test run. The task has no application data/model IAM role, no general internet route, a read-only filesystem, and an unprivileged pytest subprocess. Reports and run history are stored on AWS. The legacy combined PR-check endpoint remains disabled; use **Feature discovery and restricted tests**. See [deployment, limits and validation](TEST_EXECUTION.md).

Before a public release, add authenticated per-user ownership, abuse/rate limits, storage quotas/retention, stronger failure/retry semantics, scan concurrency/load testing and reproducible dependency locks. This is a working team preview, not a completed production service.
