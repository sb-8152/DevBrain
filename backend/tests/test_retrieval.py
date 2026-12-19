"""Tests for hybrid retrieval, degradation, caching, rerank, and metrics."""
from __future__ import annotations

import pytest

from app import config, embeddings, engine, retrieval
from app.db import SessionLocal
from app.models import Region, StageRun
from app.retrieval_eval import mrr_at_k, ndcg_at_k, recall_at_k

DEV = {"X-User": "dev"}
DELIVERY = {"X-User": "delivery"}
KNOWLEDGE_KINDS = ["REQUIREMENT_FEATURE", "BUSINESS_DOC"]


class CountingHashProvider(embeddings.HashingEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__(dimension=64, model="counting-hash-64")
        self.batches: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.batches.append(list(texts))
        return super().embed(texts)


class ReverseReranker(embeddings.Reranker):
    provider = "test-reranker"
    model = "reverse"
    available = True
    reason = ""

    def info(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "available": self.available,
            "reason": self.reason,
        }

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [float(index) for index in range(len(documents))]


def _region(db) -> int:
    region = db.query(Region).order_by(Region.id).first()
    assert region is not None
    return region.id


def test_hybrid_search_uses_vectors_and_caches_embeddings(client):
    provider = CountingHashProvider()
    with SessionLocal() as db:
        first = retrieval.search_hybrid(
            db,
            "预约挂号优先规则",
            region_id=_region(db),
            kinds=KNOWLEDGE_KINDS,
            include_code=False,
            limit=5,
            provider=provider,
            reranker=embeddings.UnavailableReranker("none", "", "test"),
        )
        db.commit()
        assert first.mode == "hybrid"
        assert first.embedding["used"] is True
        assert first.items
        assert first.documents >= 6
        assert len(provider.batches) == 2
        assert len(provider.batches[0]) == first.documents
        assert provider.batches[1] == ["预约挂号优先规则"]

        # The second query reuses the stored document vectors; only the query
        # itself is embedded.
        second = retrieval.search_hybrid(
            db,
            "扩展点规则",
            region_id=_region(db),
            kinds=KNOWLEDGE_KINDS,
            include_code=False,
            limit=5,
            provider=provider,
            reranker=embeddings.UnavailableReranker("none", "", "test"),
        )
        db.commit()
        assert second.mode == "hybrid"
        assert len(provider.batches) == 3
        assert provider.batches[2] == ["扩展点规则"]


def test_no_embedding_provider_degrades_to_bm25(client):
    provider = embeddings.UnavailableEmbeddingProvider(
        "none", "", "embedding provider disabled for this test"
    )
    with SessionLocal() as db:
        response = retrieval.search_hybrid(
            db,
            "老年患者优先",
            region_id=_region(db),
            kinds=KNOWLEDGE_KINDS,
            include_code=False,
            limit=5,
            provider=provider,
            reranker=embeddings.UnavailableReranker("none", "", "test"),
        )
        assert response.mode == "bm25"
        assert response.embedding["used"] is False
        assert "disabled" in response.fallback_reason
        assert response.items


def test_optional_rerank_can_reorder_results(client):
    provider = CountingHashProvider()
    with SessionLocal() as db:
        base = retrieval.search_hybrid(
            db,
            "预约挂号优先规则",
            region_id=_region(db),
            kinds=KNOWLEDGE_KINDS,
            include_code=False,
            limit=5,
            provider=provider,
            reranker=embeddings.UnavailableReranker("none", "", "test"),
        )
        reranked = retrieval.search_hybrid(
            db,
            "预约挂号优先规则",
            region_id=_region(db),
            kinds=KNOWLEDGE_KINDS,
            include_code=False,
            limit=5,
            provider=provider,
            reranker=ReverseReranker(),
        )
        db.commit()
        assert reranked.rerank["used"] is True
        assert reranked.mode == "hybrid"
        assert base.items[0].document.item_id != reranked.items[0].document.item_id
        assert reranked.items[0].rerank_score is not None


def test_code_symbols_are_returned_by_hybrid_search(client):
    provider = CountingHashProvider()
    with SessionLocal() as db:
        response = retrieval.search_hybrid(
            db,
            "ExtensionRegistry register",
            region_id=_region(db),
            kinds=["CODE"],
            include_code=True,
            limit=5,
            provider=provider,
            reranker=embeddings.UnavailableReranker("none", "", "test"),
        )
        assert response.mode == "hybrid"
        code_items = [item for item in response.items if item.document.kind == "CODE"]
        assert code_items
        assert any(item.document.metadata.get("path") for item in code_items)
        assert any(item.document.metadata.get("qualified_name") for item in code_items)


def test_hybrid_api_degrades_without_key_and_uses_hash_when_configured(client, monkeypatch):
    response = client.get(
        "/api/knowledge/hybrid-search",
        params={"q": "预约挂号"},
        headers=DEV,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["mode"] == "bm25"
    assert payload["embedding"]["used"] is False

    monkeypatch.setattr(config, "EMBEDDING_PROVIDER", "hash")
    response = client.get(
        "/api/knowledge/hybrid-search",
        params={"q": "预约挂号", "kind": "BUSINESS_DOC"},
        headers=DEV,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["mode"] == "hybrid"
    assert payload["embedding"]["used"] is True

    assert (
        client.get(
            "/api/knowledge/hybrid-search", params={"q": "预约挂号"}, headers=DELIVERY
        ).status_code
        == 403
    )
    status = client.get("/api/retrieval/status", headers=DEV)
    assert status.status_code == 200
    assert "code_index" in status.json()


def test_configured_embedding_without_key_reports_degradation(client, monkeypatch):
    monkeypatch.setattr(config, "EMBEDDING_PROVIDER", "openai")
    monkeypatch.setattr(config, "EMBEDDING_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "text-embedding-3-small")
    provider = embeddings.get_embedding_provider()
    assert provider.available is False
    assert "API key" in provider.reason


def test_runtime_hybrid_gate_keeps_stub_lexical(client, monkeypatch):
    monkeypatch.setattr(config, "FORCE_STUB", False)
    monkeypatch.setattr(config, "EMBEDDING_PROVIDER", "hash")
    assert retrieval.hybrid_enabled_for_runtime("stub")[0] is False
    assert retrieval.hybrid_enabled_for_runtime("native")[0] is True
    monkeypatch.setattr(config, "FORCE_STUB", True)
    assert retrieval.hybrid_enabled_for_runtime("native")[0] is False


def test_engine_retrieval_tools_use_hybrid_when_native(client, monkeypatch):
    features = client.get("/api/requirement-hub/features", headers=DEV).json()
    feature = next(item for item in features if item["code"] == "RH-1001")
    brain = client.post(
        f"/api/requirement-hub/features/{feature['id']}/brain", headers=DEV
    ).json()
    run = client.post(
        f"/api/instances/{brain['id']}/stages/REQUIREMENT_DESCRIPTION/runs",
        headers=DELIVERY,
        json={"content": "预约挂号展示优先标识。"},
    ).json()
    monkeypatch.setattr(config, "FORCE_STUB", False)
    monkeypatch.setattr(config, "EMBEDDING_PROVIDER", "hash")
    monkeypatch.setattr(config, "RETRIEVAL_MODE", "auto")
    with SessionLocal() as db:
        db_run = db.query(StageRun).filter_by(id=run["id"]).one()
        db_run.runtime_key = "native"
        db.commit()
        db_run = db.query(StageRun).filter_by(id=run["id"]).one()
        code_items = engine._search_tool(
            db, db_run, "search_code", "ExtensionRegistry register", ["CODE"], 4
        )
        db.commit()
        assert code_items
        assert any(item["kind"] == "CODE" for item in code_items)
        assert any(item["path"] for item in code_items)
        similar = engine._similar_tool(
            db, db_run, "预约挂号 优先规则", exclude_feature_code="RH-1001", limit=3
        )
        db.commit()
        assert similar
    trace = client.get(f"/api/stage-runs/{run['id']}", headers=DEV).json()
    retrieval_events = [
        event
        for event in trace["trace_events"]
        if event["type"] == "TOOL_RESULT"
        and event["payload"].get("result", {}).get("retrieval")
    ]
    assert retrieval_events
    assert all(
        event["payload"]["result"]["retrieval"]["mode"] == "hybrid"
        for event in retrieval_events
    )


def test_retrieval_metrics():
    ranked = ["a", "b", "c", "d"]
    relevant = {"b", "x"}
    assert recall_at_k(ranked, relevant, 3) == 0.5
    assert recall_at_k(ranked, relevant, 1) == 0.0
    assert mrr_at_k(ranked, relevant, 3) == 0.5
    assert ndcg_at_k(ranked, relevant, 3) == pytest.approx(0.3869, abs=0.0001)
    assert ndcg_at_k(["x", "b"], {"x", "b"}, 2) == pytest.approx(1.0)
