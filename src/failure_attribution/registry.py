from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from .schema import Category, Finding, Trace


class Rule(Protocol):
    id: str
    category: Category

    def check(self, trace: Trace) -> list[Finding]: ...


class RuleRegistry:
    def __init__(self, rules: Iterable[Rule] = ()) -> None:
        self._rules: dict[str, Rule] = {}
        for rule in rules:
            self.register(rule)

    def register(self, rule: Rule) -> None:
        if rule.id in self._rules:
            raise ValueError(f"duplicate rule id: {rule.id!r}")
        self._rules[rule.id] = rule

    @property
    def rules(self) -> tuple[Rule, ...]:
        return tuple(self._rules.values())

    def run(self, trace: Trace) -> list[Finding]:
        return [finding for rule in self._rules.values() for finding in rule.check(trace)]
