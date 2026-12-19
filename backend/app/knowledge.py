"""Lightweight, explainable knowledge indexing and retrieval.

V1 deliberately uses a dependency-free lexical index (Chinese character
bigrams + ASCII words, BM25-style scoring) so the demo works offline.  The
interface is small enough to be swapped for embeddings + pgvector later.
"""
from __future__ import annotations

import math
import re
import uuid
from collections import Counter
from pathlib import Path

from sqlalchemy.orm import Session

from . import config
from .models import EmbeddingVector, KnowledgeEntry, Project, RequirementFeature

EDITABLE_KNOWLEDGE_KINDS = {"BUSINESS_DOC", "MANUAL"}


class KnowledgeAdminError(ValueError):
    pass

_ASCII_RE = re.compile(r"[a-z0-9][a-z0-9_\-]+", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "dist", ".pytest_cache"}
_CODE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".md",
    ".json",
    ".yml",
    ".yaml",
    ".txt",
    ".html",
    ".css",
}


def tokenize(text: str) -> list[str]:
    text = (text or "").lower()
    tokens: list[str] = [m.group(0) for m in _ASCII_RE.finditer(text)]
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def search_knowledge(
    db: Session,
    query: str,
    *,
    kinds: list[str] | None = None,
    limit: int = 6,
    region_id: int | None = None,
) -> list[tuple[float, KnowledgeEntry]]:
    q = db.query(KnowledgeEntry)
    if kinds:
        q = q.filter(KnowledgeEntry.kind.in_(kinds))
    if region_id is not None:
        q = q.filter(KnowledgeEntry.region_id == region_id)
    entries = q.all()
    if not entries:
        return []
    q_tokens = Counter(tokenize(query))
    if not q_tokens:
        return []

    indexed: list[tuple[KnowledgeEntry, Counter[str]]] = []
    df: Counter[str] = Counter()
    total_len = 0
    for entry in entries:
        tf = Counter(tokenize(entry.title + "\n" + entry.content))
        indexed.append((entry, tf))
        df.update(tf.keys())
        total_len += sum(tf.values())
    n_docs = len(indexed)
    avgdl = (total_len / n_docs) if n_docs else 1.0
    k1, b = 1.5, 0.75
    scored: list[tuple[float, KnowledgeEntry]] = []
    for entry, tf in indexed:
        dl = sum(tf.values()) or 1
        score = 0.0
        for token, qf in q_tokens.items():
            f = tf.get(token, 0)
            if not f:
                continue
            idf = math.log(1.0 + (n_docs - df[token] + 0.5) / (df[token] + 0.5))
            score += qf * idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * dl / avgdl))
        title_tokens = set(tokenize(entry.title))
        score += 0.35 * sum(1 for token in title_tokens if token in q_tokens)
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda item: (-item[0], item[1].id))
    return scored[:limit]


def search_similar_requirements(
    db: Session,
    query: str,
    *,
    exclude_feature_code: str | None = None,
    limit: int = 5,
    region_id: int | None = None,
) -> list[dict]:
    scored = search_knowledge(
        db,
        query,
        kinds=["REQUIREMENT_FEATURE"],
        limit=max(limit + 5, 12),
        region_id=region_id,
    )
    filtered: list[tuple[float, KnowledgeEntry]] = []
    for score, entry in scored:
        extra = entry.extra or {}
        code = str(extra.get("feature_code") or entry.source_id)
        if exclude_feature_code and code == exclude_feature_code:
            continue
        filtered.append((score, entry))
    filtered = filtered[:limit]
    if not filtered:
        return []
    max_score = max(score for score, _ in filtered) or 1.0
    results: list[dict] = []
    for score, entry in filtered:
        extra = entry.extra or {}
        snippet = " ".join(entry.content.split())
        results.append(
            {
                "feature_code": str(extra.get("feature_code") or entry.source_id),
                "title": entry.title,
                "similarity": round(min(1.0, score / max_score), 2),
                "snippet": snippet[:180],
            }
        )
    return results


def upsert_knowledge(
    db: Session,
    *,
    kind: str,
    title: str,
    content: str,
    source_type: str,
    source_id: str,
    region_id: int,
    project_id: int | None = None,
    extra: dict | None = None,
) -> KnowledgeEntry:
    entry = (
        db.query(KnowledgeEntry)
        .filter_by(source_type=source_type, source_id=source_id, kind=kind)
        .one_or_none()
    )
    if entry is None:
        entry = KnowledgeEntry(
            kind=kind,
            title=title,
            content=content,
            source_type=source_type,
            source_id=source_id,
            project_id=project_id,
            region_id=region_id,
            extra=extra or {},
        )
        db.add(entry)
    else:
        entry.title = title
        entry.content = content
        entry.project_id = project_id
        entry.extra = extra or {}
    db.flush()
    return entry


def index_requirement_feature(db: Session, feature: RequirementFeature) -> KnowledgeEntry:
    return upsert_knowledge(
        db,
        kind="REQUIREMENT_FEATURE",
        title=feature.title,
        content=feature.description or "",
        source_type="REQUIREMENT_FEATURE",
        source_id=feature.code,
        region_id=feature.region_id,
        extra={"feature_code": feature.code, "status": feature.status},
    )


def index_business_docs(db: Session, region_id: int) -> int:
    count = 0
    if config.BUSINESS_DOCS_DIR.exists():
        for path in sorted(config.BUSINESS_DOCS_DIR.glob("*.md")):
            content = path.read_text(encoding="utf-8", errors="replace")
            title = next(
                (line.lstrip("# ").strip() for line in content.splitlines() if line.startswith("#")),
                path.stem,
            )
            upsert_knowledge(
                db,
                kind="BUSINESS_DOC",
                title=title,
                content=content,
                source_type="BUSINESS_DOC",
                source_id=path.name,
                region_id=region_id,
                extra={"path": path.name},
            )
            count += 1
    return count


def _iter_code_files(root: Path):
    if not root.exists():
        return
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in _CODE_EXTENSIONS:
            continue
        if path.stat().st_size > 200_000:
            continue
        yield path


def index_code_files(db: Session, region_id: int, projects: list[Project]) -> int:
    count = 0
    for project in projects:
        root = Path(project.repo_path)
        if not root.exists():
            continue
        for path in _iter_code_files(root):
            rel = path.relative_to(root).as_posix()
            content = path.read_text(encoding="utf-8", errors="replace")[: config.MAX_CONTEXT_CHARS]
            upsert_knowledge(
                db,
                kind="CODE",
                title=f"{project.name}/{rel}",
                content=content,
                source_type="CODE_FILE",
                source_id=f"{project.name}:{rel}",
                region_id=region_id,
                project_id=project.id,
                extra={"project": project.name, "project_id": project.id, "path": rel},
            )
            count += 1
    return count


def create_manual_entry(
    db: Session, *, region_id: int, title: str, content: str, kind: str
) -> KnowledgeEntry:
    clean_title = (title or "").strip()
    clean_content = (content or "").strip()
    if not clean_title:
        raise KnowledgeAdminError("知识标题不能为空")
    if not clean_content:
        raise KnowledgeAdminError("知识内容不能为空")
    if kind not in EDITABLE_KNOWLEDGE_KINDS:
        raise KnowledgeAdminError("只能新增业务文档或手工知识")
    return upsert_knowledge(
        db,
        kind=kind,
        title=clean_title,
        content=clean_content,
        source_type="MANUAL",
        source_id=f"manual-{uuid.uuid4().hex[:16]}",
        region_id=region_id,
        extra={"manual": True},
    )


def _editable_entry(db: Session, region_id: int, entry_id: int) -> KnowledgeEntry:
    entry = db.query(KnowledgeEntry).filter_by(id=entry_id, region_id=region_id).one_or_none()
    if entry is None:
        raise KnowledgeAdminError("知识条目不存在或不属于当前大区")
    if entry.kind not in EDITABLE_KNOWLEDGE_KINDS or entry.source_type not in {
        "MANUAL",
        "BUSINESS_DOC",
    }:
        raise KnowledgeAdminError("该知识类型由需求、代码或阶段产物生成，不能在此维护")
    return entry


def update_manual_entry(
    db: Session,
    *,
    region_id: int,
    entry_id: int,
    title: str | None = None,
    content: str | None = None,
    kind: str | None = None,
) -> KnowledgeEntry:
    entry = _editable_entry(db, region_id, entry_id)
    if title is not None:
        clean_title = title.strip()
        if not clean_title:
            raise KnowledgeAdminError("知识标题不能为空")
        entry.title = clean_title
    if content is not None:
        clean_content = content.strip()
        if not clean_content:
            raise KnowledgeAdminError("知识内容不能为空")
        entry.content = clean_content
    if kind is not None:
        if kind not in EDITABLE_KNOWLEDGE_KINDS:
            raise KnowledgeAdminError("只能使用业务文档或手工知识类型")
        entry.kind = kind
    db.query(EmbeddingVector).filter(
        EmbeddingVector.target_type == "KNOWLEDGE",
        EmbeddingVector.target_id == entry.id,
    ).delete(synchronize_session=False)
    db.flush()
    return entry


def delete_manual_entry(db: Session, *, region_id: int, entry_id: int) -> None:
    entry = _editable_entry(db, region_id, entry_id)
    db.query(EmbeddingVector).filter(
        EmbeddingVector.target_type == "KNOWLEDGE",
        EmbeddingVector.target_id == entry.id,
    ).delete(synchronize_session=False)
    db.delete(entry)
    db.flush()


def index_project_paths(db: Session, project: Project, relative_paths: list[str]) -> int:
    region_id = project.application.region_id if project.application else 0
    root = Path(project.repo_path)
    count = 0
    for rel in relative_paths:
        path = root / rel
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8", errors="replace")[: config.MAX_CONTEXT_CHARS]
        upsert_knowledge(
            db,
            kind="CODE",
            title=f"{project.name}/{rel}",
            content=content,
            source_type="CODE_FILE",
            source_id=f"{project.name}:{rel}",
            region_id=region_id,
            project_id=project.id,
            extra={"project": project.name, "project_id": project.id, "path": rel},
        )
        count += 1
    return count
