"""Pytest configuration: isolated temp data directory and stub runtime."""
from __future__ import annotations

import os
import shutil
import stat
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_ROOT = REPO_ROOT / "data" / f"test-{uuid.uuid4().hex[:8]}"
os.environ["DEVBRAIN_DATA_DIR"] = str(TEST_ROOT)
os.environ["DEVBRAIN_DB_PATH"] = str(TEST_ROOT / "test.db")
os.environ["DEVBRAIN_FORCE_STUB"] = "1"
os.environ["DEVBRAIN_AUTO_SEED"] = "0"
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["DEVBRAIN_EMBEDDING_PROVIDER"] = "none"
os.environ["DEVBRAIN_RERANK_PROVIDER"] = "none"
os.environ["DEVBRAIN_SANDBOX_MODE"] = "auto"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config  # noqa: E402
from app import models  # noqa: E402,F401  (register ORM tables)
from app.db import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_demo  # noqa: E402


def _remove_tree(path: Path) -> None:
    """Remove a tree even when Git object files are read-only on Windows."""

    def onexc(func, target, _exc):  # type: ignore[no-untyped-def]
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onexc=onexc)


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    if config.REPOS_DIR.exists():
        _remove_tree(config.REPOS_DIR)
    if config.REMOTES_DIR.exists():
        _remove_tree(config.REMOTES_DIR)
    init_db()
    with SessionLocal() as db:
        seed_demo(db)
    with TestClient(app) as test_client:
        yield test_client
