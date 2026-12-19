"""Runtime configuration for DevBrain.

All values can be overridden with environment variables (or the local .env file).
Nothing in this module is committed as a secret; .env is git-ignored.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return default if value is None else value


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    try:
        return float(raw) if raw not in (None, "") else default
    except ValueError:
        return default


def _path_env(name: str, default: Path) -> Path:
    raw = os.getenv(name)
    path = Path(raw).expanduser() if raw else default
    if not path.is_absolute():
        path = (BASE_DIR / path).resolve()
    return path


DATA_DIR = _path_env("DEVBRAIN_DATA_DIR", BASE_DIR / "data")
REPOS_DIR = DATA_DIR / "repos"
REMOTES_DIR = DATA_DIR / "remotes"
DB_PATH = _path_env("DEVBRAIN_DB_PATH", DATA_DIR / "devbrain.db")
DATABASE_URL = _env("DATABASE_URL", f"sqlite:///{DB_PATH.as_posix()}")

DEMO_DIR = BASE_DIR / "demo"
SAMPLE_REPOS_DIR = DEMO_DIR / "sample_repos"
BUSINESS_DOCS_DIR = DEMO_DIR / "business_docs"
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
DESIGN_DOC = BASE_DIR / "docs" / "design-v0.1.md"

# ---------------------------------------------------------------------------
# Model providers
# ---------------------------------------------------------------------------
DEEPSEEK_API_KEY = _env("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = _env("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_CHAT_MODEL = _env("DEEPSEEK_CHAT_MODEL", "deepseek-chat")
DEEPSEEK_REASONER_MODEL = _env("DEEPSEEK_REASONER_MODEL", "deepseek-reasoner")

ANTHROPIC_API_KEY = _env("ANTHROPIC_API_KEY")
ANTHROPIC_BASE_URL = _env("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
CLAUDE_SONNET_MODEL = _env("CLAUDE_SONNET_MODEL")
CLAUDE_OPUS_MODEL = _env("CLAUDE_OPUS_MODEL")
CLAUDE_HAIKU_MODEL = _env("CLAUDE_HAIKU_MODEL")

OPENAI_API_KEY = _env("OPENAI_API_KEY")
OPENAI_BASE_URL = _env("OPENAI_BASE_URL").rstrip("/")
OPENAI_MODEL = _env("OPENAI_MODEL")

DEFAULT_MODEL_KEY = _env("DEVBRAIN_DEFAULT_MODEL", "deepseek-chat")

# ---------------------------------------------------------------------------
# External agent runtimes (optional)
# ---------------------------------------------------------------------------
DSH_RUNTIME_COMMAND = _env("DSH_RUNTIME_COMMAND")
CLAUDE_AGENT_COMMAND = _env("CLAUDE_AGENT_COMMAND")

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------
LLM_TIMEOUT = _env_float("DEVBRAIN_LLM_TIMEOUT", 180.0)
MAX_OUTPUT_TOKENS = int(_env("DEVBRAIN_MAX_OUTPUT_TOKENS", "16384"))
MAX_CONTEXT_CHARS = int(_env("DEVBRAIN_MAX_CONTEXT_CHARS", "12000"))
FORCE_STUB = _env_bool("DEVBRAIN_FORCE_STUB", False)
AUTO_SEED = _env_bool("DEVBRAIN_AUTO_SEED", True)
NODE_EXECUTABLE = _env("NODE_EXECUTABLE")

# ---------------------------------------------------------------------------
# Code intelligence (Tree-sitter + hybrid retrieval)
# ---------------------------------------------------------------------------
CODE_INDEX_ENABLED = _env_bool("DEVBRAIN_CODE_INDEX_ENABLED", True)

# auto: use hybrid when an embedding provider is configured, otherwise BM25
# lexical: keep the original knowledge-only lexical path
# hybrid: use hybrid retrieval when possible, with clear degradation
RETRIEVAL_MODE = _env("DEVBRAIN_RETRIEVAL_MODE", "auto").strip().lower()
RETRIEVAL_RRF_K = int(_env("DEVBRAIN_RETRIEVAL_RRF_K", "60"))
RETRIEVAL_CANDIDATES = int(_env("DEVBRAIN_RETRIEVAL_CANDIDATES", "30"))
RETRIEVAL_RERANK_CANDIDATES = int(_env("DEVBRAIN_RETRIEVAL_RERANK_CANDIDATES", "20"))

EMBEDDING_PROVIDER = _env("DEVBRAIN_EMBEDDING_PROVIDER", "none").strip().lower()
EMBEDDING_MODEL = _env("DEVBRAIN_EMBEDDING_MODEL", "")
EMBEDDING_BASE_URL = _env("DEVBRAIN_EMBEDDING_BASE_URL", "").rstrip("/")
EMBEDDING_API_KEY = _env("DEVBRAIN_EMBEDDING_API_KEY", "")
EMBEDDING_TIMEOUT = _env_float("DEVBRAIN_EMBEDDING_TIMEOUT", 60.0)
EMBEDDING_BATCH_SIZE = int(_env("DEVBRAIN_EMBEDDING_BATCH_SIZE", "64"))
EMBEDDING_HASH_DIM = int(_env("DEVBRAIN_EMBEDDING_HASH_DIM", "64"))

RERANK_PROVIDER = _env("DEVBRAIN_RERANK_PROVIDER", "none").strip().lower()
RERANK_MODEL = _env("DEVBRAIN_RERANK_MODEL", "")
RERANK_BASE_URL = _env("DEVBRAIN_RERANK_BASE_URL", "").rstrip("/")
RERANK_API_KEY = _env("DEVBRAIN_RERANK_API_KEY", "")
RERANK_TIMEOUT = _env_float("DEVBRAIN_RERANK_TIMEOUT", 60.0)

# ---------------------------------------------------------------------------
# Sandbox + auto-fix
# ---------------------------------------------------------------------------
# auto uses Docker when available and falls back to the local test runner.
SANDBOX_MODE = _env("DEVBRAIN_SANDBOX_MODE", "auto").strip().lower()
SANDBOX_DOCKER_EXECUTABLE = _env("DEVBRAIN_SANDBOX_DOCKER_EXECUTABLE", "docker")
SANDBOX_PYTHON_IMAGE = _env(
    "DEVBRAIN_SANDBOX_PYTHON_IMAGE", "devbrain-sandbox-python:3.12"
)
SANDBOX_NODE_IMAGE = _env("DEVBRAIN_SANDBOX_NODE_IMAGE", "devbrain-sandbox-node:22")
SANDBOX_TIMEOUT = _env_float("DEVBRAIN_SANDBOX_TIMEOUT", 180.0)
SANDBOX_MEMORY = _env("DEVBRAIN_SANDBOX_MEMORY", "512m")
SANDBOX_CPUS = _env("DEVBRAIN_SANDBOX_CPUS", "1")
AUTOFIX_ENABLED = _env_bool("DEVBRAIN_AUTOFIX_ENABLED", True)
AUTOFIX_MAX_ATTEMPTS = max(1, min(3, int(_env("DEVBRAIN_AUTOFIX_MAX_ATTEMPTS", "3"))))

# Make sure the local data directory exists before SQLite opens it.
DATA_DIR.mkdir(parents=True, exist_ok=True)
