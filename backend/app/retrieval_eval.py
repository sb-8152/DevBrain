"""Retrieval evaluation metrics for BM25 and hybrid retrieval."""
from __future__ import annotations

import math
from typing import Any

from sqlalchemy.orm import Session

from . import embeddings
from .retrieval import search_hybrid


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(ranked[:k]) & relevant) / len(relevant)


def mrr_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    for index, item_id in enumerate(ranked[:k], start=1):
        if item_id in relevant:
            return 1.0 / index
    return 0.0


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    dcg = 0.0
    for index, item_id in enumerate(ranked[:k], start=1):
        if item_id in relevant:
            dcg += 1.0 / math.log2(index + 1)
    ideal_count = min(k, len(relevant))
    idcg = sum(1.0 / math.log2(index + 1) for index in range(1, ideal_count + 1))
    return dcg / idcg if idcg else 0.0


def evaluate_cases(
    db: Session,
    cases: list[dict[str, Any]],
    *,
    region_id: int,
    k: int = 5,
    limit: int | None = None,
    include_code: bool = False,
    provider: embeddings.EmbeddingProvider | None = None,
    reranker: embeddings.Reranker | None = None,
) -> dict:
    selected_provider = provider or embeddings.get_embedding_provider()
    selected_reranker = reranker or embeddings.UnavailableReranker(
        "none", "", "reranker disabled for evaluation"
    )
    results_limit = limit or max(k, 5)
    modes = {
        "bm25": True,
        "hybrid": False,
    }
    output: dict[str, Any] = {
        "k": k,
        "queries": len(cases),
        "embedding": selected_provider.info(),
        "rerank": selected_reranker.info(),
        "modes": {},
        "per_query": [],
    }
    for mode, force_lexical in modes.items():
        rows: list[dict[str, Any]] = []
        for case in cases:
            relevant = set(str(item) for item in case.get("relevant") or [])
            response = search_hybrid(
                db,
                str(case.get("query") or ""),
                region_id=region_id,
                kinds=case.get("kinds"),
                include_code=bool(case.get("include_code", include_code)),
                limit=results_limit,
                provider=selected_provider,
                reranker=selected_reranker,
                force_lexical=force_lexical,
            )
            ranked = [item.document.item_id for item in response.items]
            rows.append(
                {
                    "id": case.get("id"),
                    "query": case.get("query"),
                    "relevant": sorted(relevant),
                    "retrieved": ranked[:k],
                    "mode": response.mode,
                    "recall_at_k": round(recall_at_k(ranked, relevant, k), 4),
                    "mrr": round(mrr_at_k(ranked, relevant, k), 4),
                    "ndcg": round(ndcg_at_k(ranked, relevant, k), 4),
                }
            )
        count = len(rows)
        output["modes"][mode] = {
            "recall_at_k": round(
                sum(row["recall_at_k"] for row in rows) / count if count else 0.0, 4
            ),
            "mrr": round(sum(row["mrr"] for row in rows) / count if count else 0.0, 4),
            "ndcg": round(sum(row["ndcg"] for row in rows) / count if count else 0.0, 4),
        }
        output["per_query"].append({"mode": mode, "items": rows})
    return output
