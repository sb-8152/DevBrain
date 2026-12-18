"""The parallel review subgraph runs the three lanes concurrently and joins."""
from __future__ import annotations

import threading

from app import engine, llm
from app.review_graph import LANE_IDS, ReviewPrompts, invoke_review_graph


def _prompts(supervisor_state: dict) -> ReviewPrompts:
    def supervisor_builder(state: dict) -> tuple[str, str]:
        supervisor_state.update(state)
        return ("supervisor-system", "supervisor-user")

    return ReviewPrompts(
        lanes={
            lane_id: (f"{lane_id}-system", f"{lane_id}-user") for lane_id in LANE_IDS
        },
        supervisor=supervisor_builder,
    )


def test_review_lanes_run_in_parallel_and_supervisor_waits_for_all():
    barrier = threading.Barrier(3)
    calls: list[str] = []
    supervisor_state: dict = {}

    def runner(agent_id: str, system_prompt: str, user_prompt: str) -> dict:
        if agent_id in LANE_IDS:
            # A sequential graph would time out here and never collect all lanes.
            barrier.wait(timeout=3)
        calls.append(agent_id)
        return {
            "agent": agent_id,
            "status": "ok",
            "findings": [],
            "summary": f"{agent_id}-summary",
            "attempts": [],
            "usage": {},
            "duration_ms": 0,
        }

    results = invoke_review_graph(runner, _prompts(supervisor_state))
    assert set(calls) == {"logic", "security", "style", "supervisor"}
    assert supervisor_state["logic"]["summary"] == "logic-summary"
    assert supervisor_state["security"]["summary"] == "security-summary"
    assert supervisor_state["style"]["summary"] == "style-summary"
    assert results["supervisor"]["status"] == "ok"


def test_review_agent_call_retries_invalid_json_and_aggregates_usage(monkeypatch):
    responses = iter(
        [
            llm.LLMResult(
                text="not a JSON object",
                prompt_tokens=10,
                completion_tokens=2,
                total_tokens=12,
                token_source="api",
                model="test-model",
            ),
            llm.LLMResult(
                text=(
                    '{"findings":[{"project_name":"registration-service",'
                    '"rule":"MODEL_REVIEW","severity":"warning",'
                    '"message":"logic finding","file":"x.py","line":1}],'
                    '"summary":"logic summary"}'
                ),
                reasoning="first attempt failed",
                prompt_tokens=20,
                completion_tokens=8,
                total_tokens=28,
                token_source="api",
                model="test-model",
            ),
        ]
    )

    def fake_call_model(_model_key, _system_prompt, _user_prompt, *, request_json=True):
        return next(responses)

    monkeypatch.setattr(engine.llm, "call_model", fake_call_model)
    record = engine._review_agent_call(
        "logic",
        "logic-system",
        "logic-user",
        runtime_key="native",
        model_key="deepseek-chat",
        stub_output={},
    )
    assert record["status"] == "ok"
    assert record["findings"][0]["agent"] == "logic"
    assert record["findings"][0]["source"] == "MODEL"
    assert len(record["attempts"]) == 2
    assert record["attempts"][0]["error"]
    assert record["attempts"][1]["error"] == ""
    assert record["usage"]["prompt_tokens"] == 30
    assert record["usage"]["completion_tokens"] == 10
    assert record["usage"]["token_source"] == "api"


def test_a_failing_lane_is_isolated_and_the_supervisor_still_runs():
    supervisor_state: dict = {}
    calls: list[str] = []

    def runner(agent_id: str, system_prompt: str, user_prompt: str) -> dict:
        calls.append(agent_id)
        if agent_id == "security":
            raise RuntimeError("security agent unavailable")
        return {
            "agent": agent_id,
            "status": "ok",
            "findings": [],
            "summary": f"{agent_id}-summary",
            "attempts": [],
            "usage": {},
            "duration_ms": 0,
        }

    results = invoke_review_graph(runner, _prompts(supervisor_state))
    assert results["security"]["status"] == "failed"
    assert "security agent unavailable" in results["security"]["error"]
    assert supervisor_state["security"]["status"] == "failed"
    assert "supervisor" in calls
