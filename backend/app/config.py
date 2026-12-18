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

# Make sure the local data directory exists before SQLite opens it.
DATA_DIR.mkdir(parents=True, exist_ok=True)
