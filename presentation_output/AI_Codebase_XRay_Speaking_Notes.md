# AI-Codebase X-Ray: speaking notes and viva guide

BML Munjal University, Department of Computer Science and Engineering

Repository baseline: `b44ec87a25bbf5e9df15ac362ed7d5f5409722ab` on 2 December 2026.

Evidence categories: source-inspected implementation, repository-recorded deployment/benchmark evidence, and explicitly proposed integration/future work. No paid model calls or deployments were made for this presentation.

## Slide 1: AI-Codebase X-Ray

Introduce the project as a repository intelligence application for developers. The presentation connects the problem, relevant research, implementation and an industry integration proposal.

**Technical concepts:** Repository intelligence combines structural evidence from code with retrieval and AI assistance. It does not imply complete semantic understanding of every repository.

**Actual implementation:** The inspected main branch is b44ec87a25bbf5e9df15ac362ed7d5f5409722ab. The application includes an Electron client, FastAPI services, static analysis, retrieval and restricted test workflows.

**Limitations:** Replace the team-member and faculty-mentor placeholders. This session inspects implementation and recorded evidence without making paid model calls or deploying cloud resources.

### Viva questions

1. **What is the main purpose?** Help developers explore unfamiliar repositories and review relevant source evidence before changing code.

2. **What is your contribution?** Engineering an integrated developer application rather than claiming a new retrieval algorithm.

### Sources

- README.md:1-101
- backend/gateway.py:61-367
- package.json:1-78

## Slide 2: Introduction and problem statement

Code is spread across files, and developers must connect definitions, callers, dependencies and tests. A single-file view or a keyword match often leaves important context out.

**Technical concepts:** Cross-file context means evidence from several files. Impact analysis asks what other code may be affected by a change.

**Actual implementation:** The workspace combines graph exploration, source retrieval, Q&A and test reports so the developer can move between these forms of evidence.

**Limitations:** The project does not prove productivity gains or fully resolve dynamic behavior. The current graph and retrieval coverage are bounded.

### Viva questions

1. **Why is keyword search insufficient?** A question can use different words from the code and can require evidence from more than one file.

2. **Why not send the whole repository to a chatbot?** Repository size, relevance, cost and source traceability require selecting useful context.

### Sources

- backend/services/retrieval.py:21-75
- backend/graph.py:382-515
- backend/services/knowledge.py:11-14,70-95

## Slide 3: Literature review and research gap

RepoCoder studies iterative retrieval and generation for repository-level completion. RepoBench evaluates retrieval, completion and their combined pipeline. SWE-QA studies repository-level questions and cross-file reasoning.

**Technical concepts:** These works motivate repository context and evaluation. Their research tasks differ from this project's combined user workflow.

**Actual implementation:** Our application integrates static analysis, graph exploration, retrieval, AI assistance, restricted testing and cloud access. It does not implement these papers as a reproduced experimental baseline.

**Limitations:** SWE-QA here refers specifically to Peng et al., Findings of ACL 2026. A separate LREC 2026 paper uses the same short name. No algorithmic novelty or superiority over these studies is claimed.

### Viva questions

1. **What does RepoCoder contribute?** An iterative retrieval-generation approach to repository-level code completion.

2. **How does our project differ?** It focuses on an integrated developer application and several workflows, rather than a new completion method or benchmark.

3. **Why include benchmarks?** They show why retrieval and cross-file reasoning need explicit evaluation.

### Sources

- Zhang et al. (2023), RepoCoder, EMNLP, https://aclanthology.org/2023.emnlp-main.151.pdf
- Liu, Xu and McAuley (2024), RepoBench, ICLR, https://proceedings.iclr.cc/paper_files/paper/2024/file/d191ba4c8923ed8fd8935b7c98658b5f-Paper-Conference.pdf
- Peng et al. (2026), SWE-QA: Can Language Models Answer Repository-level Code Questions?, Findings of ACL, https://aclanthology.org/2026.findings-acl.402/

## Slide 4: Proposed solution and objectives

A developer submits a GitHub repository. The backend converts supported source files into structured evidence, then exposes several repository intelligence features through one workspace.

**Technical concepts:** The input-processing-output diagram describes a product workflow. The graph, retrieval and test execution are separate services with different evidence and execution boundaries.

**Actual implementation:** Implemented outputs include source structure, graph views, source search, Q&A, impact review and supported test workflows. The word proposed describes the overall project objective, not an assertion that every feature is future work.

**Limitations:** Python, JavaScript and TypeScript analysis is partial. Test execution and generation support fewer runtimes than static analysis.

### Viva questions

1. **What does the repository produce?** Saved analysis, graph and knowledge artifacts plus user-facing exploration and testing features.

2. **Does the tool modify GitHub?** The current analysis and generated-test workflows use temporary checkouts and do not push generated files to GitHub.

### Sources

- backend/gateway.py:226-253,266-345
- backend/analyzer.py:269-330
- backend/cloud_test_worker.py:79-123

## Slide 5: Technology stack

Explain each technology by its responsibility. Electron provides the desktop shell, FastAPI serves endpoints, Tree-sitter extracts syntax, and NetworkX supports graph operations.

**Technical concepts:** Pydantic validates API data. Uvicorn hosts FastAPI. React Flow renders the graph inside an otherwise HTML/CSS/JavaScript frontend.

**Actual implementation:** The graph module dynamically imports React and React Flow. OpenAI embeddings and chat calls use server-side HTTP requests. Cloud code uses boto3 for AWS services.

**Limitations:** Technology presence in source does not mean all workflows were executed in this session. No dedicated vector database or broad React application architecture is implied.

### Viva questions

1. **Why Tree-sitter?** It provides language-specific syntax trees from source without running the repository.

2. **Why NetworkX?** It supports directed graph construction and traversal in Python.

3. **Is the whole frontend React?** No. The main interface uses browser JavaScript, while the graph module uses React Flow.

### Sources

- requirements.txt:1-12
- requirements-cloud.txt:1-2
- frontend/graph.js:109-111,152-190
- desktop/main.cjs:1-29
- backend/cloud.py:34-44

## Slide 6: Overall system architecture

Read the architecture from the developer and desktop client to the API, then into processing modules. GitHub and model providers are external services. AWS compute, queues and storage support hosted operation.

**Technical concepts:** The API coordinates trusted processing. Repository tests execute in a separate restricted worker, not inside the API process. General Q&A retrieval and graph impact analysis remain separate paths.

**Actual implementation:** Hosted scans use SQS and a scan worker. The test coordinator selects or generates checks, stages snapshots and starts a private Fargate task. The local mode uses JSON storage and a Docker test worker.

**Limitations:** The diagram consolidates implemented modules and configured infrastructure. It is not a live deployment inventory. Shared team authentication is not individual ownership or tenant isolation.

### Viva questions

1. **Why separate test execution?** Repository and generated code are untrusted and need a restricted execution boundary.

2. **Where does graph data enter general Q&A?** It currently does not expand general retrieval. Graph-backed symbol explanations use a separate workflow.

3. **What runs on the desktop in hosted mode?** The Electron interface sends HTTPS requests while the hosted backend handles repository and test work.

### Sources

- backend/gateway.py:150-152,171-191
- backend/cloud_worker.py:17-42
- backend/cloud_test_worker.py:61-147
- backend/services/fargate.py:58-102
- backend/services/orchestrator.py:24-33

## Slide 7: End-to-end system workflow

Hosted requests queue a scan. The worker acquires source, parses files, extracts symbols and edges, saves an analysis, builds and saves a graph, creates or loads the knowledge index and completes the job.

**Technical concepts:** Asynchronous processing lets the client poll a job instead of waiting on a single long request. Persistence happens at several points, not only at the end.

**Actual implementation:** Cloud worker order is save_analysis, build_graph, save_graph, knowledge indexing, activity recording and job completion. Local analysis is synchronous. Query-time indexing checks the cache and can rebuild an incompatible or missing index.

**Limitations:** Lazy indexing is a recovery/reuse path, not incremental indexing. The current implementation rebuilds the selected whole index when its content fingerprint changes.

### Viva questions

1. **When is an analysis saved?** Before graph construction and knowledge indexing in the cloud worker.

2. **Does every query regenerate embeddings?** A compatible persisted index is reused, while the question still needs a query embedding.

3. **Is indexing incremental?** No. Whole-index reuse and invalidation exist, but per-chunk incremental indexing is future work.

### Sources

- backend/cloud_worker.py:24-38
- backend/gateway.py:226-253
- backend/services/knowledge.py:114-127,158-187

## Slide 8: Static code analysis and knowledge graph

Tree-sitter turns supported files into syntax trees. The analyzer extracts functions, classes, methods, imports, calls and inheritance references. The graph then organizes repository, file and symbol nodes.

**Technical concepts:** CONTAINS describes ownership, IMPORTS describes file dependencies, CALLS connects resolved invocations, and INHERITS links classes. Impact traversal can include direct callers and callers of callers.

**Actual implementation:** Current language families are Python, JavaScript and TypeScript. The illustrative graph on the slide explains the model and is not an application screenshot or a measured repository graph.

**Limitations:** Import and qualified-call resolution remain heuristic. Dynamic dispatch, aliases and some package imports can be unresolved or inaccurate. Static test associations are not measured line coverage.

### Viva questions

1. **What is an AST?** A tree representation of syntactic structure such as declarations and calls.

2. **Why is a call graph incomplete?** Runtime dispatch and incomplete name or import resolution can prevent reliable linking.

3. **How many hops are supported in impact review?** The current workflow bounds traversal to direct relationships and a second caller level.

### Sources

- backend/analyzer.py:18,35-43,80-189,254-265
- backend/graph.py:200-326,382-408

## Slide 9: Semantic search and RAG architecture

The indexing pipeline creates vectors for bounded evidence chunks and persists them. The query pipeline embeds a question, ranks evidence and supplies source context to a chat model or evidence-excerpt formatter.

**Technical concepts:** Cosine similarity compares vector directions. Hybrid mode fuses dense ranks and token-overlap ranks using reciprocal-rank fusion. RAG supplies retrieved evidence to generation.

**Actual implementation:** The trained default is text-embedding-3-small with 512 dimensions. The local baseline is local-hash-v1 with 256 dimensions. Hybrid fusion uses 1/(60+rank) for dense results and 0.6/(60+rank) for lexical results. Semantic-only is the trained default.

**Limitations:** The selected index caps at 400 chunks. Vectors remain in local/S3 JSON and use exact scanning. General retrieval has no GraphRAG expansion or dedicated vector database. Model-generated citations still need stronger validation.

### Viva questions

1. **Are hash vectors semantic embeddings?** No. They are deterministic token-based vectors and remain an offline baseline.

2. **What is RRF?** A method that combines ranked result lists without requiring their raw scores to share a scale.

3. **Does RAG guarantee correct answers?** No. Retrieval may omit evidence, and the model can still make unsupported claims.

### Sources

- backend/services/embedding.py:14-17,49-63
- backend/services/knowledge.py:11-14,70-127
- backend/services/retrieval.py:36-75
- backend/services/orchestrator.py:28-33
- backend/providers.py:155-179

## Slide 10: AI-powered automated testing

The coordinator detects supported suites. It reuses existing tests or selects source units for model-generated checks when a runtime lacks a recognized suite. Validation precedes restricted execution and report persistence.

**Technical concepts:** Generated assertions infer expected behavior from code. A failed generated check needs human review and is not automatically a confirmed product defect.

**Actual implementation:** Cloud testing supports Python/pytest and JavaScript/node:test for .js, .mjs and .cjs. Local Docker testing supports Python. Hosted history lists the latest 20 runs across scans of the same repository and retains tested commit provenance.

**Limitations:** Generation uses a runtime-wide trigger, not a complete per-function coverage analysis. TypeScript/JSX execution, arbitrary frameworks and automatic dependency installation are not supported. No complete line or branch coverage claim is made.

### Viva questions

1. **When are tests generated?** For supported source runtimes without recognized executable suites.

2. **What does review_required mean?** AI-inferred checks failed and their assumptions and failures remain available for review.

3. **Does passing mean complete coverage?** No. Selected units, mocks and static test associations leave substantial behavior unmeasured.

### Sources

- backend/cloud_test_worker.py:33-58,91-136
- backend/services/test_generation.py:77-114,158-234
- backend/services/sandbox.py:115-125
- backend/cloud_tests.py:53-86
- infra/TEST_EXECUTION.md:1-46

## Slide 11: AWS deployment and database architecture

The desktop client connects to hosted FastAPI over HTTPS using a shared team key. ECS/Fargate hosts application and worker workloads. SQS carries jobs, DynamoDB indexes metadata, and S3 preserves payloads.

**Technical concepts:** DynamoDB is the structured metadata store. S3 is object storage for analysis, graph, knowledge, activity and test artifacts. CloudWatch provides operational visibility. Secrets Manager supplies server-side credentials.

**Actual implementation:** The repository contains CloudFormation/deployment code and records past live checks in PROJECT_STATUS.md. Hosted clients do not require local Python or Docker. Private test tasks have no IAM task role and exchange run-scoped S3 capabilities.

**Limitations:** This session did not contact the deployment or independently verify its current health. Shared-key access and device pseudonyms do not provide individual user ownership or multi-tenant isolation. No sensitive resource identifiers appear in the diagram.

### Viva questions

1. **Why both DynamoDB and S3?** Metadata queries and large JSON/report payloads have different storage needs.

2. **Does the desktop need Docker in hosted mode?** No. Cloud workers perform execution, while the desktop sends API requests.

3. **Is the cloud multi-tenant?** Not securely by individual identity. Per-user ownership and tenant isolation remain future work.

### Sources

- infra/cloudformation.json:16-78
- infra/test_stack.py:23-85
- backend/cloud.py:34-138
- backend/main.py:20-41
- backend/services/fargate.py:58-102
- PROJECT_STATUS.md:3-17,64-68
- AWS icon source: https://github.com/awslabs/aws-icons-for-plantuml

## Slide 12: Desktop application and experimental results

The benchmark compares file retrieval on ten synthetic Python modules using paraphrased questions. The chart shows Hit@1 and Hit@3. MRR@5 captures the reciprocal rank of the labelled file within the first five distinct retrieved files.

**Technical concepts:** Hit@k asks whether the relevant file appears within the first k positions. MRR averages 1/rank, with zero when the relevant file is absent in the measured range.

**Actual implementation:** Committed results are hash 10%/20%/0.13, semantic 80%/90%/0.85 and hybrid 70%/90%/0.80. Semantic and hybrid reuse the same trained code vectors. No chat model generates the answers or scores for this retrieval experiment.

**Limitations:** These are recorded experiment results, not a new paid rerun or overall answer accuracy. The dataset is small and synthetic. No genuine application screenshots were present in this checkout, so four visible placeholders remain.

### Viva questions

1. **Why can hybrid score below semantic?** Keyword fusion can change the ordering. Its benefit depends on the query mix and requires broader evaluation.

2. **What does 80% mean?** The expected file ranked first for eight of ten fixture questions.

3. **Is this chatbot accuracy?** No. It measures source-file retrieval, not the truth or completeness of generated answers.

### Sources

- eval/semantic_search_results.md:3-17
- eval/run_retrieval_eval.py:17-45
- eval/semantic_search_cases.json:1-12
- Screenshot inventory: no application image assets found in the current checkout

## Slide 13: Industry opportunity: CodeScene

CodeScene is a specialist software intelligence platform. Its official materials describe Code Health, hotspots, change coupling, pull-request reviews, CodeHealth MCP, REST integrations and ACE refactoring.

**Technical concepts:** A complementary integration should build on an existing workflow and test whether it adds useful evidence. It should not assume that another product lacks AI or dependency analysis.

**Actual implementation:** The table proposes a focused experiment that connects a selected risk component with our static source exploration, contextual explanations and supported test candidates.

**Limitations:** No CodeScene partnership, implemented connector or measured commercial benefit exists in this project. Feature overlap and customer demand require validation. The logo comes from CodeScene's official navigation SVG.

### Viva questions

1. **Why choose CodeScene?** Its code-health and hotspot workflow provides a concrete place to test a source-understanding and test-evidence handoff.

2. **Does CodeScene already use AI?** Yes. Official sources describe CodeHealth MCP and ACE, so we position our idea as a complementary pilot.

3. **How would you evaluate value?** Measure reviewer effort, evidence quality and the usefulness of proposed tests on agreed repositories.

### Sources

- https://codescene.com/product/code-health
- https://codescene.com/product/integrations
- https://helpcenter.codescene.com/articles/1844075-how-to-assess-coupling-health-in-codescene
- https://helpcenter.codescene.com/help/articles/6364020-frequently-asked-questions
- https://codescene.com/contact-us-about-codescene-ace
- Logo: https://codescene.com/ (inline nav-logo SVG)

## Slide 14: From Code Risk to Actionable Understanding

The proposed handoff begins when CodeScene selects a high-risk component. A future adapter sends authorized repository and source context to X-Ray, then returns dependency evidence, explanations and reviewable test results.

**Technical concepts:** The payment example is illustrative: inspect process_payment, follow validation and ledger dependencies, then consider duplicate-payment and rounding checks when the selected functions support them.

**Actual implementation:** The repository already exposes analysis, impact, Q&A and test-job endpoints. The CodeScene adapter, common identity, version handshake and result contract would need new engineering.

**Limitations:** Every integration step is proposed. No existing partnership or measured time saving is claimed. The current Python/JavaScript testing scope and mocked dependencies constrain the pilot.

### Viva questions

1. **What must the adapter send?** An authorized repository reference, pinned revision and selected source component under an agreed API contract.

2. **What benefits would you test?** Understanding before refactoring, onboarding effort and manual test-preparation effort.

3. **What business models are possible?** A proof-of-concept partnership, API licensing or a licensed analysis module, subject to validation.

### Sources

- Proposed integration design for this presentation; no implemented CodeScene connector
- backend/gateway.py:74-116,226-345
- backend/cloud_test_worker.py:85-112
- https://codescene.com/product/integrations

## Slide 15: Conclusion and future scope

The project demonstrates an integrated application for structural repository analysis, graph exploration, retrieval-assisted answers and supported restricted testing. The next phase should improve trust and evaluation before expanding commercial claims.

**Technical concepts:** Implementation evidence, recorded deployment checks and future proposals are different evidence categories. Preserve that distinction during the demonstration and viva.

**Actual implementation:** The repository contains desktop and cloud paths, persistent analysis/knowledge artifacts and test history. The slides describe implemented code rather than treating missing local dependencies as missing features.

**Limitations:** Future work includes more languages, graph-assisted general retrieval, individual authentication, larger real-world evaluation and industry integration. Team details and application screenshots still require replacement before the final university submission.

### Viva questions

1. **What is the most important next step?** Improve evidence validation and ownership controls, then evaluate the system on realistic repositories.

2. **What remains future work?** Additional languages, graph-assisted retrieval, individual authentication and the CodeScene integration.

3. **What should faculty judge as the contribution?** The implemented integration and its evidence, without assuming algorithmic novelty or production readiness.

### Sources

- backend/services/orchestrator.py:24-33
- backend/cloud.py:34-138
- backend/cloud_tests.py:53-86
- https://aclanthology.org/2023.emnlp-main.151/
- https://proceedings.iclr.cc/paper_files/paper/2024/file/d191ba4c8923ed8fd8935b7c98658b5f-Paper-Conference.pdf
- https://aclanthology.org/2026.findings-acl.402/
- https://codescene.com/product/integrations

## Remaining placeholders and verification limits

- Slide 1: team members and faculty mentor.
- Slide 12: four genuine-application screenshot placeholders.
- Slide 11: cloud architecture verified in source; past deployment checks are repository records, not independently reverified current deployment health.
- Slides 13-14: industry fit, adapter, partnership and commercial benefits are proposed.
- Benchmark values are committed retrieval results on ten synthetic cases, not chatbot accuracy or a fresh paid rerun.
- PowerPoint desktop execution was not tested. Rendering and structural checks do not certify cloud or model behavior.
