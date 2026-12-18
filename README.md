# DevBrain

[![CI](https://github.com/sb-8152/DevBrain/actions/workflows/ci.yml/badge.svg)](https://github.com/sb-8152/DevBrain/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

DevBrain is an open-source agent-native R&D OS demo. It orchestrates requirement description → requirement extraction → solution design → code development → code review → test plan → deployment verification. Product-tree context, dual spaces, human approvals, switchable runtimes/models, per-project branch push, and prompt/token/time tracing.

> A clean-room demo: all repositories, requirements, hospitals, application names, and business rules are synthetic. No internal systems, customer data, or proprietary source code are used. The demo UI is in Chinese; API field names and this README are in English.

Current release: **v1.1.0** · [Release roadmap](docs/ROADMAP.md)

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
- **Branch and test automation.** Code development creates one branch per affected project using `<project>_feature<id>`, runs tests, commits, and pushes to a local bare remote.
- **Rerun with clean context.** Rerunning a stage starts a new independent conversation. Code, branches, history, and existing artifacts are retained; downstream runs that depended on the old result are marked `STALE`.
- **Parallel review subgraph.** Stage 5 delegates review to a LangGraph fan-out/fan-in subgraph: **Reviewer（逻辑）**, **Security（安全）**, and **Style（规范）** run in parallel, then **Supervisor** merges, deduplicates, and arbitrates their findings. The Stage Engine still owns the seven-stage lifecycle and human approval; deterministic R1–R6 remain hard gates.
- **Transparent execution.** Every stage conversation exposes prompts, reasoning (when supplied), tool calls, token usage, elapsed time, and who ran it. The parallel review retains per-agent prompts, traces, findings, and token/time usage. Delivery sees redacted traces for its stages (artifact and confirmation events only).
- **Switchable runtimes and models.** Choose the global default, an instance default, or a per-run override: offline stub, built-in native agent with DeepSeek or other model providers, or external CLI adapters.
- **Knowledge reuse.** Requirement features, business docs, code, and confirmed stage artifacts are indexed for similar-requirement lookup.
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
| 4 | Code Development (代码研发) | R&D | Branch, file edits, tests, commit and automatic push for each affected project |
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

The external runtime adapters are included as integration scaffolding and are not exercised by the automated tests. Tested provider path: DeepSeek via the native runtime. Real model output can still fail tests or review; that is expected, and every result remains behind human approval.

## Permissions and visibility

| Capability | Delivery | R&D |
| --- | --- | --- |
| Create requirement features | Yes | No |
| Create a Brain instance from a feature | No | Yes |
| View stages 1–2 and their artifacts | Yes | Yes |
| Run / confirm stages 1–2 | Yes | No |
| View / run / confirm stages 3–7 | No | Yes |
| Product tree, knowledge search, runtime settings | No | Yes |
| Requirement Hub writeback | Yes | Yes |
| Full stage trace | Redacted for stages 1–2 | Yes |

The permission boundary is enforced by the API, not just by hidden menu items. The UI switcher changes the demo identity; a production deployment should replace it with real authentication and authorization.

## How it is built

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite, Pydantic.
- **Frontend:** React 18, Vite, TypeScript, Ant Design 5, TanStack Query, React Router, Markdown rendering with sanitization.
- **Agent engine:** a custom stage state machine for the seven-stage lifecycle and human approval. Stage 5 runs an internal LangGraph fan-out/fan-in review subgraph (Reviewer, Security, Style → Supervisor). Runs move through `RUNNING → AWAITING_CONFIRMATION → CONFIRMED / REJECTED / FAILED / STALE`. Model output is validated against a Pydantic schema; invalid JSON triggers retries. Tokens and duration are recorded per run and aggregated per instance and visible stage set.
- **Model gateway and runtimes:** `backend/app/llm.py` holds provider and model profiles; `backend/app/runtimes.py` resolves the stage runtime/model and runs external CLI adapters. DeepSeek's JSON mode is used when available.
- **Local Git:** `backend/app/gitops.py` initializes repositories from `demo/sample_repos`, creates per-project branches, applies atomic file edits, runs tests before commit, commits, pushes to bare remotes under `data/remotes`, and returns diffs and change lists.
- **Knowledge:** `backend/app/knowledge.py` builds a lexical retrieval index (ASCII words plus Chinese character bigrams) for similar-requirement lookup and activity search. This is intentionally a deterministic local index, not an embedding model.
- **Review:** `backend/app/review.py` implements deterministic R1–R6 checks; `backend/app/review_graph.py` orchestrates the LangGraph parallel review graph and its Supervisor join. Model review findings are advisory.
- **Seeding and fixtures:** `backend/app/seed.py` seeds one region, synthetic applications and projects, demo users, historical requirements, and the bundled `RH-1001` scenario.
- **API documentation:** start the backend and open `/docs`.

The main source directories:

```text
backend/app/     API, stage engine, LangGraph review subgraph, model gateway, Git, knowledge, review, writeback, seed
backend/tests/   stub workflow, permissions, review rules
frontend/src/    console shell, Hub, Brain workspace, trace drawer, settings
demo/            synthetic sample repositories, fixtures, and business docs
scripts/         real-provider smoke script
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

The backend suite covers authentication, runtime profiles, dual-space permissions, every stage end-to-end with approvals, rejection and feedback carry-over, branch creation and push, stale propagation, Hub writeback, review rules, and the parallel review graph (including concurrent lane execution, failure isolation, invalid JSON retries, and token aggregation). The frontend tests cover formatting, stage selection, runtime/model validity, and review agent labels.

Browser smoke tests use Playwright, the built console, and a fresh offline-stub backend with a fresh data directory:

```bash
cd frontend
pnpm build
pnpm exec playwright install chromium
pnpm e2e
```

The E2E run starts its own backend on port 8011 and does not use your local demo database. It covers R&D/delivery visibility, the reasoning/tool trace drawer, the parallel review cards and per-agent traces, delivery trace redaction, requirement creation, Brain creation, and the stage-1 run and approval dialogs. CI runs the backend tests, frontend checks, and browser smoke tests on pushes and pull requests.

A real-provider smoke test is available (it consumes real API tokens and writes to an isolated `data/smoke-*` directory):

```bash
.venv/bin/python scripts/real_smoke.py
```

On Windows the executable is `.venv\Scripts\python.exe`.

## Scope and limitations

This is a **local-first demo**, not a production control plane. Intentionally simulated or simplified:

- The requirement platform is a local mock; integrations with a real requirement system, Git host, and deployment platform are out of scope for V1.
- Deployment verification uses a simulated environment and URLs. Tests are real; environment state is not.
- Git repositories and "remote" pushes are local. No external repository is modified.
- Authentication is the demo identity switch. SSO, RBAC, audit retention, and compliance controls are not implemented.
- The offline stub supports only the bundled `RH-1001` scenario.
- External runtime adapters are integration scaffolding and are not part of the tested V1 path.
- The failure-diagnosis workflow and a separate SQL platform workflow are out of scope for V1.
- SQLite is used for persistence. Model runs are synchronous from the browser's perspective; a production system would use a job queue and streaming updates.

All data, names, repositories, and rules are synthetic and belong to no real hospital, customer, or company.

## License

MIT. See [LICENSE](LICENSE).
