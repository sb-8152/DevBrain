"""Generic extension registry for registration features."""
from __future__ import annotations

from typing import Any, Callable

Rule = Callable[[dict[str, Any]], Any]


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
