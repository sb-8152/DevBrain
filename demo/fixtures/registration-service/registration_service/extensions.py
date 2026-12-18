"""Generic extension registry plus the registration.priority_rule extension point."""
from __future__ import annotations

from typing import Any, Callable

PRIORITY_RULE_EXTENSION = "registration.priority_rule"

Rule = Callable[[dict[str, Any]], Any]
PriorityRule = Callable[[dict[str, Any]], tuple[bool, str]]


class ExtensionRegistry:
    def __init__(self) -> None:
        self._rules: dict[str, list[Rule]] = {}

    def register(self, key: str, rule: Rule) -> None:
        self._rules.setdefault(key, []).append(rule)

    def clear(self, key: str | None = None) -> None:
        if key is None:
            self._rules.clear()
        else:
            self._rules.pop(key, None)

    def apply(self, key: str, data: dict[str, Any]) -> list[Any]:
        return [rule(data) for rule in self._rules.get(key, [])]


registry = ExtensionRegistry()


def register_priority_rule(rule: PriorityRule) -> None:
    """Register a priority rule with the business extension point."""
    registry.register(PRIORITY_RULE_EXTENSION, rule)


def clear_priority_rules() -> None:
    registry.clear(PRIORITY_RULE_EXTENSION)


def evaluate_priority(patient: dict[str, Any]) -> tuple[bool, str]:
    """Return (is_priority, reason) from the first matching priority rule."""
    for result in registry.apply(PRIORITY_RULE_EXTENSION, patient):
        if not isinstance(result, tuple) or len(result) != 2:
            continue
        is_priority, reason = result
        if is_priority:
            return True, str(reason or "优先")
    return False, ""
