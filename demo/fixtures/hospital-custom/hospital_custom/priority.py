"""Elderly-priority rule contributed by the custom application."""
from __future__ import annotations

from typing import Any

ELDERLY_AGE_THRESHOLD = 65


def elderly_priority_rule(patient: dict[str, Any]) -> tuple[bool, str]:
    age = patient.get("age")
    if isinstance(age, (int, float)) and age >= ELDERLY_AGE_THRESHOLD:
        return True, "老年患者优先"
    return False, ""


def register(register_rule) -> None:
    """Register this rule with the business extension point."""
    register_rule(elderly_priority_rule)
