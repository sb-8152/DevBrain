"""Tree-sitter code indexing: symbols, chunks, and call relationships.

The index is intentionally additive: existing knowledge entries and lexical
search stay intact.  Code files are parsed into function/class chunks, and
file hashes make subsequent updates incremental.  Tree-sitter is an optional
capability at runtime; when it is unavailable the rest of DevBrain still works.
"""
from __future__ import annotations

import hashlib
import math
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from . import config, knowledge
from .models import Application, CodeCall, CodeIndexFile, CodeSymbol, Project

_LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}
_SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".next",
    ".nuxt",
    "coverage",
}
_MAX_FILE_BYTES = 500_000
_IDENTIFIER_RE = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


@dataclass
class ParsedChunk:
    kind: str
    name: str
    qualified_name: str
    parent_qualified_name: str
    start_line: int
    end_line: int
    signature: str
    content: str


@dataclass
class ParsedCall:
    caller_chunk_index: int | None
    caller_qualified_name: str
    callee_name: str
    callee_raw: str
    line: int


@dataclass
class ParsedFile:
    language: str
    chunks: list[ParsedChunk]
    calls: list[ParsedCall]


def _load_parser(language: str):
    try:
        from tree_sitter import Parser

        return Parser(_grammar_language(language))
    except Exception as exc:
        raise CodeIndexUnavailable(str(exc)) from exc


_GRAMMAR_CACHE: dict[str, Any] = {}


def _grammar_language(language: str):
    from tree_sitter import Language

    cached = _GRAMMAR_CACHE.get(language)
    if cached is not None:
        return cached
    if language == "python":
        import tree_sitter_python as grammar

        lang = Language(grammar.language())
    elif language == "javascript":
        import tree_sitter_javascript as grammar

        lang = Language(grammar.language())
    elif language == "typescript":
        import tree_sitter_typescript as grammar

        lang = Language(grammar.language_typescript())
    elif language == "tsx":
        import tree_sitter_typescript as grammar

        lang = Language(grammar.language_tsx())
    else:
        raise ValueError(f"unsupported language: {language}")
    _GRAMMAR_CACHE[language] = lang
    return lang


class CodeIndexUnavailable(RuntimeError):
    """Raised when Tree-sitter or a grammar is not installed."""


_AVAILABILITY_CACHE: tuple[bool, str] | None = None


def language_available() -> tuple[bool, str]:
    global _AVAILABILITY_CACHE
    if _AVAILABILITY_CACHE is not None:
        return _AVAILABILITY_CACHE
    try:
        for language in {"python", "javascript", "typescript", "tsx"}:
            _load_parser(language)
        _AVAILABILITY_CACHE = (True, "")
    except CodeIndexUnavailable as exc:
        _AVAILABILITY_CACHE = (False, str(exc))
    except Exception as exc:
        _AVAILABILITY_CACHE = (False, str(exc))
    return _AVAILABILITY_CACHE


def _node_text(node) -> str:
    return node.text.decode("utf-8", errors="replace") if node is not None else ""


def _first_line(text: str, limit: int = 800) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:limit]
    return ""


def _callee_name(node) -> str:
    if node is None:
        return ""
    attr = node.child_by_field_name("attribute") or node.child_by_field_name("property")
    if attr is not None:
        return _node_text(attr)
    if node.type in {"identifier", "property_identifier", "type_identifier"}:
        return _node_text(node)
    identifiers = _IDENTIFIER_RE.findall(_node_text(node))
    return identifiers[-1] if identifiers else ""


def _chunk_spec(node, scope: list[tuple[str, str]]) -> tuple[str, str, Any] | None:
    node_type = node.type
    name_node = node.child_by_field_name("name")
    content_node = node
    kind = ""
    if node_type == "function_definition":
        kind = "method" if any(scope_kind == "class" for _, scope_kind in scope) else "function"
        parent = node.parent
        if parent is not None and parent.type == "decorated_definition":
            content_node = parent
    elif node_type in {"class_definition", "class_declaration"}:
        kind = "class"
    elif node_type in {"function_declaration", "generator_function_declaration"}:
        kind = "function"
    elif node_type == "method_definition":
        kind = "method"
    elif node_type == "variable_declarator":
        value = node.child_by_field_name("value")
        if value is None or value.type not in {
            "arrow_function",
            "function_expression",
            "function",
        }:
            return None
        kind = "function"
    else:
        return None
    if name_node is None:
        return None
    name = _node_text(name_node).strip()
    if not name:
        return None
    return name, kind, content_node


def _chunks_from_tree(tree) -> list[ParsedChunk]:
    chunks: list[ParsedChunk] = []

    def walk(node, scope: list[tuple[str, str]]) -> None:
        spec = _chunk_spec(node, scope)
        if spec is not None:
            name, kind, content_node = spec
            scope_names = [item[0] for item in scope]
            qualified_name = ".".join([*scope_names, name])
            content = _node_text(content_node)
            chunks.append(
                ParsedChunk(
                    kind=kind,
                    name=name,
                    qualified_name=qualified_name,
                    parent_qualified_name=".".join(scope_names),
                    start_line=content_node.start_point.row + 1,
                    end_line=content_node.end_point.row + 1,
                    signature=_first_line(_node_text(node)),
                    content=content,
                )
            )
            next_scope = [*scope, (name, kind)]
            for child in node.named_children:
                walk(child, next_scope)
            return
        for child in node.named_children:
            walk(child, scope)

    walk(tree.root_node, [])
    return chunks


def extract_chunks(source: bytes, language: str) -> list[ParsedChunk]:
    parser = _load_parser(language)
    return _chunks_from_tree(parser.parse(source))


def _calls_from_tree(tree, chunks: list[ParsedChunk]) -> list[ParsedCall]:
    call_nodes: list[Any] = []
    function_chunks = [
        (index, chunk) for index, chunk in enumerate(chunks) if chunk.kind in {"function", "method"}
    ]

    def collect(node) -> None:
        if node.type in {"call", "call_expression", "new_expression"}:
            call_nodes.append(node)
        for child in node.named_children:
            collect(child)

    collect(tree.root_node)
    calls: list[ParsedCall] = []
    for node in call_nodes:
        if node.type == "new_expression":
            callee_node = node.child_by_field_name("constructor")
        else:
            callee_node = node.child_by_field_name("function")
        if callee_node is None:
            continue
        line = node.start_point.row + 1
        containing = [
            (index, chunk)
            for index, chunk in function_chunks
            if chunk.start_line <= line <= chunk.end_line
        ]
        containing.sort(key=lambda item: item[1].end_line - item[1].start_line)
        caller_index, caller = (containing[0] if containing else (None, None))
        raw = _node_text(callee_node).strip()
        name = _callee_name(callee_node)
        if not name:
            continue
        calls.append(
            ParsedCall(
                caller_chunk_index=caller_index,
                caller_qualified_name=caller.qualified_name if caller else "",
                callee_name=name,
                callee_raw=raw[:500],
                line=line,
            )
        )
    return calls


def extract_calls(source: bytes, language: str, chunks: list[ParsedChunk]) -> list[ParsedCall]:
    parser = _load_parser(language)
    return _calls_from_tree(parser.parse(source), chunks)


def parse_source(source: bytes, language: str) -> ParsedFile:
    parser = _load_parser(language)
    tree = parser.parse(source)
    chunks = _chunks_from_tree(tree)
    calls = _calls_from_tree(tree, chunks)
    return ParsedFile(language=language, chunks=chunks, calls=calls)


def _language_for(path: Path) -> str | None:
    return _LANGUAGE_BY_SUFFIX.get(path.suffix.lower())


def iter_code_files(root: Path):
    if not root.exists():
        return
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if _language_for(path) is None:
            continue
        try:
            if path.stat().st_size > _MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        yield path


def _project_files(db: Session, project_id: int) -> dict[str, CodeIndexFile]:
    rows = db.query(CodeIndexFile).filter(CodeIndexFile.project_id == project_id).all()
    return {row.path: row for row in rows}


def _delete_file_contents(db: Session, row: CodeIndexFile) -> None:
    symbols = db.query(CodeSymbol).filter(CodeSymbol.file_id == row.id).all()
    symbol_ids = [symbol.id for symbol in symbols]
    if symbol_ids:
        # Calls from any file may point at symbols in this file.
        db.query(CodeCall).filter(CodeCall.callee_symbol_id.in_(symbol_ids)).update(
            {CodeCall.callee_symbol_id: None}, synchronize_session=False
        )
    db.query(CodeCall).filter(CodeCall.file_id == row.id).delete(synchronize_session=False)
    db.query(CodeSymbol).filter(CodeSymbol.file_id == row.id).delete(synchronize_session=False)


def _resolve_project_calls(db: Session, project: Project) -> int:
    symbols = db.query(CodeSymbol).filter(CodeSymbol.project_id == project.id).all()
    calls = db.query(CodeCall).filter(CodeCall.project_id == project.id).all()
    by_id = {symbol.id: symbol for symbol in symbols}
    by_name: dict[str, list[CodeSymbol]] = defaultdict(list)
    by_qualified: dict[str, list[CodeSymbol]] = defaultdict(list)
    for symbol in symbols:
        by_name[symbol.name].append(symbol)
        by_qualified[symbol.qualified_name].append(symbol)

    def choose(candidates: list[CodeSymbol], call: CodeCall, caller: CodeSymbol | None):
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]
        same_file = [symbol for symbol in candidates if symbol.file_id == call.file_id]
        if len(same_file) == 1:
            return same_file[0]
        if caller is not None and caller.parent_qualified_name:
            same_parent = [
                symbol
                for symbol in candidates
                if symbol.parent_qualified_name == caller.parent_qualified_name
            ]
            if len(same_parent) == 1:
                return same_parent[0]
            local = by_qualified.get(f"{caller.parent_qualified_name}.{call.callee_name}")
            if local and len(local) == 1:
                return local[0]
        return None

    resolved = 0
    for call in calls:
        caller = by_id.get(call.caller_symbol_id) if call.caller_symbol_id else None
        target = None
        exact = by_qualified.get(call.callee_raw.strip())
        if exact:
            target = choose(exact, call, caller)
        if target is None:
            target = choose(by_name.get(call.callee_name, []), call, caller)
        call.callee_symbol_id = target.id if target else None
        if target is not None:
            resolved += 1
    return resolved


def index_project(db: Session, project: Project, *, force: bool = False) -> dict:
    if not config.CODE_INDEX_ENABLED:
        return {
            "project": project.name,
            "enabled": False,
            "files_total": 0,
            "files_parsed": 0,
            "files_unchanged": 0,
            "files_removed": 0,
            "symbols_created": 0,
            "calls_created": 0,
            "calls_resolved": 0,
            "duration_ms": 0,
            "engine": "tree-sitter",
        }
    started = time.perf_counter()
    root = Path(project.repo_path)
    existing = _project_files(db, project.id)
    seen_paths: set[str] = set()
    parsed = unchanged = symbols_created = calls_created = 0
    if root.exists():
        for path in iter_code_files(root):
            relative = path.relative_to(root).as_posix()
            language = _language_for(path)
            if language is None:
                continue
            seen_paths.add(relative)
            try:
                source = path.read_bytes()
            except OSError:
                continue
            digest = hashlib.sha256(source).hexdigest()
            row = existing.get(relative)
            if row is not None and not force and row.content_hash == digest:
                unchanged += 1
                continue
            parsed_file = parse_source(source, language)
            if row is not None:
                _delete_file_contents(db, row)
                row.language = language
                row.content_hash = digest
                row.size = len(source)
                row.symbol_count = len(parsed_file.chunks)
            else:
                row = CodeIndexFile(
                    region_id=project.application.region_id,
                    project_id=project.id,
                    path=relative,
                    language=language,
                    content_hash=digest,
                    size=len(source),
                    symbol_count=len(parsed_file.chunks),
                )
                db.add(row)
                db.flush()
            symbols: list[CodeSymbol] = []
            for chunk in parsed_file.chunks:
                symbol = CodeSymbol(
                    file_id=row.id,
                    region_id=project.application.region_id,
                    project_id=project.id,
                    kind=chunk.kind,
                    name=chunk.name,
                    qualified_name=chunk.qualified_name,
                    parent_qualified_name=chunk.parent_qualified_name,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    signature=chunk.signature,
                    content=chunk.content,
                    content_hash=hashlib.sha256(chunk.content.encode("utf-8")).hexdigest(),
                )
                db.add(symbol)
                symbols.append(symbol)
            db.flush()
            for call in parsed_file.calls:
                caller_symbol = (
                    symbols[call.caller_chunk_index]
                    if call.caller_chunk_index is not None
                    and call.caller_chunk_index < len(symbols)
                    else None
                )
                db.add(
                    CodeCall(
                        file_id=row.id,
                        region_id=project.application.region_id,
                        project_id=project.id,
                        caller_symbol_id=caller_symbol.id if caller_symbol else None,
                        caller_qualified_name=call.caller_qualified_name,
                        callee_name=call.callee_name,
                        callee_raw=call.callee_raw,
                        line=call.line,
                    )
                )
            parsed += 1
            symbols_created += len(symbols)
            calls_created += len(parsed_file.calls)
    removed = 0
    for relative, row in existing.items():
        if relative in seen_paths:
            continue
        _delete_file_contents(db, row)
        db.delete(row)
        removed += 1
    db.flush()
    calls_resolved = _resolve_project_calls(db, project)
    db.flush()
    return {
        "project": project.name,
        "enabled": True,
        "files_total": len(seen_paths),
        "files_parsed": parsed,
        "files_unchanged": unchanged,
        "files_removed": removed,
        "symbols_created": symbols_created,
        "calls_created": calls_created,
        "calls_resolved": calls_resolved,
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "engine": "tree-sitter",
    }


def _region_projects(db: Session, region_id: int) -> list[Project]:
    return (
        db.query(Project)
        .join(Application)
        .filter(Application.region_id == region_id)
        .order_by(Project.id)
        .all()
    )


def index_region(db: Session, region_id: int, *, force: bool = False) -> dict:
    if not config.CODE_INDEX_ENABLED:
        return {"enabled": False, "reason": "DEVBRAIN_CODE_INDEX_ENABLED is disabled", "projects": []}
    available, reason = language_available()
    if not available:
        return {"enabled": False, "reason": reason, "projects": []}
    stats: list[dict] = []
    for project in _region_projects(db, region_id):
        stats.append(index_project(db, project, force=force))
    return {
        "enabled": True,
        "reason": "",
        "projects": stats,
        "files_total": sum(item["files_total"] for item in stats),
        "symbols_created": sum(item["symbols_created"] for item in stats),
        "calls_created": sum(item["calls_created"] for item in stats),
    }


def ensure_region_index(db: Session, region_id: int, *, force: bool = False) -> dict:
    if not force and config.CODE_INDEX_ENABLED:
        project_ids = {project.id for project in _region_projects(db, region_id)}
        if project_ids:
            indexed_projects = {
                row[0]
                for row in db.query(CodeIndexFile.project_id)
                .filter(CodeIndexFile.project_id.in_(project_ids))
                .distinct()
                .all()
            }
            if project_ids <= indexed_projects:
                return {
                    "enabled": True,
                    "skipped": True,
                    "reason": "all region projects are already indexed",
                }
    return index_region(db, region_id, force=force)


def status(db: Session, region_id: int) -> dict:
    available, reason = language_available()
    projects = _region_projects(db, region_id)
    project_ids = [project.id for project in projects]
    files = symbols = calls = 0
    if project_ids:
        files = (
            db.query(CodeIndexFile).filter(CodeIndexFile.project_id.in_(project_ids)).count()
        )
        symbols = db.query(CodeSymbol).filter(CodeSymbol.project_id.in_(project_ids)).count()
        calls = db.query(CodeCall).filter(CodeCall.project_id.in_(project_ids)).count()
    return {
        "enabled": bool(config.CODE_INDEX_ENABLED),
        "available": available,
        "reason": reason,
        "engine": "tree-sitter",
        "projects": len(projects),
        "files": files,
        "symbols": symbols,
        "calls": calls,
        "languages": ["python", "javascript", "typescript", "tsx"],
        "incremental": True,
    }


def _symbol_summary(symbol: CodeSymbol, path: str) -> dict:
    return {
        "id": symbol.id,
        "kind": symbol.kind,
        "name": symbol.name,
        "qualified_name": symbol.qualified_name,
        "parent_qualified_name": symbol.parent_qualified_name,
        "project_id": symbol.project_id,
        "path": path,
        "language": "",
        "start_line": symbol.start_line,
        "end_line": symbol.end_line,
        "signature": symbol.signature,
    }


def search_symbols(
    db: Session,
    query: str,
    *,
    region_id: int,
    project_name: str | None = None,
    limit: int = 8,
) -> list[tuple[float, CodeSymbol]]:
    query_tokens = Counter(knowledge.tokenize(query))
    if not query_tokens:
        return []
    symbol_query = db.query(CodeSymbol).filter(CodeSymbol.region_id == region_id)
    if project_name:
        symbol_query = symbol_query.join(Project).filter(Project.name == project_name)
    symbols = symbol_query.all()
    if not symbols:
        return []
    file_paths = {
        row.id: row.path
        for row in db.query(CodeIndexFile).filter(CodeIndexFile.id.in_([s.file_id for s in symbols]))
    }
    tokenized: list[tuple[CodeSymbol, Counter[str]]] = []
    df: Counter[str] = Counter()
    total_length = 0
    for symbol in symbols:
        text = f"{symbol.qualified_name}\n{symbol.signature}\n{symbol.content}"
        tf = Counter(knowledge.tokenize(text))
        tokenized.append((symbol, tf))
        df.update(tf.keys())
        total_length += sum(tf.values())
    count = len(tokenized)
    avgdl = total_length / count if count else 1.0
    k1, b = 1.5, 0.75
    scored: list[tuple[float, CodeSymbol]] = []
    for symbol, tf in tokenized:
        dl = sum(tf.values()) or 1
        score = 0.0
        for token, qf in query_tokens.items():
            frequency = tf.get(token, 0)
            if not frequency:
                continue
            idf = math.log(1.0 + (count - df[token] + 0.5) / (df[token] + 0.5))
            score += qf * idf * (frequency * (k1 + 1)) / (
                frequency + k1 * (1 - b + b * dl / avgdl)
            )
        name_tokens = set(knowledge.tokenize(symbol.qualified_name))
        score += 0.5 * sum(1 for token in name_tokens if token in query_tokens)
        if score > 0:
            scored.append((score, symbol))
    scored.sort(key=lambda item: (-item[0], item[1].id))
    return scored[:limit]


def search_symbols_payload(
    db: Session, query: str, *, region_id: int, project_name: str | None = None, limit: int = 8
) -> list[dict]:
    results = search_symbols(
        db, query, region_id=region_id, project_name=project_name, limit=limit
    )
    file_paths = {
        row.id: row.path
        for row in db.query(CodeIndexFile).filter(
            CodeIndexFile.id.in_([symbol.file_id for _, symbol in results])
        )
    }
    project_names = {
        project.id: project.name
        for project in db.query(Project).filter(
            Project.id.in_([symbol.project_id for _, symbol in results])
        )
    }
    payloads: list[dict] = []
    for score, symbol in results:
        item = _symbol_summary(symbol, file_paths.get(symbol.file_id, ""))
        item["project"] = project_names.get(symbol.project_id, "")
        item["score"] = round(score, 3)
        payloads.append(item)
    return payloads


def call_graph(db: Session, symbol_id: int, region_id: int) -> dict | None:
    symbol = db.query(CodeSymbol).filter_by(id=symbol_id, region_id=region_id).one_or_none()
    if symbol is None:
        return None
    file_row = db.query(CodeIndexFile).filter_by(id=symbol.file_id).one_or_none()
    project = db.query(Project).filter_by(id=symbol.project_id).one_or_none()
    outgoing = db.query(CodeCall).filter(CodeCall.caller_symbol_id == symbol.id).all()
    incoming = db.query(CodeCall).filter(CodeCall.callee_symbol_id == symbol.id).all()

    def callee_info(call: CodeCall) -> dict:
        target = (
            db.query(CodeSymbol).filter_by(id=call.callee_symbol_id).one_or_none()
            if call.callee_symbol_id
            else None
        )
        return {
            "name": call.callee_name,
            "raw": call.callee_raw,
            "line": call.line,
            "resolved_symbol_id": target.id if target else None,
            "resolved_qualified_name": target.qualified_name if target else "",
        }

    return {
        "symbol": {
            **_symbol_summary(symbol, file_row.path if file_row else ""),
            "project": project.name if project else "",
        },
        "calls": [callee_info(call) for call in outgoing],
        "callers": [
            {
                "symbol_id": call.caller_symbol_id,
                "qualified_name": call.caller_qualified_name,
                "line": call.line,
            }
            for call in incoming
        ],
    }


def maybe_index_project(db: Session, project: Project) -> dict:
    if not config.CODE_INDEX_ENABLED:
        return {"enabled": False, "reason": "DEVBRAIN_CODE_INDEX_ENABLED is disabled"}
    available, reason = language_available()
    if not available:
        return {"enabled": False, "reason": reason}
    return index_project(db, project)
