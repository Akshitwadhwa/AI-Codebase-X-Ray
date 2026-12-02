# AWS analysis deployment

The Mac app is a client. In hosted mode, repository cloning, Tree-sitter analysis, graph creation, knowledge indexing, retrieval and model requests run on AWS. There is no user registration or login. A shared team access key protects the public API; the desktop app attaches it only to the configured backend origin. It is separate from the server's GPT key.

```mermaid
flowchart LR
    Mac[Mac app] -->|HTTPS and team key| API[FastAPI on ECS Fargate]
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
| Secrets Manager | Model API keys, optional GitHub token, and team access key. The API fetches keys at startup; redeploy after rotating them. |
| CloudWatch | Request IDs, paths, status and duration; worker errors; 14-day diagnostic logs, Container Insights, dashboard and queue-age alarm. No alarm email notification is configured. |
| ECR | ARM64 Linux images. Secrets and local data are excluded from the build. |

Source checkouts are temporary and removed after scanning. Knowledge indexes use OpenAI `text-embedding-3-small` (512 dimensions) when the server has an OpenAI key. Without that key, the UI explicitly identifies keyword/hash retrieval. Source excerpts and queries are sent to OpenAI for embeddings; credentials stay in Secrets Manager. The same durable index powers source search and grounded Q&A. Old/model-incompatible indexes rebuild lazily; unchanged indexes are reused. Indexes are bounded to 400 excerpt chunks, stored as JSON in S3 and ranked by exact cosine search. There is no separate vector database. Graphs are JSON loaded through NetworkX, not Neo4j.

Secrets Manager can also configure `XRAY_EMBEDDING_PROVIDER`, `XRAY_EMBEDDING_MODEL`, `XRAY_EMBEDDING_DIMENSIONS`, `XRAY_RETRIEVAL_STRATEGY` and `XRAY_RETRIEVAL_MIN_SCORE`. Defaults are `auto`, `text-embedding-3-small`, `512`, `semantic` for trained vectors (otherwise `lexical`), and a similarity threshold of `0.25` for trained vectors (`0.08` for hash). Redeploy after changing startup configuration. A configured embedding failure is reported; it does not silently downgrade to hash retrieval.

History is grouped by repository name and a stable device pseudonym across scans. The latest 30 events are shown. S3/DynamoDB preserve it across container replacements. Device IDs are not authenticated identities: this is a shared-team preview with a shared analysis listing. A copied/changed ID is not an account security boundary. Old scans can be imported; questions asked before activity recording existed cannot be reconstructed.

Hosted test history is shared by repository across scans, with the newest 20 runs shown. DynamoDB `REPO_TESTS#owner/repo` entries point to the original per-scan run metadata; S3 reports and generated suites stay in place. Batched reads use that original metadata so updates from an older test coordinator remain visible. Each UI entry identifies its scan and commit, and reports from another scan are explicitly labelled. This retains the existing shared-team access model; test history is not isolated by authenticated account.

For an existing deployment, backfill repository pointers once (safe to repeat):

```bash
.venv/bin/python infra/migrate_test_history.py
.venv/bin/python infra/migrate_test_history.py --apply
```

The first command counts existing runs without writes; `--apply` adds pointers only. It paginates saved analyses and per-scan metadata without running tests, rewriting reports or altering results.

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

The script creates/updates the managed ECS Express HTTPS API and independent Fargate scan worker. `--load-local-model-keys` copies only allowlisted, nonempty model/GitHub settings from `.env` and then the Mac app's `backend.env` into Secrets Manager, preserving the generated team key. `--import-local` copies saved analyses from both locations without deleting originals. `--reuse-image` skips the Docker push and uses the current stack image.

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

Verification scans `psf/requests`, loads its graph, asks offline and (when configured) GPT questions, checks access control and device-scoped history, and records cloud testing availability. Results are saved to ignored `infra/.verification.json`. Test execution has separate checks in `infra/verify_tests.py` and `infra/verify_tests_api.py`. If a local DNS resolver cached the endpoint before AWS created it, `infra/verify.py --public-dns` can diagnose connectivity using public DNS for that endpoint only; HTTPS certificate verification stays enabled. This does not change macOS DNS or repair a router's stale cache.

On a network with stale DNS, deployment can use `--skip-endpoint-check` to wait for AWS's deployment completion, followed by the explicit public-DNS verification above. The desktop uses secure DNS for generated ECS addresses as documented in its README.

Install desktop 0.8.0 or later and reopen it. Alternatively, use **App → Backend Settings → Hosted backend (AWS)** and enter the HTTPS origin and team access key privately. On another Mac, supply the shared key separately; never distribute model API keys. The key is stored in private local configuration, not embedded in the DMG. Use **Built-in backend** to return to local mode.

## Monitoring and costs

Open CloudWatch dashboard `codebase-xray-cloud-monitoring`, the stack's log group, or the ECS cluster in the selected region. Investigate errors using the scan job ID. A queue-age alarm indicates scans waiting over five minutes. API CPU scaling allows one to two tasks; the scan worker stays at one task and must be scaled separately.

This is an always-running paid setup: Fargate tasks, the load balancer, public IPv4 addresses, Secrets Manager, logs and data services can incur charges when the app is closed. Model calls are billed by the provider; the models themselves are not hosted on AWS. Set an AWS Budget. The scripts never automatically delete resources. Deleting only the foundation stack does not remove the separately managed Express API; S3, DynamoDB and Secrets Manager are deliberately retained to protect saved data.

## Isolated cloud tests

The separate test queue/coordinator launches a private Fargate task for each Python test run. The task has no application data/model IAM role, no general internet route, a read-only filesystem, and an unprivileged pytest subprocess. Reports and run history are stored on AWS. The legacy combined PR-check endpoint remains disabled; use **Feature discovery and restricted tests**. See [deployment, limits and validation](TEST_EXECUTION.md).

Before a public release, add authenticated per-user ownership, abuse/rate limits, storage quotas/retention, stronger failure/retry semantics, scan concurrency/load testing and reproducible dependency locks. This is a working team preview, not a completed production service.
