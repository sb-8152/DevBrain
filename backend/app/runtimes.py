"""Runtime profiles and optional external agent-runtime adapters.

A Runtime is the execution architecture: DevBrain's native stage engine, the
deterministic stub, or an external agent CLI.  Models are selected separately.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any

from . import config
from . import llm


class ExternalRuntimeError(RuntimeError):
    pass


@dataclass
class RuntimeProfile:
    key: str
    label: str
    type: str
    description: str
    available: bool
    unavailable_reason: str = ""
    supported_models: list[str] = field(default_factory=list)
    manages_model: bool = False
    capabilities: dict[str, Any] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "description": self.description,
            "available": self.available,
            "unavailable_reason": self.unavailable_reason,
            "supported_models": self.supported_models,
            "manages_model": self.manages_model,
            "capabilities": self.capabilities,
        }


def _claude_command() -> str:
    if config.CLAUDE_AGENT_COMMAND:
        return config.CLAUDE_AGENT_COMMAND
    if shutil.which("claude"):
        # Claude Code one-shot mode. The stage prompt is supplied on stdin.
        return "claude -p --output-format json"
    return ""


def _runtime_profiles() -> list[RuntimeProfile]:
    models = llm.available_model_profiles()
    model_keys = [p.key for p in models]
    native_available = bool(models) and not config.FORCE_STUB
    claude_command = _claude_command()
    claude_available = bool(claude_command) and not config.FORCE_STUB
    dsh_available = bool(config.DSH_RUNTIME_COMMAND) and not config.FORCE_STUB
    return [
        RuntimeProfile(
            key="stub",
            label="Stub (offline demo)",
            type="STUB",
            description="Deterministic offline runtime for the bundled demo scenario.",
            available=True,
            capabilities={"llm": False, "workspace_write": False, "demo_only": True},
        ),
        RuntimeProfile(
            key="native",
            label="Native Stage Engine",
            type="NATIVE",
            description="DevBrain's own staged agent loop with the model gateway.",
            available=native_available,
            unavailable_reason="" if native_available else "No available model provider",
            supported_models=model_keys,
            capabilities={"llm": True, "workspace_write": True, "structured_output": True},
        ),
        RuntimeProfile(
            key="deepseek-harness",
            label="DeepSeek Harness",
            type="DSH",
            description="Stage prompt is sent to a configured DSH command over stdin; JSON stdout is validated.",
            available=dsh_available,
            unavailable_reason=""
            if dsh_available
            else "Set DSH_RUNTIME_COMMAND to a command that reads the prompt from stdin and prints JSON",
            manages_model=True,
            capabilities={"llm": True, "external": True, "workspace_write": False},
        ),
        RuntimeProfile(
            key="claude-agent",
            label="Claude Agent",
            type="CLAUDE",
            description="Stage prompt is sent to Claude Code (or a configured command) over stdin; JSON stdout is validated.",
            available=claude_available,
            unavailable_reason=""
            if claude_available
            else "Claude Code CLI not found and CLAUDE_AGENT_COMMAND is not configured",
            manages_model=True,
            capabilities={"llm": True, "external": True, "workspace_write": False},
        ),
    ]


def runtime_profiles() -> list[RuntimeProfile]:
    return _runtime_profiles()


def get_runtime_profile(key: str | None) -> RuntimeProfile | None:
    if not key:
        return None
    return next((p for p in _runtime_profiles() if p.key == key), None)


def preferred_runtime_model() -> tuple[str, str | None]:
    native = get_runtime_profile("native")
    model_key = llm.preferred_model_key()
    if native and native.available and model_key:
        return "native", model_key
    return "stub", None


def is_runtime_available(key: str) -> tuple[bool, str]:
    profile = get_runtime_profile(key)
    if profile is None:
        return False, f"Unknown runtime: {key}"
    return profile.available, profile.unavailable_reason


def _normalize_external_output(stdout: str) -> tuple[str, dict[str, Any]]:
    """Unwrap common agent-CLI JSON envelopes and return (text, metadata)."""
    text = stdout.strip()
    try:
        payload = json.loads(text)
    except ValueError:
        return text, {}
    if isinstance(payload, dict):
        # Claude Code --output-format json style: {"type":"result","result":"..."}
        if isinstance(payload.get("result"), str):
            return payload["result"], payload
        # Generic wrappers.
        for key in ("text", "output", "content", "answer"):
            if isinstance(payload.get(key), str):
                return payload[key], payload
        # Otherwise it may already be the stage output object.
        return json.dumps(payload, ensure_ascii=False), payload
    if isinstance(payload, list):
        return json.dumps(payload, ensure_ascii=False), {"raw_list": payload}
    return text, {}


def run_external_runtime(
    runtime_key: str,
    prompt: str,
    *,
    model_key: str | None = None,
    timeout: float | None = None,
) -> tuple[str, dict[str, Any]]:
    """Run a configured external runtime and return its text plus metadata."""
    profile = get_runtime_profile(runtime_key)
    if profile is None:
        raise ExternalRuntimeError(f"Unknown runtime: {runtime_key}")
    if not profile.available:
        raise ExternalRuntimeError(
            f"Runtime {runtime_key} is not available: {profile.unavailable_reason}"
        )
    if runtime_key == "deepseek-harness":
        command = config.DSH_RUNTIME_COMMAND
    elif runtime_key == "claude-agent":
        command = _claude_command()
    else:
        raise ExternalRuntimeError(f"Runtime {runtime_key} does not use an external command")
    if not command:
        raise ExternalRuntimeError(f"Runtime {runtime_key} has no configured command")

    env = {
        "DEVBRAIN_STAGE": "stage",
        "DEVBRAIN_PYTHON": "",
    }
    # Inherit the environment but add a model hint for wrapper scripts.
    import os

    child_env = os.environ.copy()
    if model_key:
        child_env["DEVBRAIN_MODEL"] = model_key
    child_env["DEVBRAIN_EXTERNAL_RUNTIME"] = runtime_key
    try:
        completed = subprocess.run(
            command,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout or config.LLM_TIMEOUT,
            shell=True,
            env=child_env,
            cwd=str(config.BASE_DIR),
        )
    except subprocess.TimeoutExpired as exc:
        raise ExternalRuntimeError(f"Runtime timed out after {timeout or config.LLM_TIMEOUT}s") from exc
    except OSError as exc:
        raise ExternalRuntimeError(f"Could not start runtime: {exc}") from exc
    if completed.returncode != 0:
        raise ExternalRuntimeError(
            f"Runtime exited with code {completed.returncode}: {completed.stderr[:2000]}"
        )
    text, metadata = _normalize_external_output(completed.stdout)
    metadata = dict(metadata)
    metadata["_command"] = command
    return text, metadata
