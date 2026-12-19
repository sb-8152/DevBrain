# Code intelligence, hybrid retrieval, and sandbox

This document describes the V1.2 additions. The seven-stage Stage Engine, human approval, dual-space permissions, trace event types, Hub writeback, and offline stub fixtures remain in place. The new capabilities are additive and degrade explicitly when optional infrastructure is missing.

## 1. Tree-sitter AST code index

### What is indexed

`backend/app/code_index.py` parses Python (`.py`), JavaScript (`.js`, `.jsx`), TypeScript (`.ts`), and TSX (`.tsx`) files with Tree-sitter.

For each supported file it records:

- function, method, and class chunks with qualified names, line ranges, signatures, and content hashes;
- call sites with the enclosing function/method and the raw callee expression;
- file-level hashes used for incremental updates.

The call graph is a static index. Calls to local symbols are resolved by exact qualified name, file proximity, and enclosing scope. Dynamic dispatch, imported third-party functions, and runtime metaprogramming remain unresolved instead of being fabricated.

### Storage

New SQLAlchemy tables:

| Table | Purpose |
|---|---|
| `code_index_files` | One row per indexed file/project, including content hash and language |
| `code_symbols` | Function/class chunks with qualified names and line ranges |
| `code_calls` | Caller/callee references and resolution result |

Indexing runs after demo seed, is repaired on startup for databases that do not have the new tables, is updated after successful code-development commits, and can be forced through the API.

### Updates

- A file is reparsed only when its SHA-256 content hash changes.
- Removed files and their symbols/calls are deleted.
- Calls are re-resolved after project changes because cross-file symbols may have moved.
- Files larger than 500 KB and generated/dependency directories (`.git`, `node_modules`, `.venv`, `dist`, etc.) are skipped.
- Supported extensions are deterministic; unsupported languages are skipped without failing the index.

### API and permissions

All endpoints require R&D knowledge access; Delivery receives HTTP 403.

| Endpoint | Purpose |
|---|---|
| `GET /api/code-index/status` | Availability, counts, language list, incremental flag |
| `GET /api/code-index/symbols?q=...` | Symbol search, optionally filtered by project |
| `GET /api/code-index/call-graph?symbol_id=...` | Outgoing and incoming call edges for a symbol |
| `POST /api/code-index/rebuild` | Force a full rebuild for the caller's region |

Tree-sitter and grammar wheels are pinned in `backend/requirements.txt`. If grammars are unavailable, the status reports `available: false` with a reason and the rest of DevBrain keeps working.

Relevant configuration:

```dotenv
DEVBRAIN_CODE_INDEX_ENABLED=1
```

## 2. Hybrid retrieval

The original lexical service in `backend/app/knowledge.py` is untouched, which keeps the offline stub and existing knowledge endpoints stable. The new service in `backend/app/retrieval.py` searches both:

- `KnowledgeEntry` rows (requirement features, business documents, and legacy code entries);
- `CodeSymbol` chunks from the AST index.

The pipeline is:

```text
query
 ├─ BM25 over the selected corpus
 ├─ dense vector recall (when an embedding provider is available)
 └─ RRF fusion → optional rerank → top results
```

### Embedding providers

`backend/app/embeddings.py` defines the provider protocol and registry.

Built-in providers:

| Provider | Use |
|---|---|
| `none` | Default; BM25 only |
| `hash` | Deterministic offline token-hashing vectors for tests/evaluation; not semantic |
| `openai` / `openai-compatible` | OpenAI-compatible `/embeddings` endpoint, key required |
| `ollama` | Ollama `/api/embed`, model required |

Additional providers can be registered with `embeddings.register_embedding_provider(name, factory)`.

Embedding vectors are cached in `embedding_vectors` by target, provider, model, and content hash. Unchanged documents are not re-embedded.

### Rerank

`backend/app/embeddings.py` also defines a reranker protocol and a configurable OpenAI-compatible `/rerank` adapter. No reranker is enabled by default; RRF remains the baseline. A failed rerank request degrades to RRF and records the reason.

### Explicit degradation

- No embedding provider/key: mode is `bm25`; `embedding.used` is false and `fallback_reason` explains why.
- Provider request failure: falls back to BM25 for that query; the embedding cache is not discarded.
- No reranker/provider: RRF ordering is used.
- Runtime `stub`, `DEVBRAIN_FORCE_STUB=1`, or `DEVBRAIN_RETRIEVAL_MODE=lexical`: the original `knowledge.search_knowledge` path is used by the stage engine, so the offline demo and its fixture outputs remain unchanged.
- A configured hybrid provider is used by the stage engine only for non-stub runtimes.

Relevant configuration:

```dotenv
DEVBRAIN_RETRIEVAL_MODE=auto
DEVBRAIN_RETRIEVAL_RRF_K=60
DEVBRAIN_RETRIEVAL_CANDIDATES=30
DEVBRAIN_RETRIEVAL_RERANK_CANDIDATES=20

DEVBRAIN_EMBEDDING_PROVIDER=none
DEVBRAIN_EMBEDDING_MODEL=
DEVBRAIN_EMBEDDING_BASE_URL=
DEVBRAIN_EMBEDDING_API_KEY=
DEVBRAIN_EMBEDDING_TIMEOUT=60
DEVBRAIN_EMBEDDING_BATCH_SIZE=64
DEVBRAIN_EMBEDDING_HASH_DIM=64

DEVBRAIN_RERANK_PROVIDER=none
DEVBRAIN_RERANK_MODEL=
DEVBRAIN_RERANK_BASE_URL=
DEVBRAIN_RERANK_API_KEY=
DEVBRAIN_RERANK_TIMEOUT=60
```

For an OpenAI-compatible endpoint, `DEVBRAIN_EMBEDDING_BASE_URL` should include the API prefix, for example `https://api.openai.com/v1`.

### API

| Endpoint | Purpose |
|---|---|
| `GET /api/knowledge/hybrid-search?q=...&kind=...&limit=...` | BM25/vector/RRF results with per-mode metadata |
| `GET /api/retrieval/status` | Mode, provider status, RRF settings, code-index counts |

The original `GET /api/knowledge/search` keeps its existing response shape. The new endpoint returns retrieval metadata, scores, snippets, and document identifiers.

### Evaluation

`backend/app/retrieval_eval.py` computes:

- `Recall@K`
- `MRR`
- `nDCG@K`

The demo golden set is `demo/retrieval_eval.json`. Run:

```bash
# BM25-equivalent path through the configured provider
python scripts/eval_retrieval.py --provider none --k 3

# Deterministic offline vector path (not semantic)
python scripts/eval_retrieval.py --provider hash --k 3

# Configured real embedding provider
python scripts/eval_retrieval.py --provider config --k 3
```

A sample run with the deterministic hash provider on the six-query demo set (`k=3`):

| Mode | Recall@3 | MRR | nDCG@3 |
|---|---:|---:|---:|
| BM25 | 0.9444 | 1.0000 | 0.9506 |
| Hybrid (hash) | 0.9444 | 0.9167 | 0.9084 |

The hash provider is a deterministic offline test provider, not a semantic model; the demo corpus is tiny and BM25 is already strong on it. The evaluation harness is intended to compare a real configured embedding provider against the BM25 baseline on a representative labelled set.

### Limitations

- Vectors are stored as JSON and compared by brute-force cosine similarity in Python. This is appropriate for the demo corpus, not large-scale production; a production deployment should use a vector database or SQLite vector extension.
- Hybrid retrieval quality depends on the configured embedding model. Without one, the platform correctly remains on BM25.
- The new retrieval service is additive; existing callers that do not opt in keep their original behavior.

## 3. Docker sandbox and automatic repair

### Where it applies

The sandbox is used by the **Code Development** stage for the initial build/test gate and for automatic repair attempts. Deployment Verification keeps its existing simulated deployment flow, and the review/test-plan stages are unchanged.

### Sandbox abstraction

`backend/app/sandbox.py` exposes:

- `DockerSandboxRunner`: runs build and test in an isolated container.
- `LocalSandboxRunner`: the existing local test runner, used as the explicit fallback.
- `run_project_tests(project, runtime_key)`: chooses Docker when available and otherwise returns a clearly marked local result.

Docker execution uses:

- a temporary copy of the project (not the live worktree);
- `--network none`, resource limits, dropped capabilities, no-new-privileges, and a temporary `/tmp`;
- a non-persistent container (`--rm`);
- the image and commands configured for the project language.

Built-in images can be built from the repository:

```bash
docker build -f docker/sandbox-python.Dockerfile -t devbrain-sandbox-python:3.12 .
docker build -f docker/sandbox-node.Dockerfile -t devbrain-sandbox-node:22 .
```

The Python image includes `pytest`; other project dependencies must be baked into a project-specific image or vendored because the test container has no network access.

Build/test command defaults:

| Language | Build | Test |
|---|---|---|
| Python | `python -m compileall -q .` | project `test_command` (default `pytest -q`) |
| JavaScript/TypeScript | `npm run build --if-present` | project `test_command` (default `node --test`) |

### Auto-fix

`backend/app/autofix.py` classifies failures and runs up to three repair attempts. It records token and duration data per attempt in the Code Development artifact and stage trace.

Auto-fix runs only when all of these are true:

- `DEVBRAIN_AUTOFIX_ENABLED=1` (default);
- the run is not the offline stub;
- the sandbox result came from Docker and is not degraded;
- the initial test command failed;
- the failure class is repairable;
- the previous repair made a change and the sandbox has not switched to local.

Failure classes:

| Class | Repairable |
|---|---|
| `SYNTAX` | Yes |
| `IMPORT` | Yes |
| `TEST_FAILURE` | Yes |
| `BUILD` | Yes |
| `TIMEOUT` | Yes |
| `UNKNOWN` | Yes, bounded by the attempt cap |
| `DEPENDENCY` | No |
| `PERMISSION` | No |
| `SANDBOX` | No |

Each attempt records:

- the failure classification and summary;
- the repair summary and file paths/sizes;
- prompt/completion/reasoning/total tokens (stage run deltas);
- model duration, apply duration, test duration, and total duration;
- the resulting test status and any error.

The repair callback writes full-file edits through a validated overlay helper, keeping the original initial edits in the worktree. Failed writes roll back the overlay. The model may not touch files outside the current project or the `.git` directory.

The repair model uses the same run runtime/model as Code Development. Its calls are part of the same stage run, so existing token/time aggregation and Hub writeback include them automatically. The stage still ends in `AWAITING_CONFIRMATION`; human approval is unchanged. Existing Code Development commit/push behavior runs after the test/auto-fix gate and is not changed.

### Degradation

- No Docker, no daemon, or an unknown image: the test gate falls back to the existing local test runner and records `mode: local`, `degraded: true`, and a reason in the artifact/trace.
- Offline stub: local test path, no auto-fix, no extra model calls.
- Auto-fix is never attempted without a Docker result, because applying model edits to untrusted code without isolation is not safe.
- If Docker disappears during a repair loop, the loop stops and records the mode change.
- `DEVBRAIN_SANDBOX_MODE=local` or `off` forces the fallback; `auto` is the default.

```dotenv
DEVBRAIN_SANDBOX_MODE=auto
DEVBRAIN_SANDBOX_DOCKER_EXECUTABLE=docker
DEVBRAIN_SANDBOX_PYTHON_IMAGE=devbrain-sandbox-python:3.12
DEVBRAIN_SANDBOX_NODE_IMAGE=devbrain-sandbox-node:22
DEVBRAIN_SANDBOX_TIMEOUT=180
DEVBRAIN_SANDBOX_MEMORY=512m
DEVBRAIN_SANDBOX_CPUS=1
DEVBRAIN_AUTOFIX_ENABLED=1
DEVBRAIN_AUTOFIX_MAX_ATTEMPTS=3
```

### Visibility

- `GET /api/sandbox/status` reports Docker availability, images, mode, and auto-fix settings (R&D only).
- Code Development artifacts gain `tests.mode`, `tests.degraded`, `tests.reason`, and each project gains an `autofix` summary with attempt details.
- Existing trace event types are reused: test runs remain `run_tests` tool results; auto-fix model calls use existing `SYSTEM_PROMPT`, `USER_PROMPT`, `REASONING`, `LLM_RESPONSE`, and `ERROR` events with an attempt-labelled stage name. No existing trace or approval contract is replaced.
- The console shows sandbox/fallback tags and auto-fix attempts when present. In the offline stub, those fields are absent from the rendered view, preserving the existing demo presentation.

## Testing

New tests cover:

- Python/JS/TS symbol extraction, call edges, incremental updates, stale-file removal, permissions, and disablement;
- BM25 fallback, vector caching, RRF/rerank ordering, code-symbol recall, provider degradation, runtime gating, metrics, and engine tool integration;
- no-Docker fallback, Docker command construction, image-missing infrastructure errors, sandbox status permissions, overlay writes, failure classification, the three-attempt cap, per-attempt token/time accounting, and engine auto-fix integration.

The full suite is expected to pass without a real Docker daemon or an embedding key:

```bash
cd backend
pytest -q
```

## Current environment note

Docker was not available on the development machine used for this release, and no embedding provider key was configured. Therefore:

- the local fallback and explicitly degraded paths were verified;
- the Docker runner command path and fallback behavior were verified with fake subprocess/runner tests;
- the hybrid pipeline was verified with the deterministic `hash` provider and mocked/fake providers;
- a live Docker build/test run and a real embedding-provider evaluation should be run in an environment that has them.
