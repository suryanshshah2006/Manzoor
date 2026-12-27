"""Condition trees (all / any / not / eq / in / gte / lte / known) and their evaluation."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from manzoor_rules.logic import Tri, tri, tri_and, tri_not, tri_or

FactValue = bool | str | int | float

_NO_FACTS: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Eq:
    fact: str
    value: FactValue


@dataclass(frozen=True)
class In:
    fact: str
    values: tuple[FactValue, ...]


@dataclass(frozen=True)
class Gte:
    fact: str
    value: int | float


@dataclass(frozen=True)
class Lte:
    fact: str
    value: int | float


@dataclass(frozen=True)
class Known:
    fact: str


@dataclass(frozen=True)
class All:
    items: tuple[Condition, ...]


@dataclass(frozen=True)
class AnyOf:
    items: tuple[Condition, ...]


@dataclass(frozen=True)
class Not:
    item: Condition


Leaf = Eq | In | Gte | Lte | Known
Condition = Leaf | All | AnyOf | Not


def parse_condition(node: Mapping[str, Any]) -> Condition:
    """Build a condition from a schema-validated node (exactly one operator key)."""
    ((op, arg),) = node.items()
    if op == "all":
        return All(tuple(parse_condition(child) for child in arg))
    if op == "any":
        return AnyOf(tuple(parse_condition(child) for child in arg))
    if op == "not":
        return Not(parse_condition(arg))
    if op == "eq":
        return Eq(arg["fact"], arg["value"])
    if op == "in":
        return In(arg["fact"], tuple(arg["values"]))
    if op == "gte":
        return Gte(arg["fact"], arg["value"])
    if op == "lte":
        return Lte(arg["fact"], arg["value"])
    return Known(arg["fact"])


def leaves(cond: Condition) -> Iterator[Leaf]:
    """Every leaf in the tree, left to right."""
    if isinstance(cond, All | AnyOf):
        for child in cond.items:
            yield from leaves(child)
    elif isinstance(cond, Not):
        yield from leaves(cond.item)
    else:
        yield cond


def evaluate_condition(
    cond: Condition, facts: Mapping[str, FactValue]
) -> tuple[Tri, frozenset[str]]:
    """Return the Kleene value and, if UNKNOWN, the missing facts that could change it.

    Only facts under sub-conditions that are themselves UNKNOWN are reported: a missing fact
    inside an already-TRUE `any` (or an already-FALSE `all`) cannot change the result.
    """
    if isinstance(cond, Known):
        return tri(cond.fact in facts), _NO_FACTS
    if isinstance(cond, All | AnyOf):
        results = [evaluate_condition(child, facts) for child in cond.items]
        combine = tri_and if isinstance(cond, All) else tri_or
        value = combine(v for v, _ in results)
        if value is not Tri.UNKNOWN:
            return value, _NO_FACTS
        return value, frozenset().union(*(m for v, m in results if v is Tri.UNKNOWN))
    if isinstance(cond, Not):
        value, missing = evaluate_condition(cond.item, facts)
        return tri_not(value), missing
    if cond.fact not in facts:
        return Tri.UNKNOWN, frozenset({cond.fact})
    return tri(_compare(cond, facts[cond.fact])), _NO_FACTS


def _compare(cond: Eq | In | Gte | Lte, actual: FactValue) -> bool:
    if isinstance(cond, Eq):
        return actual == cond.value
    if isinstance(cond, In):
        return actual in cond.values
    if isinstance(cond, Gte):
        return actual >= cond.value  # type: ignore[operator]  # load ensures number fact
    return actual <= cond.value  # type: ignore[operator]
