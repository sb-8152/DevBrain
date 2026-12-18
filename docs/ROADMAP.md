# DevBrain roadmap

DevBrain follows a five-milestone plan. V0.1–V0.4 were delivered as working increments during the build and were not tagged individually; V1.0.0 is the first tagged public demo release, and V1.1.0 adds the parallel LangGraph code-review subgraph. This page is the retrospective map from that plan to the delivered code.

## Delivered

| Version | Theme | Status | Delivered |
| --- | --- | --- | --- |
| V0.1 | Domain and contracts | Complete | FastAPI foundation, Requirement Hub/Brain/stage/run/approval/artifact models, dual-space permissions, region → application → project product tree, seed data, synthetic sample repositories |
| V0.2 | Stub workflow and local Git | Complete | Seven-stage engine, deterministic RH-1001 fixtures, confirm/reject and feedback, rerun and downstream `STALE`, per-project branches, tests, commits and pushes, R1–R6 review rules, Hub writeback, knowledge index, REST API and flow tests |
| V0.3 | Model gateway and runtimes | Complete | DeepSeek/OpenAI-compatible/Anthropic profiles, native runtime, global/instance/run Runtime and Model selection, prompt/tool/reasoning/token/time traces, JSON validation and retries, external Runtime adapter contracts |
| V0.4 | Web console | Complete | React console with dashboard, Requirement Hub, Brain workspace, stage rail, run/approval dialogs, conversation trace drawer, product tree, knowledge search and runtime settings |
| V1.0 | Public demo release | Released 2026-12-18 | Labelled offline demo reasoning, delivery-safe post-handoff instance status, rejection feedback coverage, browser smoke suite, CI, license, screenshots, roadmap and the `v1.0.0` tag |
| V1.1 | Parallel code review | Released 2026-12-18 | Stage-5 LangGraph fan-out/fan-in: Reviewer（逻辑）, Security（安全）, Style（规范） in parallel → Supervisor merge/arbitration; per-agent traces, token/time accounting, review UI, and deterministic R1–R6 still authoritative |

## After 1.1

| Version | Theme | Planned scope |
| --- | --- | --- |
| V1.2 | Product context UX | Structured product-tree references while creating requirements, live similar-requirement suggestions while authoring, BDP relationship view, and maintenance UI for the product tree and knowledge assets |
| V1.3 | Integration hardening | Live DeepSeek Harness and Claude Agent adapter verification, broader provider/model regression, deeper browser E2E coverage and a public demo deployment |

Not planned for the 1.x demo line: the failure-diagnosis workflow, a separate SQL platform workflow, real customer or enterprise Requirement Hub/Git/deployment integrations, production SSO/RBAC/compliance, and automatic merge requests.

## Versioning notes

- Releases use semantic versioning for the project (`v1.0.0`, then `v1.1.0`, `v1.2.0`, …).
- The V0.1–V0.4 milestones were continuous implementation increments rather than separately published packages; no tags were created for them.
- V1.0.0 and V1.1.0 are clean-room, local-first demo releases. They are not production-readiness claims.
