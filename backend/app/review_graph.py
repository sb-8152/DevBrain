"""LangGraph fan-out/fan-in orchestration for parallel code review.

The seven-stage Stage Engine still owns the lifecycle and human approval of
the CODE_REVIEW stage. This module only orchestrates the agents inside that
stage: Reviewer (logic), Security and Style run in parallel, then Supervisor
merges and arbitrates their findings.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

AGENT_IDS = ("logic", "security", "style", "supervisor")
LANE_IDS = ("logic", "security", "style")
AGENT_TITLES = {
    "logic": "Reviewer（逻辑）",
    "security": "Security（安全）",
    "style": "Style（规范）",
    "supervisor": "Supervisor",
}

# A runner is called in a worker thread. It must not touch the SQLAlchemy
# Session; it returns one structured call record for the engine to persist.
AgentRunner = Callable[[str, str, str], dict[str, Any]]
SupervisorPromptBuilder = Callable[[dict[str, Any]], tuple[str, str]]


@dataclass(frozen=True)
class ReviewPrompts:
    lanes: dict[str, tuple[str, str]]
    supervisor: SupervisorPromptBuilder


class ReviewState(TypedDict, total=False):
    logic: dict[str, Any]
    security: dict[str, Any]
    style: dict[str, Any]
    supervisor: dict[str, Any]


def _failed_record(agent_id: str, error: str) -> dict[str, Any]:
    return {
        "agent": agent_id,
        "title": AGENT_TITLES.get(agent_id, agent_id),
        "status": "failed",
        "error": error,
        "system_prompt": "",
        "attempts": [],
        "findings": [],
        "summary": "",
        "usage": {},
        "duration_ms": 0,
    }


async def _call_runner(
    runner: AgentRunner,
    agent_id: str,
    system_prompt: str,
    user_prompt: str,
) -> dict[str, Any]:
    try:
        record = await asyncio.to_thread(runner, agent_id, system_prompt, user_prompt)
    except Exception as exc:  # keep the other review lanes alive
        return _failed_record(agent_id, str(exc))
    if not isinstance(record, dict):
        return _failed_record(agent_id, "review agent did not return a structured call record")
    record.setdefault("agent", agent_id)
    record.setdefault("title", AGENT_TITLES.get(agent_id, agent_id))
    record.setdefault("status", "ok")
    record.setdefault("error", "")
    record.setdefault("system_prompt", system_prompt)
    record.setdefault("attempts", [])
    record.setdefault("findings", [])
    record.setdefault("summary", "")
    record.setdefault("usage", {})
    record.setdefault("duration_ms", 0)
    return record


def build_review_graph(runner: AgentRunner, prompts: ReviewPrompts):
    """Compile the parallel review subgraph.

    All three reviewer nodes fan out from START and are executed in the same
    LangGraph superstep (with asyncio.to_thread around the blocking model
    call). The explicit list edge makes Supervisor wait for all three lanes.
    """

    async def logic_node(state: ReviewState) -> dict[str, Any]:
        system_prompt, user_prompt = prompts.lanes["logic"]
        return {"logic": await _call_runner(runner, "logic", system_prompt, user_prompt)}

    async def security_node(state: ReviewState) -> dict[str, Any]:
        system_prompt, user_prompt = prompts.lanes["security"]
        return {
            "security": await _call_runner(runner, "security", system_prompt, user_prompt)
        }

    async def style_node(state: ReviewState) -> dict[str, Any]:
        system_prompt, user_prompt = prompts.lanes["style"]
        return {"style": await _call_runner(runner, "style", system_prompt, user_prompt)}

    async def supervisor_node(state: ReviewState) -> dict[str, Any]:
        try:
            system_prompt, user_prompt = prompts.supervisor(state)
        except Exception as exc:
            return {"supervisor": _failed_record("supervisor", str(exc))}
        return {
            "supervisor": await _call_runner(
                runner, "supervisor", system_prompt, user_prompt
            )
        }

    graph = StateGraph(ReviewState)
    graph.add_node("logic", logic_node)
    graph.add_node("security", security_node)
    graph.add_node("style", style_node)
    graph.add_node("supervisor", supervisor_node)
    graph.add_edge(START, "logic")
    graph.add_edge(START, "security")
    graph.add_edge(START, "style")
    graph.add_edge(list(LANE_IDS), "supervisor")
    graph.add_edge("supervisor", END)
    return graph.compile()


def invoke_review_graph(runner: AgentRunner, prompts: ReviewPrompts) -> dict[str, Any]:
    """Run the compiled graph from synchronous stage-engine code."""

    graph = build_review_graph(runner, prompts)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(graph.ainvoke({}))
    # Defensive path if a caller ever invokes the stage from inside an event loop.
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, graph.ainvoke({})).result()
