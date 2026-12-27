import pytest

from manzoor_rules.conditions import (
    All,
    AnyOf,
    Eq,
    Gte,
    In,
    Known,
    Lte,
    Not,
    evaluate_condition,
    leaves,
    parse_condition,
)
from manzoor_rules.logic import Tri


@pytest.mark.parametrize(
    ("cond", "facts", "expected"),
    [
        (Eq("x", "a"), {"x": "a"}, Tri.TRUE),
        (Eq("x", "a"), {"x": "b"}, Tri.FALSE),
        (In("x", ("a", "b")), {"x": "b"}, Tri.TRUE),
        (In("x", ("a", "b")), {"x": "c"}, Tri.FALSE),
        (Gte("x", 10), {"x": 10}, Tri.TRUE),
        (Gte("x", 10), {"x": 9.5}, Tri.FALSE),
        (Lte("x", 10), {"x": 10}, Tri.TRUE),
        (Lte("x", 10), {"x": 11}, Tri.FALSE),
        (Known("x"), {"x": False}, Tri.TRUE),
        (Known("x"), {}, Tri.FALSE),
    ],
)
def test_leaf_on_known_fact(cond, facts, expected) -> None:
    assert evaluate_condition(cond, facts) == (expected, frozenset())


@pytest.mark.parametrize("cond", [Eq("x", 1), In("x", (1,)), Gte("x", 1), Lte("x", 1)])
def test_comparison_on_unknown_fact_is_unknown(cond) -> None:
    assert evaluate_condition(cond, {}) == (Tri.UNKNOWN, frozenset({"x"}))


def test_false_is_not_unknown() -> None:
    assert evaluate_condition(Eq("x", True), {"x": False})[0] is Tri.FALSE


def test_missing_facts_only_from_unknown_branches() -> None:
    # all(a, any(b, c)) with b TRUE: c is missing but cannot change anything.
    cond = All((Eq("a", True), AnyOf((Eq("b", True), Eq("c", True)))))
    assert evaluate_condition(cond, {"b": True}) == (Tri.UNKNOWN, frozenset({"a"}))


def test_parse_every_operator_and_leaves_order() -> None:
    node = {
        "all": [
            {"eq": {"fact": "a", "value": 1}},
            {"any": [{"in": {"fact": "b", "values": [1, 2]}}, {"known": {"fact": "c"}}]},
            {"not": {"gte": {"fact": "d", "value": 3}}},
            {"lte": {"fact": "e", "value": 4}},
        ]
    }
    cond = parse_condition(node)
    assert cond == All(
        (
            Eq("a", 1),
            AnyOf((In("b", (1, 2)), Known("c"))),
            Not(Gte("d", 3)),
            Lte("e", 4),
        )
    )
    assert [leaf.fact for leaf in leaves(cond)] == ["a", "b", "c", "d", "e"]
