"""Sandbox degradation and Docker-command tests (no real Docker required)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import config, gitops, sandbox
from app.db import SessionLocal
from app.models import Project


def _project(db, name: str = "registration-service") -> Project:
    project = db.query(Project).filter_by(name=name).one()
    return project


def test_build_docker_command_has_isolation_flags(tmp_path):
    command = sandbox.build_docker_command(
        image="python:3.12-slim",
        workspace=tmp_path,
        build_command="python -m compileall -q .",
        test_command="pytest -q",
    )
    assert command[:3] == ["docker", "run", "--rm"]
    assert "--network" in command and command[command.index("--network") + 1] == "none"
    assert "--cap-drop" in command and command[command.index("--cap-drop") + 1] == "ALL"
    assert "--security-opt" in command
    assert "--memory" in command
    assert command[-3:] == ["sh", "-lc", "python -m compileall -q . && pytest -q"]


def test_stub_uses_existing_local_runner(client):
    with SessionLocal() as db:
        project = _project(db)
        result = sandbox.run_project_tests(project, "stub")
    assert result.mode == "local"
    assert result.degraded is False
    assert result.status == "PASSED"
    assert "offline stub" in result.reason


def test_native_without_docker_degrades_explicitly(client, monkeypatch):
    monkeypatch.setattr(config, "FORCE_STUB", False)
    monkeypatch.setattr(config, "SANDBOX_MODE", "auto")
    monkeypatch.setattr(sandbox, "docker_available", lambda: (False, "Docker daemon not found"))
    with SessionLocal() as db:
        project = _project(db)
        result = sandbox.run_project_tests(project, "native")
    assert result.mode == "local"
    assert result.degraded is True
    assert "Docker" in result.reason
    assert result.status == "PASSED"


def test_docker_runner_uses_generated_isolated_command(client, monkeypatch):
    calls: list[list[str]] = []

    def fake_run(args, **kwargs):
        calls.append(list(args))
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(sandbox, "docker_available", lambda: (True, "test-daemon"))
    monkeypatch.setattr(sandbox.subprocess, "run", fake_run)
    with SessionLocal() as db:
        project = _project(db)
        result = sandbox.DockerSandboxRunner().run(project)
    assert result.mode == "docker"
    assert result.status == "PASSED"
    assert result.degraded is False
    assert calls
    docker_run = next(call for call in calls if "run" in call)
    assert "--network" in docker_run
    assert docker_run[docker_run.index("--network") + 1] == "none"
    assert "sh" in docker_run
    assert "-lc" in docker_run


def test_missing_docker_image_is_marked_infrastructure_error(client, monkeypatch):
    def fake_run(args, **kwargs):
        if "image" in args:
            return SimpleNamespace(returncode=1, stdout="", stderr="image not found")
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(sandbox, "docker_available", lambda: (True, "test-daemon"))
    monkeypatch.setattr(sandbox.subprocess, "run", fake_run)
    with SessionLocal() as db:
        project = _project(db)
        result = sandbox.DockerSandboxRunner().run(project)
    assert result.infrastructure_error is True
    assert result.degraded is True
    assert "not available" in result.stderr


def test_sandbox_status_endpoint_and_permissions(client):
    response = client.get("/api/sandbox/status", headers={"X-User": "dev"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] in {"auto", "docker", "local", "off", "disabled"}
    assert "docker_available" in payload
    assert client.get("/api/sandbox/status", headers={"X-User": "delivery"}).status_code == 403


def test_overlay_edits_work_on_dirty_working_tree(tmp_path):
    first = gitops.apply_edits_overlay(tmp_path, [("pkg/a.py", "one\n")])
    second = gitops.apply_edits_overlay(
        tmp_path, [("pkg/a.py", "two\n"), ("pkg/b.py", "new\n")]
    )
    assert first == ["pkg/a.py"]
    assert second == ["pkg/a.py", "pkg/b.py"]
    assert (tmp_path / "pkg" / "a.py").read_text(encoding="utf-8") == "two\n"
    assert (tmp_path / "pkg" / "b.py").read_text(encoding="utf-8") == "new\n"
    with pytest.raises(gitops.GitError):
        gitops.apply_edits_overlay(tmp_path, [("../escape.py", "bad")])
