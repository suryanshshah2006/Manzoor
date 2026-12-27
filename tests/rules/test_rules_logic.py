"""Every Kleene case, both on raw Tri values and through real condition trees."""

import pytest

from manzoor_rules.conditions import All, AnyOf, Eq, Not, evaluate_condition
from manzoor_rules.logic import Tri, tri, tri_and, tri_not, tri_or

T, F, U = Tri.TRUE, Tri.FALSE, Tri.UNKNOWN

AND_TABLE = [
    (T, T, T), (T, F, F), (T, U, U),
    (F, T, F), (F, F, F), (F, U, F),
    (U, T, U), (U, F, F), (U, U, U),
]  # fmt: skip
OR_TABLE = [
    (T, T, T), (T, F, T), (T, U, T),
    (F, T, T), (F, F, F), (F, U, U),
    (U, T, T), (U, F, U), (U, U, U),
]  # fmt: skip
NOT_TABLE = [(T, F), (F, T), (U, U)]


def facts_for(**values: Tri) -> dict[str, bool]:
    """TRUE -> True, FALSE -> False, UNKNOWN -> key left out."""
    return {name: v is T for name, v in values.items() if v is not U}


@pytest.mark.parametrize(("p", "q", "expected"), AND_TABLE)
def test_and(p: Tri, q: Tri, expected: Tri) -> None:
    assert tri_and([p, q]) is expected
    value, missing = evaluate_condition(All((Eq("p", True), Eq("q", True))), facts_for(p=p, q=q))
    assert value is expected
    expected_missing = {n for n, v in (("p", p), ("q", q)) if v is U} if expected is U else set()
    assert missing == expected_missing


@pytest.mark.parametrize(("p", "q", "expected"), OR_TABLE)
def test_or(p: Tri, q: Tri, expected: Tri) -> None:
    assert tri_or([p, q]) is expected
    value, missing = evaluate_condition(AnyOf((Eq("p", True), Eq("q", True))), facts_for(p=p, q=q))
    assert value is expected
    expected_missing = {n for n, v in (("p", p), ("q", q)) if v is U} if expected is U else set()
    assert missing == expected_missing


@pytest.mark.parametrize(("p", "expected"), NOT_TABLE)
def test_not(p: Tri, expected: Tri) -> None:
    assert tri_not(p) is expected
    value, missing = evaluate_condition(Not(Eq("p", True)), facts_for(p=p))
    assert value is expected
    assert missing == ({"p"} if p is U else set())


def test_empty_all_is_true_and_empty_any_is_false() -> None:
    assert tri_and([]) is T
    assert tri_or([]) is F


def test_tri_from_bool() -> None:
    assert tri(True) is T
    assert tri(False) is F
