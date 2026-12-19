"""Tests for the incremental Tree-sitter code index."""
from __future__ import annotations

import uuid
from pathlib import Path

from app import code_index
from app.db import SessionLocal
from app.models import (
    Application,
    CodeCall,
    CodeIndexFile,
    CodeSymbol,
    Project,
    Region,
)

DEV = {"X-User": "dev"}
DELIVERY = {"X-User": "delivery"}


def _make_project(tmp_path: Path, name: str) -> Project:
    with SessionLocal() as db:
        application = db.query(Application).filter(Application.type == "BUSINESS").first()
        assert application is not None
        project = Project(
            application_id=application.id,
            name=name,
            description="code index test",
            repo_path=tmp_path.as_posix(),
            remote_path=(tmp_path / "remote").as_posix(),
            default_branch="main",
            language="python",
            test_command="pytest -q",
        )
        db.add(project)
        db.commit()
        db.refresh(project)
        return project


def _write_sample_repo(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "calc.py").write_text(
        "def helper(x):\n"
        "    return x + 1\n"
        "\n"
        "def compute(x):\n"
        "    return helper(x) * 2\n"
        "\n"
        "class Service:\n"
        "    def run(self, x):\n"
        "        return compute(x)\n",
        encoding="utf-8",
    )
    web = tmp_path / "web"
    web.mkdir()
    (web / "app.js").write_text(
        "export function helper(x) { return x + 1; }\n"
        "const compute = (x) => helper(x) * 2;\n"
        "export function jsOnly() { return helper(1); }\n"
        "export class Service {\n"
        "  run(x) { return this.helper(x); }\n"
        "}\n",
        encoding="utf-8",
    )
    (web / "types.ts").write_text(
        "export function helper(x: number): number { return x + 1; }\n"
        "export class Service {\n"
        "  run(x: number): number { return helper(x); }\n"
        "}\n",
        encoding="utf-8",
    )


def test_code_index_extracts_symbols_and_call_edges(client, tmp_path):
    name = f"code-index-{uuid.uuid4().hex[:8]}"
    project = _make_project(tmp_path, name)
    _write_sample_repo(tmp_path)

    with SessionLocal() as db:
        project = db.query(Project).filter_by(id=project.id).one()
        stats = code_index.index_project(db, project, force=True)
        db.commit()
        assert stats["files_parsed"] == 4
        assert stats["symbols_created"] >= 8
        assert stats["calls_created"] >= 3

        files = {
            row.path: row
            for row in db.query(CodeIndexFile).filter_by(project_id=project.id).all()
        }
        calc_symbols = {
            symbol.qualified_name: symbol
            for symbol in db.query(CodeSymbol)
            .filter_by(file_id=files["pkg/calc.py"].id)
            .all()
        }
        assert {"helper", "compute", "Service", "Service.run"} <= set(calc_symbols)
        assert calc_symbols["Service.run"].kind == "method"

        compute_calls = (
            db.query(CodeCall)
            .filter_by(caller_symbol_id=calc_symbols["compute"].id)
            .all()
        )
        assert any(call.callee_name == "helper" for call in compute_calls)
        helper_call = next(call for call in compute_calls if call.callee_name == "helper")
        assert helper_call.callee_symbol_id == calc_symbols["helper"].id

        run_calls = (
            db.query(CodeCall)
            .filter_by(caller_symbol_id=calc_symbols["Service.run"].id)
            .all()
        )
        assert any(
            call.callee_name == "compute"
            and call.callee_symbol_id == calc_symbols["compute"].id
            for call in run_calls
        )
        all_names = {
            symbol.qualified_name
            for symbol in db.query(CodeSymbol).filter_by(project_id=project.id).all()
        }
        assert "jsOnly" in all_names
        assert "Service" in all_names


def test_code_index_is_incremental_and_removes_stale_files(client, tmp_path):
    name = f"code-index-{uuid.uuid4().hex[:8]}"
    project = _make_project(tmp_path, name)
    _write_sample_repo(tmp_path)

    with SessionLocal() as db:
        project = db.query(Project).filter_by(id=project.id).one()
        first = code_index.index_project(db, project, force=True)
        db.commit()
        assert first["files_parsed"] == 4

        calc = tmp_path / "pkg" / "calc.py"
        calc.write_text(
            "def helper(x):\n"
            "    return x + 1\n"
            "\n"
            "def extra(x):\n"
            "    return helper(x) * 3\n"
            "\n"
            "def compute(x):\n"
            "    return extra(x) * 2\n",
            encoding="utf-8",
        )
        (tmp_path / "web" / "app.js").unlink()

        second = code_index.index_project(db, project)
        db.commit()
        assert second["files_parsed"] == 1
        assert second["files_unchanged"] == 2
        assert second["files_removed"] == 1
        assert second["files_total"] == 3

        names = {
            symbol.qualified_name
            for symbol in db.query(CodeSymbol).filter_by(project_id=project.id).all()
        }
        assert "extra" in names
        assert "jsOnly" not in names
        assert "compute" in names

        call_rows = db.query(CodeCall).filter_by(project_id=project.id).all()
        assert any(call.callee_name == "extra" for call in call_rows)
        assert all(call.file_id for call in call_rows)


def test_code_index_api_and_permissions(client):
    status = client.get("/api/code-index/status", headers=DEV)
    assert status.status_code == 200, status.text
    payload = status.json()
    assert payload["engine"] == "tree-sitter"
    assert payload["files"] > 0
    assert payload["symbols"] > 0

    symbols = client.get(
        "/api/code-index/symbols",
        params={"q": "ExtensionRegistry register"},
        headers=DEV,
    )
    assert symbols.status_code == 200, symbols.text
    matches = symbols.json()
    assert matches
    assert any("ExtensionRegistry" in item["qualified_name"] for item in matches)
    graph = client.get(
        "/api/code-index/call-graph",
        params={"symbol_id": matches[0]["id"]},
        headers=DEV,
    )
    assert graph.status_code == 200, graph.text
    assert graph.json()["symbol"]["id"] == matches[0]["id"]

    assert client.get("/api/code-index/status", headers=DELIVERY).status_code == 403
    assert (
        client.get("/api/code-index/symbols", params={"q": "x"}, headers=DELIVERY).status_code
        == 403
    )
    assert (
        client.get(
            "/api/code-index/call-graph",
            params={"symbol_id": matches[0]["id"]},
            headers=DELIVERY,
        ).status_code
        == 403
    )


def test_code_index_can_be_disabled(client, monkeypatch, tmp_path):
    name = f"code-index-{uuid.uuid4().hex[:8]}"
    _make_project(tmp_path, name)
    monkeypatch.setattr(code_index.config, "CODE_INDEX_ENABLED", False)
    with SessionLocal() as db:
        region = db.query(Region).first()
        assert region is not None
        status = code_index.status(db, region.id)
        assert status["enabled"] is False
        project = db.query(Project).filter_by(name=name).one()
        stats = code_index.index_project(db, project)
    assert stats["enabled"] is False
    assert stats["files_parsed"] == 0
