"""Platform-level extension primitives for the demo product tree."""
from __future__ import annotations

from typing import Any, Callable

Extension = Callable[[dict[str, Any]], Any]


class ExtensionRegistry:
    """A tiny, dependency-free registry used to demonstrate extension points."""

    def __init__(self) -> None:
        self._rules: dict[str, list[Extension]] = {}

    def register(self, key: str, rule: Extension) -> None:
        self._rules.setdefault(key, []).append(rule)

    def clear(self, key: str | None = None) -> None:
        if key is None:
            self._rules.clear()
        else:
            self._rules.pop(key, None)

    def apply(self, key: str, data: dict[str, Any]) -> list[Any]:
        return [rule(data) for rule in self._rules.get(key, [])]
