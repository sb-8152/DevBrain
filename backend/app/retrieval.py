"""Hybrid retrieval over knowledge entries and AST code chunks.

The original ``knowledge.search_knowledge`` BM25 path is left untouched so the
offline stub and existing API remain stable.  This module adds a separate
hybrid service: BM25 over the selected corpus, optional dense vector recall,
RRF fusion, and optional reranking.
"""
from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from . import code_index, config, embeddings, knowledge
from .models import CodeIndexFile, CodeSymbol, EmbeddingVector, KnowledgeEntry, Project


@dataclass
class RetrievalDocument:
    item_id: str
    target_type: str
    target_id: int
    region_id: int
    kind: str
    title: str
    content: str
    metadata: dict
    project_id: int | None
    project_name: str
    path: str
    content_hash: str


@dataclass
class RetrievalCandidate:
    document: RetrievalDocument
    bm25_score: float = 0.0
    vector_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float | None = None
    final_score: float = 0.0
    bm25_rank: int | None = None
    vector_rank: int | None = None

    def public(self) -> dict:
        return {
            "id": self.document.item_id,
            "target_type": self.document.target_type,
            "target_id": self.document.target_id,
            "kind": self.document.kind,
            "title": self.document.title,
            "content": self.document.content,
            "snippet": " ".join(self.document.content.split())[:240],
            "score": round(self.final_score, 6),
            "bm25_score": round(self.bm25_score, 6),
            "vector_score": round(self.vector_score, 6),
            "rrf_score": round(self.rrf_score, 6),
            "rerank_score": (
                round(self.rerank_score, 6) if self.rerank_score is not None else None
            ),
            "bm25_rank": self.bm25_rank,
            "vector_rank": self.vector_rank,
            "metadata": self.document.metadata,
        }


@dataclass
class RetrievalResponse:
    items: list[RetrievalCandidate]
    mode: str
    embedding: dict
    rerank: dict
    rrf_k: int
    documents: int
    fallback_reason: str = ""

    def public(self) -> dict:
        return {
            "mode": self.mode,
            "embedding": self.embedding,
            "rerank": self.rerank,
            "rrf_k": self.rrf_k,
            "documents": self.documents,
            "fallback_reason": self.fallback_reason,
            "items": [item.public() for item in self.items],
        }


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _doc_hash(title: str, content: str) -> str:
    return _text_hash(f"{title}\n{content}")


def _project_map(db: Session) -> dict[int, Project]:
    return {project.id: project for project in db.query(Project).all()}


def _project_filter(project_ids: list[int] | None):
    return project_ids if project_ids else None


def collect_documents(
    db: Session,
    *,
    region_id: int,
    kinds: list[str] | None = None,
    include_code: bool | None = None,
    project_ids: list[int] | None = None,
) -> list[RetrievalDocument]:
    if include_code is None:
        include_code = kinds is None or "CODE" in (kinds or [])
    project_ids = _project_filter(project_ids)
    projects = _project_map(db)
    documents: dict[str, RetrievalDocument] = {}

    knowledge_query = db.query(KnowledgeEntry).filter(KnowledgeEntry.region_id == region_id)
    if project_ids is not None:
        knowledge_query = knowledge_query.filter(
            or_(
                KnowledgeEntry.project_id.in_(project_ids),
                KnowledgeEntry.project_id.is_(None),
            )
        )
    knowledge_kinds: list[str] | None
    if kinds is None:
        knowledge_kinds = None
    else:
        knowledge_kinds = [kind for kind in kinds if kind]
        if include_code and "CODE" in knowledge_kinds:
            knowledge_kinds.remove("CODE")
    if knowledge_kinds != []:
        if knowledge_kinds is not None:
            knowledge_query = knowledge_query.filter(KnowledgeEntry.kind.in_(knowledge_kinds))
        if kinds is None and include_code:
            knowledge_query = knowledge_query.filter(KnowledgeEntry.kind != "CODE")
        for entry in knowledge_query.all():
            extra = entry.extra or {}
            project_name = str(extra.get("project") or "")
            if not project_name and entry.project_id in projects:
                project_name = projects[entry.project_id].name
            path = str(extra.get("path") or "")
            title = entry.title
            metadata = {
                "source_type": entry.source_type,
                "source_id": entry.source_id,
                "project": project_name,
                "path": path,
                "knowledge_id": entry.id,
            }
            if extra.get("feature_code"):
                metadata["feature_code"] = extra["feature_code"]
            document = RetrievalDocument(
                item_id=f"knowledge:{entry.kind}:{entry.source_id}",
                target_type="KNOWLEDGE",
                target_id=entry.id,
                region_id=entry.region_id,
                kind=entry.kind,
                title=title,
                content=entry.content or "",
                metadata=metadata,
                project_id=entry.project_id,
                project_name=project_name,
                path=path,
                content_hash=_doc_hash(title, entry.content or ""),
            )
            documents[document.item_id] = document

    code_docs: dict[str, RetrievalDocument] = {}
    if include_code:
        symbol_query = db.query(CodeSymbol).filter(CodeSymbol.region_id == region_id)
        if project_ids is not None:
            symbol_query = symbol_query.filter(CodeSymbol.project_id.in_(project_ids))
        symbols = symbol_query.all()
        files = {
            file_row.id: file_row
            for file_row in db.query(CodeIndexFile).filter(
                CodeIndexFile.id.in_([symbol.file_id for symbol in symbols])
            )
        } if symbols else {}
        for symbol in symbols:
            file_row = files.get(symbol.file_id)
            project = projects.get(symbol.project_id)
            project_name = project.name if project else ""
            path = file_row.path if file_row else ""
            title = f"{project_name}/{path} · {symbol.qualified_name}".strip("/")
            metadata = {
                "project": project_name,
                "path": path,
                "qualified_name": symbol.qualified_name,
                "symbol_id": symbol.id,
                "kind": symbol.kind,
                "start_line": symbol.start_line,
                "end_line": symbol.end_line,
                "signature": symbol.signature,
                "language": file_row.language if file_row else "",
            }
            document = RetrievalDocument(
                item_id=(
                    f"code:{project_name}:{path}:{symbol.qualified_name}:{symbol.start_line}"
                ),
                target_type="CODE_SYMBOL",
                target_id=symbol.id,
                region_id=symbol.region_id,
                kind="CODE",
                title=title,
                content=symbol.content or "",
                metadata=metadata,
                project_id=symbol.project_id,
                project_name=project_name,
                path=path,
                content_hash=_doc_hash(title, symbol.content or ""),
            )
            code_docs[document.item_id] = document

    if not code_docs and include_code and (kinds is None or "CODE" in (kinds or [])):
        fallback_query = db.query(KnowledgeEntry).filter(
            KnowledgeEntry.region_id == region_id,
            KnowledgeEntry.kind == "CODE",
        )
        if project_ids is not None:
            fallback_query = fallback_query.filter(
                KnowledgeEntry.project_id.in_(project_ids)
            )
        for entry in fallback_query.all():
            extra = entry.extra or {}
            project_name = str(extra.get("project") or "")
            if not project_name and entry.project_id in projects:
                project_name = projects[entry.project_id].name
            path = str(extra.get("path") or "")
            document = RetrievalDocument(
                item_id=f"knowledge:{entry.kind}:{entry.source_id}",
                target_type="KNOWLEDGE",
                target_id=entry.id,
                region_id=entry.region_id,
                kind=entry.kind,
                title=entry.title,
                content=entry.content or "",
                metadata={
                    "source_type": entry.source_type,
                    "source_id": entry.source_id,
                    "project": project_name,
                    "path": path,
                    "knowledge_id": entry.id,
                },
                project_id=entry.project_id,
                project_name=project_name,
                path=path,
                content_hash=_doc_hash(entry.title, entry.content or ""),
            )
            documents[document.item_id] = document
    documents.update(code_docs)
    return list(documents.values())


def _rank_bm25(
    documents: list[RetrievalDocument], query: str, limit: int
) -> list[tuple[RetrievalDocument, float]]:
    query_tokens = knowledge.tokenize(query)
    if not query_tokens:
        return []
    q_counts = defaultdict(int)
    for token in query_tokens:
        q_counts[token] += 1
    tokenized: list[tuple[RetrievalDocument, dict[str, int]]] = []
    df: dict[str, int] = defaultdict(int)
    total_length = 0
    for document in documents:
        counts = defaultdict(int)
        for token in knowledge.tokenize(f"{document.title}\n{document.content}"):
            counts[token] += 1
        tokenized.append((document, counts))
        for token in counts:
            df[token] += 1
        total_length += sum(counts.values())
    count = len(tokenized)
    avgdl = total_length / count if count else 1.0
    k1, b = 1.5, 0.75
    scored: list[tuple[RetrievalDocument, float]] = []
    for document, counts in tokenized:
        doc_length = sum(counts.values()) or 1
        score = 0.0
        for token, query_count in q_counts.items():
            frequency = counts.get(token, 0)
            if not frequency:
                continue
            idf = math.log(1.0 + (count - df[token] + 0.5) / (df[token] + 0.5))
            score += query_count * idf * (frequency * (k1 + 1)) / (
                frequency + k1 * (1 - b + b * doc_length / avgdl)
            )
        title_tokens = set(knowledge.tokenize(document.title))
        score += 0.35 * sum(1 for token in title_tokens if token in q_counts)
        if score > 0:
            scored.append((document, score))
    scored.sort(key=lambda item: (-item[1], item[0].item_id))
    return scored[:limit]


def _embedding_text(document: RetrievalDocument, max_chars: int = 8000) -> str:
    return f"{document.title}\n{document.content}"[:max_chars]


def _ensure_vectors(
    db: Session,
    documents: list[RetrievalDocument],
    provider: embeddings.EmbeddingProvider,
) -> dict[str, list[float]]:
    existing_rows = (
        db.query(EmbeddingVector)
        .filter(
            EmbeddingVector.provider == provider.provider,
            EmbeddingVector.model == provider.model,
        )
        .all()
    )
    existing = {(row.target_type, row.target_id): row for row in existing_rows}
    vectors: dict[str, list[float]] = {}
    missing: list[RetrievalDocument] = []
    for document in documents:
        row = existing.get((document.target_type, document.target_id))
        if row is not None and row.content_hash == document.content_hash and row.vector:
            vectors[document.item_id] = list(row.vector)
        else:
            missing.append(document)
    batch_size = max(1, config.EMBEDDING_BATCH_SIZE)
    for start in range(0, len(missing), batch_size):
        batch = missing[start : start + batch_size]
        batch_vectors = provider.embed([_embedding_text(document) for document in batch])
        if len(batch_vectors) != len(batch):
            raise embeddings.EmbeddingError("embedding provider returned wrong vector count")
        for document, vector in zip(batch, batch_vectors):
            clean_vector = [float(value) for value in vector]
            if not clean_vector:
                raise embeddings.EmbeddingError("embedding provider returned an empty vector")
            row = existing.get((document.target_type, document.target_id))
            if row is None:
                row = EmbeddingVector(
                    target_type=document.target_type,
                    target_id=document.target_id,
                    provider=provider.provider,
                    model=provider.model,
                    region_id=document.region_id,
                    project_id=document.project_id,
                )
                db.add(row)
                existing[(document.target_type, document.target_id)] = row
            row.dimension = len(clean_vector)
            row.vector = clean_vector
            row.content_hash = document.content_hash
            row.region_id = document.region_id
            row.project_id = document.project_id
            vectors[document.item_id] = clean_vector
    db.flush()
    return vectors


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


def _rank_vectors(
    documents: list[RetrievalDocument],
    vectors: dict[str, list[float]],
    query_vector: list[float],
    limit: int,
) -> list[tuple[RetrievalDocument, float]]:
    scored: list[tuple[RetrievalDocument, float]] = []
    for document in documents:
        vector = vectors.get(document.item_id)
        if vector is None:
            continue
        score = _cosine(vector, query_vector)
        if score > 0:
            scored.append((document, score))
    scored.sort(key=lambda item: (-item[1], item[0].item_id))
    return scored[:limit]


def hybrid_enabled_for_runtime(
    runtime_key: str | None, provider: embeddings.EmbeddingProvider | None = None
) -> tuple[bool, str]:
    if config.FORCE_STUB or (runtime_key or "") == "stub":
        return False, "offline stub keeps the original lexical retrieval path"
    if config.RETRIEVAL_MODE in {"lexical", "off", "bm25"}:
        return False, "DEVBRAIN_RETRIEVAL_MODE is lexical"
    if config.RETRIEVAL_MODE not in {"auto", "hybrid"}:
        return False, f"unknown retrieval mode: {config.RETRIEVAL_MODE}"
    selected = provider or embeddings.get_embedding_provider()
    if not selected.available:
        return False, selected.reason or "embedding provider unavailable"
    return True, ""


def retrieval_status() -> dict:
    provider = embeddings.get_embedding_provider()
    reranker = embeddings.get_reranker()
    return {
        "mode": config.RETRIEVAL_MODE,
        "output_mode": "hybrid" if provider.available else "bm25",
        "embedding": provider.info(),
        "rerank": reranker.info(),
        "rrf_k": config.RETRIEVAL_RRF_K,
        "candidates": config.RETRIEVAL_CANDIDATES,
        "rerank_candidates": config.RETRIEVAL_RERANK_CANDIDATES,
    }


def search_hybrid(
    db: Session,
    query: str,
    *,
    region_id: int,
    kinds: list[str] | None = None,
    include_code: bool | None = None,
    project_ids: list[int] | None = None,
    limit: int = 8,
    provider: embeddings.EmbeddingProvider | None = None,
    reranker: embeddings.Reranker | None = None,
    force_lexical: bool = False,
    candidate_limit: int | None = None,
) -> RetrievalResponse:
    limit = max(1, limit)
    provider = provider or embeddings.get_embedding_provider()
    reranker = reranker or embeddings.get_reranker()
    embedding_info = provider.info()
    rerank_info = reranker.info()
    fallback_reasons: list[str] = []
    if not query.strip():
        embedding_info["used"] = False
        rerank_info["used"] = False
        return RetrievalResponse(
            items=[],
            mode="bm25",
            embedding=embedding_info,
            rerank=rerank_info,
            rrf_k=config.RETRIEVAL_RRF_K,
            documents=0,
            fallback_reason="empty query",
        )
    documents = collect_documents(
        db,
        region_id=region_id,
        kinds=kinds,
        include_code=include_code,
        project_ids=project_ids,
    )
    if not documents:
        embedding_info["used"] = False
        rerank_info["used"] = False
        return RetrievalResponse(
            items=[],
            mode="bm25",
            embedding=embedding_info,
            rerank=rerank_info,
            rrf_k=config.RETRIEVAL_RRF_K,
            documents=0,
            fallback_reason="no documents available",
        )

    pool = max(limit * 4, candidate_limit or config.RETRIEVAL_CANDIDATES)
    bm25_ranked = _rank_bm25(documents, query, pool)
    vector_ranked: list[tuple[RetrievalDocument, float]] = []
    vector_used = False
    if force_lexical:
        fallback_reasons.append("lexical mode requested")
    elif not provider.available:
        fallback_reasons.append(provider.reason or "embedding provider unavailable")
    else:
        try:
            vectors = _ensure_vectors(db, documents, provider)
            query_vector = provider.embed([query])[0]
            vector_ranked = _rank_vectors(documents, vectors, query_vector, pool)
            vector_used = bool(vector_ranked)
        except embeddings.EmbeddingError as exc:
            vector_used = False
            fallback_reasons.append(f"embedding request failed: {exc}")

    candidates: dict[str, RetrievalCandidate] = {}

    def candidate(document: RetrievalDocument) -> RetrievalCandidate:
        if document.item_id not in candidates:
            candidates[document.item_id] = RetrievalCandidate(document=document)
        return candidates[document.item_id]

    for rank, (document, score) in enumerate(bm25_ranked, start=1):
        item = candidate(document)
        item.bm25_score = score
        item.bm25_rank = rank
    for rank, (document, score) in enumerate(vector_ranked, start=1):
        item = candidate(document)
        item.vector_score = score
        item.vector_rank = rank

    rrf_k = config.RETRIEVAL_RRF_K
    for item in candidates.values():
        score = 0.0
        if item.bm25_rank is not None:
            score += 1.0 / (rrf_k + item.bm25_rank)
        if item.vector_rank is not None:
            score += 1.0 / (rrf_k + item.vector_rank)
        item.rrf_score = score
        item.final_score = score
    if vector_used and not bm25_ranked:
        fallback_reasons.append("BM25 returned no candidates; using vector recall only")

    ordered = sorted(candidates.values(), key=lambda item: (-item.rrf_score, item.document.item_id))
    rerank_used = False
    if reranker.available and ordered and not force_lexical:
        top = ordered[: max(1, config.RETRIEVAL_RERANK_CANDIDATES)]
        try:
            rerank_scores = reranker.rerank(
                query,
                [f"{item.document.title}\n{item.document.content}"[:8000] for item in top],
            )
            if len(rerank_scores) != len(top):
                raise embeddings.RerankError("reranker returned wrong score count")
            for item, score in zip(top, rerank_scores):
                item.rerank_score = float(score)
            ordered = sorted(
                ordered,
                key=lambda item: (
                    1 if item.rerank_score is not None else 0,
                    item.rerank_score if item.rerank_score is not None else float("-inf"),
                    item.rrf_score,
                ),
                reverse=True,
            )
            rerank_used = True
        except embeddings.RerankError as exc:
            fallback_reasons.append(f"rerank request failed: {exc}")
    for item in ordered:
        if item.rerank_score is not None:
            item.final_score = item.rerank_score
    embedding_info = provider.info()
    embedding_info["used"] = vector_used
    rerank_info = reranker.info()
    rerank_info["used"] = rerank_used
    return RetrievalResponse(
        items=ordered[:limit],
        mode="hybrid" if vector_used else "bm25",
        embedding=embedding_info,
        rerank=rerank_info,
        rrf_k=rrf_k,
        documents=len(documents),
        fallback_reason="; ".join(reason for reason in fallback_reasons if reason),
    )
