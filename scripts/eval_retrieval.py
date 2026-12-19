"""Evaluate BM25 vs hybrid retrieval on the bundled golden set.

Examples:
    python scripts/eval_retrieval.py
    python scripts/eval_retrieval.py --provider hash --k 3
    python scripts/eval_retrieval.py --provider config --reranker config

The script uses the configured DEVBRAIN_DATA_DIR. It seeds an empty database
with the demo fixtures and does not call a chat model.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import code_index, config, embeddings  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Region  # noqa: E402
from app.retrieval_eval import evaluate_cases  # noqa: E402
from app.seed import seed_demo  # noqa: E402


def _provider(name: str):
    if name == "config":
        return embeddings.get_embedding_provider()
    if name == "hash":
        return embeddings.HashingEmbeddingProvider(
            dimension=config.EMBEDDING_HASH_DIM, model=config.EMBEDDING_MODEL
        )
    if name in {"none", "off"}:
        return embeddings.UnavailableEmbeddingProvider(
            "none", "", "embedding provider disabled for evaluation"
        )
    return embeddings.get_embedding_provider(name)


def _reranker(name: str):
    if name == "config":
        return embeddings.get_reranker()
    if name in {"none", "off"}:
        return embeddings.UnavailableReranker(
            "none", "", "reranker disabled for evaluation"
        )
    return embeddings.get_reranker(name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cases",
        default=str(ROOT / "demo" / "retrieval_eval.json"),
        help="JSON list of {id, query, relevant, kinds?}",
    )
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--provider",
        default="config",
        help="config | hash | none | openai | ollama | any registered provider",
    )
    parser.add_argument(
        "--reranker",
        default="none",
        help="none | config | any registered reranker",
    )
    args = parser.parse_args()
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    init_db()
    with SessionLocal() as db:
        region = db.query(Region).order_by(Region.id).first()
        if region is None:
            region = seed_demo(db)
        code_index.ensure_region_index(db, region.id)
        db.commit()
        result = evaluate_cases(
            db,
            cases,
            region_id=region.id,
            k=max(1, args.k),
            limit=max(1, args.limit),
            provider=_provider(args.provider),
            reranker=_reranker(args.reranker),
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
