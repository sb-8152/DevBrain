"""Failure classification and the bounded auto-fix attempt loop."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .sandbox import SandboxResult


@dataclass
class FailureInfo:
    category: str
    summary: str
    repairable: bool


_FAILURE_PATTERNS: list[tuple[str, str, bool, re.Pattern[str]]] = [
    (
        "SANDBOX",
        "sandbox",
        False,
        re.compile(
            r"cannot connect to the docker daemon|docker sandbox|sandbox image|"
            r"no space left on device",
            re.IGNORECASE,
        ),
    ),
    (
        "PERMISSION",
        "permission",
        False,
        re.compile(r"permission denied|EACCES|EPERM|access is denied", re.IGNORECASE),
    ),
    (
        "DEPENDENCY",
        "dependency",
        False,
        re.compile(
            r"cannot find module|no module named ['\"]?(requests|pytest|numpy|express|react)|"
            r"npm ERR! code E404|ERR_MODULE_NOT_FOUND|command not found",
            re.IGNORECASE,
        ),
    ),
    (
        "SYNTAX",
        "syntax",
        True,
        re.compile(
            r"SyntaxError|IndentationError|TabError|unexpected token|parse error|"
            r"unexpected end of input",
            re.IGNORECASE,
        ),
    ),
    (
        "IMPORT",
        "import",
        True,
        re.compile(r"ModuleNotFoundError|ImportError|Cannot find module|ERR_MODULE_NOT_FOUND", re.IGNORECASE),
    ),
    (
        "TIMEOUT",
        "timeout",
        True,
        re.compile(r"timed out|timeout|ETIMEDOUT", re.IGNORECASE),
    ),
    (
        "TEST_FAILURE",
        "test_failure",
        True,
        re.compile(
            r"AssertionError|FAILED\s+\S+|not ok\s+\d+|tests? failed|"
            r"test failed|expect\(.*\)\.to",
            re.IGNORECASE,
        ),
    ),
    (
        "BUILD",
        "build",
        True,
        re.compile(
            r"build failed|compilation failed|typeerror|referenceerror|"
            r"cannot find name|npm ERR!|error TS\d+",
            re.IGNORECASE,
        ),
    ),
]


def classify_failure(result: SandboxResult) -> FailureInfo:
    if result.status == "PASSED":
        return FailureInfo("PASSED", "", False)
    if result.infrastructure_error:
        reason = (result.stderr or result.stdout or "sandbox infrastructure error").strip()
        return FailureInfo("SANDBOX", reason.splitlines()[-1][:500], False)
    combined = f"{result.stderr or ''}\n{result.stdout or ''}".strip()
    for category, summary, repairable, pattern in _FAILURE_PATTERNS:
        if pattern.search(combined):
            return FailureInfo(category, summary, repairable)
    # A failing test command with no recognizable signature is still worth one
    # bounded model attempt; the loop limit prevents runaway retries.
    lines = [line.strip() for line in combined.splitlines() if line.strip()]
    summary = (lines[-1] if lines else "unknown failure")[:500]
    return FailureInfo("UNKNOWN", summary, True)


def _empty_attempt(number: int, failure: FailureInfo) -> dict:
    return {
        "attempt": number,
        "failure_class": failure.category,
        "failure_summary": failure.summary,
        "changed": False,
        "summary": "",
        "edits": [],
        "tokens": {},
        "duration_ms": 0,
        "model_duration_ms": 0,
        "test_duration_ms": 0,
        "test_status": "SKIPPED",
        "error": "",
    }


def run_autofix(
    initial: SandboxResult,
    *,
    rerun: Callable[[], SandboxResult],
    repair: Callable[[int, FailureInfo, list[dict]], dict],
    max_attempts: int = 3,
) -> tuple[SandboxResult, list[dict]]:
    """Run up to max_attempts repair/test rounds.

    The repair callback applies edits to the working tree and returns metrics.
    Each attempt records the model's token/time data and the rerun result.
    """
    max_attempts = max(1, min(3, max_attempts))
    current = initial
    initial_mode = initial.mode
    attempts: list[dict] = []
    if current.status == "PASSED":
        return current, attempts
    for number in range(1, max_attempts + 1):
        failure = classify_failure(current)
        if not failure.repairable:
            break
        record = _empty_attempt(number, failure)
        try:
            repair_meta = repair(number, failure, attempts) or {}
        except Exception as exc:  # a failed repair must not fail the stage
            record["error"] = str(exc)[:2000]
            attempts.append(record)
            break
        record.update(
            {
                "changed": bool(repair_meta.get("changed")),
                "summary": str(repair_meta.get("summary") or ""),
                "edits": repair_meta.get("edits") or [],
                "tokens": repair_meta.get("tokens") or {},
                "duration_ms": int(repair_meta.get("duration_ms") or 0),
                "model_duration_ms": int(repair_meta.get("model_duration_ms") or 0),
                "error": str(repair_meta.get("error") or ""),
            }
        )
        if not record["changed"]:
            attempts.append(record)
            break
        try:
            current = rerun()
        except Exception as exc:
            record["error"] = str(exc)[:2000]
            attempts.append(record)
            break
        record.update(
            {
                "test_status": current.status,
                "test_duration_ms": int(current.duration_ms or 0),
                "duration_ms": int(record["duration_ms"]) + int(current.duration_ms or 0),
            }
        )
        if current.mode != initial_mode:
            record["error"] = (
                f"sandbox mode changed from {initial_mode} to {current.mode}; "
                "stopping auto-fix"
            )
            attempts.append(record)
            break
        attempts.append(record)
        if current.status == "PASSED":
            break
    return current, attempts
