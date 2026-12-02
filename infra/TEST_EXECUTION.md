# AWS automatic test generation and execution

The hosted app's **Generate & run tests** button works without manually adding a test file to GitHub. A trusted coordinator clones the branch afresh, records its exact Git SHA, and discovers supported existing suites. For a runtime without tests, it selects testable modules, asks the configured model for source-grounded unit checks, validates syntax and loader usage, and stages a bounded temporary snapshot. One restricted Fargate task executes Pytest and/or Node's test runner and stops. Generated code, assumptions, cases, logs and feature associations are saved in S3; DynamoDB indexes history and cancellation. Docker Desktop is not needed by app users.

```mermaid
flowchart LR
    App[Mac app] --> API[FastAPI API]
    API --> Q[Test SQS queue]
    Q --> C[Trusted test coordinator]
    C -->|Clone and pin SHA| GH[Public GitHub repository]
    C -->|Only when tests are missing| M[OpenAI test generation]
    C -->|Sanitized snapshot| S3[Private S3]
    C --> ECS[ECS RunTask]
    ECS --> T[One private Fargate test task]
    S3 -->|Run-scoped signed GET| T
    T -->|Run-scoped signed PUT| S3
    S3 --> C
    C --> DB[DynamoDB history]
    API --> DB
    API --> S3
```

## Execution boundary

- A dedicated test VPC has no internet gateway, NAT, peering or default route. Security groups allow HTTPS only to S3 and the private ECR/CloudWatch endpoints. The S3 endpoint policy permits only test input/report prefixes and ECR's regional image-layer bucket. The app's existing VPC and unrelated EC2 instances are unaffected.
- Test tasks have **no IAM task role**, model keys, GitHub token or Docker socket. The execution role is used by Fargate for image pulling/log delivery; its credentials are not exposed inside the container. Only short-lived signed URLs for that run's input and report are given to the trusted bootstrap.
- A trusted root bootstrap prepares the snapshot and uploads the report. Repository code runs in a separate UID/GID 10001 subprocess, with effective capabilities cleared, `no_new_privs`, a small environment and process/file/descriptor limits. It cannot read the root bootstrap's environment or signed URLs. The root filesystem and source snapshot are read-only; only task-local temporary storage is writable.
- Each task is limited to 0.5 vCPU and 1 GiB RAM. The standard test deadline is 120 seconds, with bounded startup/bootstrap deadlines, logs and XML. The coordinator handles cancellation with ECS StopTask. Task storage is discarded on termination. Input snapshots expire through an S3 lifecycle rule; reports persist for saved history.
- One team-wide active run is allowed, enforced by a DynamoDB lease. This bounds concurrency and prevents duplicate clicks from creating a batch of paid tasks. The queue has a dead-letter queue and age alarm.

This is a restricted CI worker with workspace-scoped ownership, not a certification of hostile-code containment or correctness. AWS-provided DNS can still resolve names; this is not an air-gapped machine. Repository tests and model-generated expectations can both be incomplete or misleading. Anonymous workspace tokens and basic demo quotas are implemented. Production public submissions still need broader abuse controls, capacity testing and additional isolation review.

The network design follows [AWS ECR private endpoint requirements](https://docs.aws.amazon.com/AmazonECR/latest/userguide/vpc-endpoints.html), [ECS task network isolation](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/security-network.html), and [Fargate task-local volumes](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/bind-mounts.html).

## What runs

The image includes Python 3.12/Pytest 8.4.2, Node.js 24/node:test, esbuild 0.27.2, React/React DOM 19.2.3, jsdom 26.1.0 and DOM Testing Library 10.4.1. Trusted JavaScript dependencies are pinned in workers/fargate/package-lock.json. Existing executable Python suites and node:test suites are reused. Empty placeholder files do not suppress generation. Existing Jest/Vitest or typed test suites are not executed directly by this runner; isolated source-grounded unit checks can be generated instead. The coordinator never imports repository code, executes model output, installs repository dependencies or executes package build hooks. Existing suites requiring additional packages may fail collection. Tests requiring internet/external services need mocks or a reviewed image.

Generated tests support Python, JavaScript, TypeScript (.ts) and React JSX/TSX components. esbuild transforms actual source; it does not type-check the project. React components render in jsdom with DOM Testing Library queries; clicks and changes are flushed using React act. External APIs, animation/icon libraries and other unavailable dependencies must be mocked. React 19 is the prepared runtime, not an automatic install of the repository's declared version. Browser end-to-end behavior, layout, OAuth, media playback and live services are not validated. Vue/Svelte/Angular/Preact/Solid component runners remain unsupported. Small JS modules run through a source loader with mocked dependencies; Python and large browser modules use actual selected function bodies without executing module startup. Reports identify module/function scope and selected names. This is bounded unit testing, not proof that every feature works. Unselected modules remain explicitly uncovered.

The trusted coordinator alone reads the selected model secret through GenerationSecretArn. Untrusted test tasks receive neither that secret nor its ARN. Generation uses OPENAI_API_KEY and optional OPENAI_TEST_MODEL from Secrets Manager (default gpt-4.1, independent of the Q&A model). Calls are bounded, with at most eight selected modules by default and two concurrent calls. Source snippets are sent to the configured provider; obvious credential literals are redacted, which is not a comprehensive secret scan. Model calls incur provider charges.

The model supplies case bodies; trusted scaffolding registers tests and loads actual source. Invalid output can be retried once before execution. Assertions are never rewritten using execution failures. If generated checks fail, the job is labelled review_required while preserving the nonzero exit code and failing cases. A failed generated assertion is a candidate for human review, not a confirmed defect. Unsupported languages/frameworks finish as unsupported with the detected names and an explicit statement that nothing was submitted or executed. Supported repositories without a selectable behavioral unit finish as no_tests; model generation errors remain generation_failed. None of these results imply a repository defect or a passing feature.

Snapshots are limited to 1 MB/file, 25 MB total and 2,000 files. Generated-only unit snapshots omit datasets/binaries and record that limitation; existing suites retain strict staging checks. Generated files never change GitHub. The UI shows saved code and assumptions and downloads a complete suite ZIP with exact loaders, source-function manifests, prompt hash and pinned commit. Extract it into that commit's checkout to reproduce the unit checks. Earlier no_tests reports remain in history; start a new run to use generation. Hosted responses disable caching.

## Deployment and validation

From the project root, with AWS login and Docker available for building images:

```bash
.venv/bin/python infra/deploy_tests.py --bootstrap-only
docker build --platform linux/arm64 -t xray-fargate-tests:staging workers/fargate
docker build --platform linux/arm64 -t xray-cloud:staging .
.venv/bin/python infra/deploy_tests.py --skip-app
.venv/bin/python infra/verify_tests.py
.venv/bin/python infra/verify_tests_api.py --public-dns
# Validate a new private workspace and cross-workspace denial (inferred checks may require review):
.venv/bin/python infra/verify_workspaces.py --public-dns --run-tests
```

The validation actually runs controlled passing/isolation, failing, timeout and cancellation fixtures in Fargate and checks that their tasks stop. It never runs them on the host. Deployment manifests and validation output are ignored by Git. After validation, deploy the recorded controller image with `infra/deploy.py --image IMAGE_URI --skip-endpoint-check`, or omit `--skip-app` during the normal deployment to update the app automatically.

The separate `codebase-xray-tests` CloudFormation stack owns the private network, endpoints, queue, coordinator and task definition. The existing application stack owns S3/DynamoDB and grants only queue-send access to the API. Test-task images are pinned by digest. Use CloudWatch's test-stack log group for coordinator and execution logs, and ECS Tasks in the existing cluster for the short-lived runs. The app's run evidence includes the task ARN, image digest, commit and isolation details.

The test coordinator and private interface endpoints have ongoing charges; execution tasks incur charges per run. Closing the Mac app does not stop the coordinator or endpoints. The test stack is separate from the analysis stack and must be managed separately.

### Worker builds without local Docker

Run the manual **Build trusted test worker** GitHub Actions workflow on `main`. It tests typed source loading and React interactions, then builds a complete Linux ARM64 OCI image. The build receives no AWS credentials. Download its `trusted-arm64-worker` artifact and publish with the operator AWS profile:

```bash
.venv/bin/python infra/import_worker_image.py /path/to/worker-image.tar --output /tmp/worker-image.json
```

Deploy the matching source and complete worker images with `infra/deploy_tests.py --controller-image APPLICATION_IMAGE --test-image WORKER_REPO@sha256:DIGEST --skip-app`. Run `infra/verify_react_tests.py --output /tmp/typed-worker-verification.json`, then deploy the API. The verifier executes real typed-source, React interaction and Node isolation fixtures in the private task. It also intentionally fails one check with coloured/XML-sensitive diagnostics and requires that exact failure to survive reporting; the verification succeeds only with three passes and that one preserved failure. Runtime dependencies require a full worker build; `build_ui_image.py` only updates application sources and copies dependency manifests for downloaded test-suite reproduction.

For local development checks (trusted fixtures only):

```bash
npm ci --prefix workers/fargate
node --test workers/fargate/tests/*.test.cjs
.venv/bin/python -m pytest -q
npm run desktop:check
```

New hosted test support appears after reloading the AWS-connected desktop app; no native installer update is required. Previous run reports remain unchanged. Start a new run to exercise the new worker.
