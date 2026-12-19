# DevBrain

[![CI](https://github.com/sb-8152/DevBrain/actions/workflows/ci.yml/badge.svg)](https://github.com/sb-8152/DevBrain/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

DevBrain is an open-source agent-native R&D OS demo. It orchestrates requirement description → requirement extraction → solution design → code development → code review → test plan → deployment verification. Product-tree context, dual spaces, human approvals, switchable runtimes/models, per-project branch push, AST/hybrid code intelligence, Docker sandboxing with bounded auto-fix, structured product references, live similar-requirement suggestions, a BDP relationship view, and maintenance UI for product-tree and knowledge assets.

> A clean-room demo: all repositories, requirements, hospitals, application names, and business rules are synthetic. No internal systems, customer data, or proprietary source code are used. The demo UI is in Chinese; API field names and this README are in English.

Current release: **v1.3.0** · [Release roadmap](docs/ROADMAP.md)

| Dashboard | Brain workspace |
| --- | --- |
| ![DevBrain dashboard](docs/screenshots/dashboard.png) | ![Brain workspace](docs/screenshots/workspace.png) |

| Conversation trace | Delivery-space view |
| --- | --- |
| ![Conversation trace](docs/screenshots/trace.png) | ![Delivery workspace](docs/screenshots/delivery.png) |

## What it demonstrates

- **One requirement feature, one Brain instance.** A requirement created in the local Requirement Hub creates exactly one Brain instance. Delivery and R&D share the instance.
- **Seven stages, every stage human-approved.** A run must be confirmed or rejected before the next stage can proceed. Rejection requires a reason; that reason becomes feedback for the next run.
- **Dual-space permissions.** Delivery owns stages 1–2 and sees only those two stages. R&D sees all seven. R&D can view delivery's stages but cannot run or confirm them. After handoff, Delivery sees a neutral "in progress" instance status rather than R&D's internal confirmation state.
- **BDP-style product tree (platform/business separation).** The tree is **Region → Application (`PLATFORM` / `BUSINESS` / `CUSTOM`) → Project**. Platform capabilities, business applications, and hospital-specific custom logic are kept separate through dependencies and extension points. The system can read all sample code, but design and coding target projects from the current region's product tree.
- **Requirement Hub writeback.** Process, code changes, elapsed time, tokens, and required delivery configuration are written back to the feature's Hub record.
- **Structured product references while authoring.** Requirement create/edit dialogs can attach applications, projects, and extension points from a names-only catalog. References are stored relationally and injected as an explicit context section into extraction and design prompts. Delivery can use this minimal catalog without gaining access to the full product tree.
- **Live similar requirements.** A debounced, region-scoped suggestion endpoint searches historical features while the user types in the create/edit dialog, excludes the current feature, and returns feature IDs alongside similarity and snippet details.
- **BDP relationship view and maintenance.** The R&D product-tree page switches between card and dependency-graph views grouped by `PLATFORM` / `BUSINESS` / `CUSTOM`. R&D can maintain applications, projects (with a generated starter repository), extension points, and dependencies, and can create/edit/delete business-document and manual knowledge assets. Deletion is guarded against dependent rows, R&D branches, deployments, and requirement references.
- **Branch and test automation.** Code development creates one branch per affected project using `<project>_feature<id>`, runs build/tests (in a Docker sandbox when available, otherwise with an explicit local fallback), commits, and pushes to a local bare remote.
- **AST code index.** Tree-sitter parses Python, JavaScript, and TypeScript into function/class chunks, stores symbols and call relationships, and updates incrementally by file content hash. The index is scoped to the R&D space and exposed through read/rebuild APIs.
- **Hybrid retrieval.** The original BM25 service remains the default fallback. A hybrid path adds pluggable embedding recall, RRF fusion, optional reranking, vector caching, and Recall@K/MRR/nDCG evaluation. Without an embedding provider the result explicitly reports BM25 mode and degraded vector recall.
- **Docker sandbox and bounded auto-fix.** Code development can run build/tests in an isolated container, classify failures, and invoke the model for up to three repair attempts. Every attempt records tokens, duration, edits, and the resulting test status. Without Docker (or under the offline stub) the existing local tests are preserved and auto-fix is skipped with an explicit reason.
- **Rerun with clean context.** Rerunning a stage starts a new independent conversation. Code, branches, history, and existing artifacts are retained; downstream runs that depended on the old result are marked `STALE`.
- **Parallel review subgraph.** Stage 5 delegates review to a LangGraph fan-out/fan-in subgraph: **Reviewer（逻辑）**, **Security（安全）**, and **Style（规范）** run in parallel, then **Supervisor** merges, deduplicates, and arbitrates their findings. The Stage Engine still owns the seven-stage lifecycle and human approval; deterministic R1–R6 remain hard gates.
- **Transparent execution.** Every stage conversation exposes prompts, reasoning (when supplied), tool calls, token usage, elapsed time, and who ran it. The parallel review retains per-agent prompts, traces, findings, and token/time usage, and code-development artifacts record sandbox mode, fallback reasons, and auto-fix attempt details. Delivery sees redacted traces for its stages (artifact and confirmation events only).
- **Switchable runtimes and models.** Choose the global default, an instance default, or a per-run override: offline stub, built-in native agent with DeepSeek or other model providers, or external CLI adapters.
- **Knowledge reuse.** Requirement features, business docs, code, and confirmed stage artifacts are indexed. Code symbols and knowledge entries can be searched through BM25, hybrid vector retrieval, or a reranked hybrid path.
- **Deterministic review rules.** Rules cover scope, expected files, platform/business separation, custom logic, tests, and secrets. Model findings are advisory and never replace the deterministic checks.

```mermaid
flowchart LR
    H["Requirement Hub<br/>feature"] -->|"create Brain"| B["Brain instance"]
    B --> P["7-stage engine<br/>human approval at every step"]
    P --> D["Delivery<br/>stages 1-2"]
    P --> R["R&D<br/>stages 3-7"]
    P --> T["Trace<br/>prompts, reasoning, tools<br/>tokens, duration"]
    P --> G["Per-project branches<br/>tests, commit, push"]
    P -->|"process, changes, time,<br/>tokens, required config"| H
```

## Product flow

| # | Stage | Owner | Main output |
| --- | --- | --- | --- |
| 1 | Requirement Description (需求描述) | Delivery | Editable requirement text; locked once confirmed |
| 2 | Requirement Extraction (需求提取) | Delivery | Affected projects, interfaces, business knowledge, similar requirements, risks |
| 3 | Solution Design (方案设计) | R&D | 2–4 options with a recommendation, common and per-project design, required configuration |
| 4 | Code Development (代码研发) | R&D | Branch, file edits, Docker/local build and tests, optional auto-fix (max 3), commit and automatic push for each affected project |
| 5 | Code Review (代码审查) | R&D | LangGraph parallel Reviewer / Security / Style → Supervisor; deterministic R1–R6 hard checks plus advisory findings |
| 6 | Test Plan (测试方案) | R&D | Structured test plan |
| 7 | Deployment Verification (部署验证) | R&D | Real test execution in a simulated deployment environment |

Selecting a non-recommended design option on confirmation triggers a fresh design conversation with that option as the new recommendation. The original run becomes `CONFIRMED`; the new run waits for review.

## Parallel code review

`CODE_REVIEW` stays inside the Stage Engine's seven-stage lifecycle and human approval. The review work itself is a LangGraph subgraph with a fan-out/fan-in topology:

- **Reviewer（逻辑）** checks logic, requirement/design/code consistency, boundaries, and business rules.
- **Security（安全）** checks secrets, authentication/authorization, over-privilege, injection, sensitive data, and dangerous defaults.
- **Style（规范）** checks naming, structure, consistency, tests, and documentation quality.
- **Supervisor** merges, deduplicates, ranks, and arbitrates the three agents' findings.

The deterministic R1–R6 checks still run first and remain the blocking rules. Model findings are advisory. Each lane's summary, findings, token usage, and duration are stored on the review artifact and shown in the console; each agent's prompts, reasoning, retries, and token usage appear in the conversation trace.

![Parallel code review](docs/screenshots/review.png)

## Code intelligence and sandbox

V1.2 adds three code-aware capabilities without changing the seven-stage lifecycle, human approval, permissions, Hub writeback, trace event types, or offline stub fixtures:

- **AST code index.** `backend/app/code_index.py` uses Tree-sitter for Python, JavaScript, TypeScript, and TSX. It stores function/class chunks, qualified names, content hashes, call sites, and resolved symbol links. Files are reparsed only when their hash changes; removed files are pruned. The index is exposed via `/api/code-index/status`, `/api/code-index/symbols`, `/api/code-index/call-graph`, and `/api/code-index/rebuild`.
- **Hybrid retrieval.** `backend/app/retrieval.py` searches knowledge entries and AST code symbols with BM25, optional embedding recall, RRF fusion, and an optional reranker. Embedding providers are pluggable (`none`, `hash`, OpenAI-compatible, Ollama, or a registered provider). No embedding provider means BM25 with an explicit `embedding.used: false` status. Evaluation uses `Recall@K`, `MRR`, and `nDCG@K` over [the demo golden set](demo/retrieval_eval.json).
- **Docker sandbox and auto-fix.** `backend/app/sandbox.py` runs build/tests in an isolated Docker container when available; `backend/app/autofix.py` classifies failures and runs at most three repair attempts. Each attempt records tokens, duration, edits, and test status. Docker, `--network none`, resource limits, and the bundled images keep the test container isolated. Build the images with:

```bash
docker build -f docker/sandbox-python.Dockerfile -t devbrain-sandbox-python:3.12 .
docker build -f docker/sandbox-node.Dockerfile -t devbrain-sandbox-node:22 .
```

Auto-fix is enabled by default but only runs when Docker is available, the runtime is not the offline stub, and the failure class is repairable. With no Docker, the stage uses the original local test runner and records the fallback; with the offline stub, no auto-fix model calls are made. Builds and tests use the same commit/push flow as before, and the stage still waits for human confirmation.

Start evaluation with:

```bash
python scripts/eval_retrieval.py --provider none --k 3    # BM25 reference
python scripts/eval_retrieval.py --provider hash --k 3    # offline deterministic vectors
python scripts/eval_retrieval.py --provider config --k 3  # configured real provider
```

See [docs/CODE_INTELLIGENCE.md](docs/CODE_INTELLIGENCE.md) for configuration, providers, APIs, failure classes, degradation rules, and the offline evaluation results.

## Product context UX (V1.3)

V1.3 turns the product tree from read-only context into an authoring and maintenance surface:

| Structured requirement context | BDP relationship view |
| --- | --- |
| ![Structured requirement context](docs/screenshots/product-context.png) | ![BDP relationship view](docs/screenshots/bdp-relationships.png) |


- **Structured references.** `POST/PATCH /api/requirement-hub/features` accepts `product_refs` as `{ref_type, ref_id}` pairs (`APPLICATION`, `PROJECT`, `EXTENSION_POINT`). The server validates IDs against the current region, stores a snapshot label/parent label in `feature_product_references` (an additive table), returns them in feature list/detail payloads, and feeds them into extraction/design prompts. Renaming an application or extension point updates stored reference labels.
- **Minimal Delivery catalog.** `GET /api/requirement-hub/product-ref-options` is available to authenticated demo identities and returns only names, IDs, and types. The full tree with dependencies, BDP view, and maintenance remains R&D-only. Existing permission checks on `/api/regions/{id}/product-tree` and `/api/knowledge/search` are unchanged.
- **Live suggestions.** `GET /api/requirement-hub/similar-suggestions` is region-scoped, excludes the current feature code, enforces a minimum query length, and returns `feature_id` plus status. The authoring dialogs debounce input by 350 ms and show results inline.
- **BDP relationship view.** The product-tree page renders an SVG dependency graph with columns for platform, business, and custom applications, plus lists of application dependencies and extension points.
- **Product-tree maintenance.** R&D can add/edit/delete applications, projects, extension points, and dependencies from a maintenance drawer. Creating a project initializes a minimal Git starter repository (Python or JavaScript), registers its test command and default branch, and updates the code index. Deletion refuses to orphan projects, branches, deployments, or requirement references.
- **Knowledge maintenance.** R&D can create and manage `BUSINESS_DOC` and `MANUAL` knowledge assets, edit their content, and delete them. Generated requirement, code, and stage-artifact entries are read-only through the maintenance API.

The new backend modules are `backend/app/product_context.py` and `backend/app/catalog.py`; the new frontend components are `RequirementContext.tsx`, `BdpRelationshipView.tsx`, and `ProductTreeAdmin.tsx`. The feature is covered by backend tests for reference validation, region scoping, prompt context, CRUD, deletion guards, and knowledge maintenance, plus browser E2E coverage for references, suggestions, BDP view, maintenance, and knowledge CRUD.

## Quick start

Requirements: **Python 3.12+**, **Node.js 20+**, **pnpm 11+** (the committed `frontend/pnpm-workspace.yaml` uses pnpm 11's `allowBuilds` setting). The stack has been exercised on Windows with Python 3.12, Node.js 24, and pnpm 11.

```bash
git clone https://github.com/sb-8152/DevBrain.git
cd DevBrain

python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell:
# .venv\Scripts\Activate.ps1

pip install -r backend/requirements.txt
cp .env.example .env        # optional; with no provider keys the app uses the offline stub
```

Build the web console and start the API:

```bash
cd frontend
pnpm install
pnpm build

cd ../backend
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. The database and sample Git repositories are created under `data/` on first start (git-ignored). Delete `data/` to reset the demo.

For frontend hot reload, keep the backend on port 8000 and run the Vite dev server in a second terminal:

```bash
cd frontend
pnpm dev
```

Open <http://127.0.0.1:5173>; Vite proxies `/api` to `127.0.0.1:8000`.

### Container alternative

With Docker Engine/Compose available, the same app can be run as one container:

```bash
docker compose up --build
# open http://localhost:8000
```

The image builds the console, installs Python and Node runtime dependencies, and persists SQLite plus local Git repositories under `/app/data`. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for image publishing and public-hosting guidance, including the explicit demo-authentication and stub-mode cautions.

### Demo identities

The UI has a top-right identity switcher. It is backed by a demo `X-User` header; there is no real login.

- **Delivery** (`delivery`): create requirement features; run and confirm stages 1–2.
- **R&D** (`dev`): create a Brain from a feature; run and confirm stages 3–7; access the product tree, knowledge base, and runtime settings.

### Demo walkthrough

1. Start as the R&D identity. In **Requirement Hub**, find the seeded feature `RH-1001` and create its Brain instance.
2. Switch to the Delivery identity. Open the instance, run and confirm **Requirement Description**, then run and confirm **Requirement Extraction**. The instance is handed over to R&D.
3. Switch back to R&D. All seven stages are now visible. Run **Solution Design**, choose an option, and confirm it. Try selecting the non-recommended option to see the new-design-conversation flow.
4. Run **Code Development**. Three sample projects receive a branch, tests run, and each branch is pushed to a local bare remote. Continue through review, test plan, and deployment verification.
5. Open **Conversation trace** on any run to inspect prompts, reasoning, tool calls, token usage, and timing. Use the numbered conversation-history chips to switch between runs of the same stage.
6. Rerun an earlier stage. Downstream runs become `STALE` until they are rerun.
7. Switch to Delivery again. Only stages 1–2 remain visible, the trace is redacted, and the instance shows a neutral in-progress status after handoff. The Requirement Hub writeback is still available to both spaces.

The offline **stub** provides a complete deterministic seven-stage flow for the bundled `RH-1001` only. It deliberately fails for other requirements rather than inventing a result. Use a real provider for new requirements, or start from `RH-1001` for an offline demo.

## Runtimes and models

| Runtime | What it is | When available |
| --- | --- | --- |
| `stub` | Deterministic offline runtime with fixtures for the bundled demo scenario | Always |
| `native` | DevBrain's own staged agent loop using the model gateway | At least one provider key is configured and `DEVBRAIN_FORCE_STUB` is not set |
| `deepseek-harness` | External command adapter that receives the prompt on stdin and prints JSON | `DSH_RUNTIME_COMMAND` is configured |
| `claude-agent` | Claude Code or custom command adapter using the same stdin/stdout JSON contract | Claude CLI is found or `CLAUDE_AGENT_COMMAND` is configured |

Selection precedence is per-run override → instance default → global default. Unavailable runtimes and models are disabled in the UI with the reason. A native Code Review run makes four model calls (the three parallel lanes plus Supervisor); all four are included in the stage run's token and duration totals.

The model gateway supports DeepSeek, Anthropic Claude, and any OpenAI-compatible endpoint; profiles and model IDs come from `.env`. With no provider key the seed picks `stub`; with a valid provider it prefers `native` and the configured default model. The stub emits token estimates, not real API usage. It also emits a clearly labelled synthetic reasoning event so the offline demo can show the reasoning panel; real model reasoning is shown when a provider returns it.

The external runtime adapters are covered by deterministic contract tests that exercise stdin prompt delivery, environment model hints, stdout JSON envelope normalization, and the availability matrix. Tested provider wire contracts cover DeepSeek/OpenAI-compatible and Anthropic request/usage parsing without making network calls. Live DeepSeek Harness/Claude runs still require a configured command or CLI and real credentials; real model output can still fail tests or review, and every result remains behind human approval.

Embedding and rerank providers (`DEVBRAIN_EMBEDDING_*`, `DEVBRAIN_RERANK_*`) are independent from chat runtime/model selection. With no embedding provider, retrieval stays on BM25 and reports `embedding.used: false`. Docker sandbox selection (`DEVBRAIN_SANDBOX_MODE`) is independent as well; without Docker, code development uses the existing local test runner and records the fallback. Auto-fix only runs with a non-degraded Docker sandbox and a non-stub runtime.

## Permissions and visibility

| Capability | Delivery | R&D |
| --- | --- | --- |
| Create requirement features | Yes | No |
| Create a Brain instance from a feature | No | Yes |
| View stages 1–2 and their artifacts | Yes | Yes |
| Run / confirm stages 1–2 | Yes | No |
| View / run / confirm stages 3–7 | No | Yes |
| Product tree, BDP view, maintenance, knowledge search/CRUD, runtime settings | No | Yes |
| Product-reference catalog & live similar suggestions while authoring | Yes | Yes |
| Requirement Hub writeback | Yes | Yes |
| Full stage trace | Redacted for stages 1–2 | Yes |

The permission boundary is enforced by the API, not just by hidden menu items. Delivery's access to the names-only product-reference catalog and region-scoped similar-suggestion endpoint does not open the full product tree or knowledge base. The UI switcher changes the demo identity; a production deployment should replace it with real authentication and authorization.

## How it is built

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite, Pydantic, LangGraph, Tree-sitter.
- **Frontend:** React 18, Vite, TypeScript, Ant Design 5, TanStack Query, React Router, Markdown rendering with sanitization.
- **Agent engine:** a custom stage state machine for the seven-stage lifecycle and human approval. Stage 5 runs an internal LangGraph fan-out/fan-in review subgraph (Reviewer, Security, Style → Supervisor). Runs move through `RUNNING → AWAITING_CONFIRMATION → CONFIRMED / REJECTED / FAILED / STALE`. Model output is validated against a Pydantic schema; invalid JSON triggers retries. Tokens and duration are recorded per run and aggregated per instance and visible stage set.
- **Model gateway and runtimes:** `backend/app/llm.py` holds provider and model profiles; `backend/app/runtimes.py` resolves the stage runtime/model and runs external CLI adapters. DeepSeek's JSON mode is used when available.
- **Product context and maintenance:** `backend/app/product_context.py` validates, stores, serializes, and prompts with structured product references; `backend/app/catalog.py` implements guarded maintenance for applications, projects, extension points, and dependencies, including starter-repository creation. `backend/app/knowledge.py` adds manual knowledge-asset create/update/delete.
- **Local Git:** `backend/app/gitops.py` initializes repositories from `demo/sample_repos`, creates per-project branches, applies atomic/overlay file edits, commits, pushes to bare remotes under `data/remotes`, and returns diffs and change lists. Code-development build/tests and auto-fix use the sandbox abstraction.
- **Knowledge and code intelligence:** `backend/app/knowledge.py` keeps the original deterministic lexical retrieval (ASCII words plus Chinese character bigrams) as the fallback. `backend/app/code_index.py` extracts symbols and call edges with Tree-sitter; `backend/app/retrieval.py` and `backend/app/embeddings.py` add hybrid BM25 + vector retrieval, vector caching, RRF, optional reranking, and evaluation. The offline stub stays on the lexical path.
- **Sandbox and repair:** `backend/app/sandbox.py` runs build/tests in Docker when available or falls back to the existing local test runner. `backend/app/autofix.py` classifies failures and runs up to three repair attempts. The bundled sandbox images and offline evaluation harness live under `docker/` and `scripts/`.
- **Review:** `backend/app/review.py` implements deterministic R1–R6 checks; `backend/app/review_graph.py` orchestrates the LangGraph parallel review graph and its Supervisor join. Model review findings are advisory.
- **Seeding and fixtures:** `backend/app/seed.py` seeds one region, synthetic applications and projects, demo users, historical requirements, and the bundled `RH-1001` scenario, then builds the initial AST code index.
- **API documentation:** start the backend and open `/docs`.

The main source directories:

```text
backend/app/     API, stage engine, LangGraph review, AST code index, hybrid retrieval,
                 sandbox/auto-fix, model gateway, Git, knowledge, product context,
                 product-tree maintenance, review, writeback, seed
backend/tests/   workflow, permissions, review, code index, retrieval, sandbox, auto-fix,
                 product context, maintenance and runtime contracts
frontend/src/    console shell, Hub, Brain workspace, trace drawer, BDP/admin components, settings
docker/          sandbox Dockerfiles
demo/            synthetic sample repositories, fixtures, business docs, retrieval eval set
scripts/         real-provider smoke and offline retrieval evaluation
docs/            deployment, roadmap, code-intelligence notes, screenshots
```

## Tests

The backend tests run in an isolated temporary data directory, force the offline stub, and clear provider keys:

```bash
cd backend
pytest -q
```

The frontend checks are:

```bash
cd frontend
pnpm typecheck
pnpm test
pnpm build
```

The backend suite covers authentication, runtime profiles, dual-space permissions, every stage end-to-end with approvals, rejection and feedback carry-over, branch creation and push, stale propagation, Hub writeback, review rules, and the parallel review graph (including concurrent lane execution, failure isolation, invalid JSON retries, and token aggregation). It also covers AST symbol/call extraction and incremental updates, BM25/vector/RRF/rerank retrieval, provider degradation, evaluation metrics, Docker command construction, no-Docker fallback, failure classification, the three-attempt auto-fix cap, and per-attempt token/time recording. V1.3 coverage adds structured product-reference validation and prompt context, region-scoped live suggestions, product-tree CRUD and deletion guards, starter-repository creation, label maintenance, and knowledge-asset CRUD/read-only rules. Provider/model wire contracts and the external runtime adapter contract are tested with deterministic fakes. The frontend tests cover formatting, stage selection, runtime/model validity, knowledge/kind labels, product-reference labels, and review agent labels.

Browser smoke tests use Playwright, the built console, and a fresh offline-stub backend with a fresh data directory:

```bash
cd frontend
pnpm build
pnpm exec playwright install chromium
pnpm e2e
```

The E2E run starts its own backend on port 8011 and does not use your local demo database. It covers R&D/delivery visibility, the reasoning/tool trace drawer, the parallel review cards and per-agent traces, delivery trace redaction, requirement creation, live similar suggestions, structured product-reference selection, Brain creation, and the stage-1 run and approval dialogs. The V1.3 suite also covers the BDP relationship view, product-tree maintenance (application and starter-project creation), and knowledge-asset create/edit/delete. CI runs the backend tests, frontend checks, browser smoke tests, and a container build/runtime health smoke on pushes and pull requests.

A real-provider smoke test is available (it consumes real API tokens and writes to an isolated `data/smoke-*` directory):

```bash
.venv/bin/python scripts/real_smoke.py
.venv/bin/python scripts/real_smoke.py --runtime deepseek-harness
.venv/bin/python scripts/real_smoke.py --runtime claude-agent
```

The external-runtime variants require the selected command/CLI and its provider configuration; the script writes to a fresh `data/smoke-*` directory and never uses the local demo database. On Windows the executable is `.venv\Scripts\python.exe`.

The offline retrieval evaluation runs without an embedding key:

```bash
.venv/bin/python scripts/eval_retrieval.py --provider none --k 3
.venv/bin/python scripts/eval_retrieval.py --provider hash --k 3
```

The `hash` provider is deterministic and intended for evaluation plumbing, not semantic quality. Use `--provider config` with a configured embedding provider for a real comparison. Unit tests and the local E2E suite run without Docker and without external provider keys; the Docker runner path and fallback are exercised with fake runners in unit tests.

## Integration hardening and deployment (V1.4 code-level)

The V1.4 integration-hardening work that does not require external infrastructure is included:

- **Provider/model registry regression.** Tests cover DeepSeek, Anthropic, and OpenAI-compatible profile availability, default-model preference, and the runtime availability matrix. Deterministic wire-contract tests verify OpenAI-compatible chat payloads (including JSON mode) and Anthropic Messages payloads and usage parsing.
- **External adapter contracts.** Deterministic subprocess tests verify that the `deepseek-harness` and `claude-agent` adapters deliver the prompt on stdin, pass the model hint and runtime name in the child environment, normalize Claude-style and generic JSON envelopes, and report availability based on configured commands.
- **Container packaging.** The root `Dockerfile` builds the React console and serves it from the FastAPI process. The final image includes Git and Node so the offline demo's Git and JavaScript sample-test paths work. `docker-compose.yml` provides a persistent `/app/data` volume and defaults to stub mode. CI adds a container build plus `/api/health` runtime smoke.
- **Public-deployment guidance.** [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers self-hosting, image publishing, Render/Railway/Fly/VPS options, persistence, demo-mode cautions, and the boundary between tested code and live deployment checks.

**Not performed in this repository environment:** live DeepSeek Harness/Claude CLI runs, full live provider stage runs, a live Docker sandbox run, and an actual public demo URL. These require installed CLIs/provider configuration, a Docker daemon, and hosting credentials respectively. A minimal native DeepSeek connectivity check was also run during release preparation and returned API usage, but that is not a substitute for the full live checks. The code paths are covered by deterministic tests and packaged for those environments; their results must not be reported as live-verified until they are run there.

## Scope and limitations

This is a **local-first demo**, not a production control plane. Intentionally simulated or simplified:

- The requirement platform is a local mock; integrations with a real requirement system, Git host, and deployment platform are out of scope for V1.
- Deployment verification uses a simulated environment and URLs. Tests are real; environment state is not.
- Git repositories and "remote" pushes are local. No external repository is modified.
- Authentication is the demo identity switch. SSO, RBAC, audit retention, and compliance controls are not implemented.
- The offline stub supports only the bundled `RH-1001` scenario. It keeps the original local test path and gives retrieval the original lexical path; it does not call embedding, rerank, or auto-fix providers.
- External runtime adapters have deterministic stdin/stdout contract coverage, but live DSH/Claude CLI runs are not part of the local CI path and require configured commands plus real credentials.
- The container recipe and public-deployment instructions are included, but no public demo URL is managed by this repository and no live public deployment is asserted by CI.
- Docker execution requires Docker Desktop/daemon and prebuilt sandbox images. Tests without a Docker daemon use the explicit local fallback and fake-runner coverage; a live Docker build/test run must be verified on a host that has Docker. The bundled sandbox images have no network; project dependencies must be baked into an image or vendored.
- The AST call graph is static and resolves by name/scope; dynamic dispatch and third-party calls remain unresolved. The hybrid retrieval store uses brute-force cosine similarity over SQLite JSON vectors for the demo, not a production vector database.
- Embedding and rerank providers are optional. Without a configured embedding key, retrieval explicitly falls back to BM25; the deterministic `hash` provider is for offline tests/evaluation, not semantic search quality.
- The failure-diagnosis workflow and a separate SQL platform workflow are out of scope for V1.
- SQLite is used for persistence. Model runs are synchronous from the browser's perspective; a production system would use a job queue and streaming updates.

All data, names, repositories, and rules are synthetic and belong to no real hospital, customer, or company.

## License

MIT. See [LICENSE](LICENSE).
