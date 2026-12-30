"""Journey data model: facts, rules, sources."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from manzoor_rules.conditions import Condition


class FactType(StrEnum):
    BOOL = "bool"
    STR = "str"
    NUMBER = "number"
    ENUM = "enum"


class Status(StrEnum):
    CONFIRMED = "CONFIRMED"
    CONDITIONAL = "CONDITIONAL"
    INAPPLICABLE = "INAPPLICABLE"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class Fact:
    name: str
    type: FactType
    question_hint: str
    blocking_weight: int
    allowed: tuple[str, ...] = ()

    def accepts(self, value: object) -> bool:
        if self.type is FactType.BOOL:
            return isinstance(value, bool)
        if self.type is FactType.NUMBER:
            return (
                isinstance(value, int | float)
                and not isinstance(value, bool)
                and math.isfinite(value)
            )
        if self.type is FactType.STR:
            return isinstance(value, str)
        return isinstance(value, str) and value in self.allowed

    def describe_mismatch(self, value: object) -> str:
        if self.type is FactType.ENUM and isinstance(value, str):
            return (
                f"value {value!r} is not allowed for enum fact {self.name!r} "
                f"(allowed: {', '.join(self.allowed)})"
            )
        return f"value {value!r} is not a valid {self.type} for fact {self.name!r}"


@dataclass(frozen=True)
class Source:
    title: str
    clause: str
    url: str
    retrieved_on: str


@dataclass(frozen=True)
class UnresolvedReason:
    """Why an UNRESOLVED rule is unresolved, for the CA. reading is OUR one-line reading of the
    clauses, never CBIC's words; every clause is quoted verbatim next to it."""

    clauses: tuple[str, ...]  # one or more; the rule's own source clause is among them
    reading: str


def join_clauses(clauses: tuple[str, ...]) -> str:
    """("Para 6A(i)", "Para 6A(iii)") -> "Para 6A(i), 6A(iii)": the word the first clause starts
    with is not repeated (a one-word first clause has no such word)."""
    first, *rest = clauses
    head, _, tail = first.partition(" ")
    if tail:
        rest = [c.removeprefix(head + " ") for c in rest]
    return ", ".join([first, *rest])


@dataclass(frozen=True)
class Rule:
    id: str
    description: str
    requirement_id: str
    when: Condition
    status: Status
    explanation_key: str
    source: Source
    reason: str | None = None  # optional, e.g. "not_stated_in_source" for UNRESOLVED
    preflight_priority: int | None = None  # our pre-flight display order, not a CBIC statement
    unresolved_reason: UnresolvedReason | None = None  # only on UNRESOLVED rules

    @property
    def clauses(self) -> tuple[str, ...]:
        """The clauses this rule rests on: its unresolved_reason's clauses, in their order, if it
        has one, else its source clause."""
        if self.unresolved_reason is None:
            return (self.source.clause,)
        return self.unresolved_reason.clauses


@dataclass(frozen=True)
class Journey:
    name: str
    facts: Mapping[str, Fact]
    rules: tuple[Rule, ...]

    @property
    def requirement_ids(self) -> tuple[str, ...]:
        """Requirement ids in order of first appearance in rules.yaml."""
        return tuple(dict.fromkeys(rule.requirement_id for rule in self.rules))

    @property
    def preflight_priorities(self) -> dict[str, int]:
        """Rule id -> preflight_priority, for the rules that carry one."""
        return {
            rule.id: rule.preflight_priority
            for rule in self.rules
            if rule.preflight_priority is not None
        }
