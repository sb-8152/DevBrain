"""Failure classification and bounded auto-fix loop tests."""
from __future__ import annotations

from pathlib import Path

from app import autofix, config, engine
from app.db import SessionLocal
from app.models import Project, RequirementFeature
from app.sandbox import SandboxResult


def _result(
    status: str,
    *,
    stderr: str = "",
    stdout: str = "",
    mode: str = "docker",
    infrastructure_error: bool = False,
) -> SandboxResult:
    return SandboxResult(
        project_name="demo",
        command="pytest -q",
        status=status,
        exit_code=None if status == "FAILED" else 0,
        duration_ms=12,
        stdout=stdout,
        stderr=stderr,
        mode=mode,
        infrastructure_error=infrastructure_error,
    )


def test_failure_classification():
    assert autofix.classify_failure(_result("PASSED")).category == "PASSED"
    assert (
        autofix.classify_failure(_result("FAILED", stderr="SyntaxError: invalid syntax")).category
        == "SYNTAX"
    )
    assert (
        autofix.classify_failure(
            _result("FAILED", stderr="FAILED tests/test_x.py::test_x - AssertionError")
        ).category
        == "TEST_FAILURE"
    )
    permission = autofix.classify_failure(
        _result("FAILED", stderr="Permission denied: /workspace")
    )
    assert permission.category == "PERMISSION"
    assert permission.repairable is False


def test_repair_loop_records_tokens_and_time_and_stops_on_success():
    initial = _result("FAILED", stderr="FAILED tests/test_x.py - AssertionError")
    reruns = iter(
        [
            _result("FAILED", stderr="FAILED tests/test_x.py - AssertionError"),
            _result("PASSED", stdout="1 passed"),
        ]
    )
    repairs: list[int] = []

    def repair(number, failure, previous):
        repairs.append(number)
        return {
            "changed": True,
            "summary": f"fix {number}",
            "edits": [{"path": "x.py", "chars": 10}],
            "tokens": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            "duration_ms": 25,
        }

    final, attempts = autofix.run_autofix(
        initial,
        rerun=lambda: next(reruns),
        repair=repair,
        max_attempts=3,
    )
    assert final.status == "PASSED"
    assert len(attempts) == 2
    assert repairs == [1, 2]
    assert attempts[0]["tokens"]["total_tokens"] == 15
    assert attempts[0]["test_status"] == "FAILED"
    assert attempts[1]["test_status"] == "PASSED"
    assert attempts[1]["duration_ms"] == 25 + 12
    assert attempts[1]["failure_class"] == "TEST_FAILURE"


def test_repair_loop_caps_at_three_attempts():
    initial = _result("FAILED", stderr="FAILED tests/test_x.py - AssertionError")
    calls = []

    def repair(number, failure, previous):
        calls.append(number)
        return {
            "changed": True,
            "tokens": {"total_tokens": 1},
            "duration_ms": 1,
        }

    final, attempts = autofix.run_autofix(
        initial,
        rerun=lambda: initial,
        repair=repair,
        max_attempts=9,
    )
    assert final.status == "FAILED"
    assert len(attempts) == 3
    assert calls == [1, 2, 3]


def test_nonrepairable_failure_skips_repair():
    initial = _result("FAILED", stderr="Permission denied")
    called = []
    final, attempts = autofix.run_autofix(
        initial,
        rerun=lambda: initial,
        repair=lambda *args: called.append(args) or {"changed": True},
        max_attempts=3,
    )
    assert final is initial
    assert attempts == []
    assert called == []


def test_no_edit_progress_stops_the_loop():
    initial = _result("FAILED", stderr="FAILED tests/test_x.py - AssertionError")
    reruns = []
    final, attempts = autofix.run_autofix(
        initial,
        rerun=lambda: reruns.append(1) or initial,
        repair=lambda number, failure, previous: {"changed": False},
        max_attempts=3,
    )
    assert final is initial
    assert reruns == []
    assert len(attempts) == 1
    assert attempts[0]["changed"] is False


class _FakeRun:
    runtime_key = "native"
    model_key = "fake-model"
    prompt_tokens = 0
    completion_tokens = 0
    reasoning_tokens = 0
    total_tokens = 0
    token_source = "api"


def test_engine_autofix_applies_edits_and_records_attempt(client, monkeypatch):
    monkeypatch.setattr(config, "FORCE_STUB", False)
    monkeypatch.setattr(config, "AUTOFIX_ENABLED", True)
    with SessionLocal() as db:
        seeded_project = db.query(Project).filter_by(name="registration-service").one()
        target = Path(seeded_project.repo_path) / "registration_service" / "service.py"
        original_content = target.read_text(encoding="utf-8")
    reruns = iter(
        [
            _result("PASSED", stdout="1 passed"),
        ]
    )

    def fake_sandbox_tests(db, run, project, *, attempt=None):
        return next(reruns)

    def fake_agent_step(db, run, **kwargs):
        run.prompt_tokens += 100
        run.completion_tokens += 20
        run.reasoning_tokens += 5
        run.total_tokens += 120
        data = {
            "summary": "added a guard",
            "edits": [
                {
                    "path": "registration_service/service.py",
                    "content": "# autofix test marker\n" + original_content,
                }
            ],
        }
        validator = kwargs.get("validator")
        return validator(data) if validator else data

    with SessionLocal() as db:
        project = db.query(Project).filter_by(name="registration-service").one()
        feature = db.query(RequirementFeature).filter_by(code="RH-1001").one()
        initial = _result(
            "FAILED",
            stderr="FAILED tests/test_service.py::test_priority - AssertionError",
        )
        monkeypatch.setattr(engine, "_run_sandbox_tests", fake_sandbox_tests)
        monkeypatch.setattr(engine, "_run_agent_step", fake_agent_step)
        final, meta = engine._apply_autofix(
            db,
            _FakeRun(),
            feature,
            project,
            {"project_name": project.name},
            initial,
        )
    assert final.status == "PASSED"
    assert meta["effective"] is True
    assert meta["failure_class"] == "TEST_FAILURE"
    assert len(meta["attempts"]) == 1
    attempt = meta["attempts"][0]
    assert attempt["tokens"]["total_tokens"] == 120
    assert attempt["test_status"] == "PASSED"
    assert attempt["duration_ms"] >= 0
    assert "# autofix test marker" in target.read_text(encoding="utf-8")


def test_sandbox_mode_change_stops_repairs():
    initial = _result("FAILED", stderr="FAILED tests/test_x.py - AssertionError")
    local = _result("FAILED", stderr="FAILED tests/test_x.py - AssertionError", mode="local")
    final, attempts = autofix.run_autofix(
        initial,
        rerun=lambda: local,
        repair=lambda number, failure, previous: {"changed": True, "tokens": {"total_tokens": 2}},
        max_attempts=3,
    )
    assert final.mode == "local"
    assert len(attempts) == 1
    assert "mode changed" in attempts[0]["error"]
