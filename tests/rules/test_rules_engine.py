"""evaluate(): NeedsInfo, Decision, Conflict, no_rule_matched, fact validation, determinism."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from rules_helpers import TOY_DIR, eq, fact, rule, write_journey

from manzoor_rules import (
    NO_RULE_MATCHED,
    Conflict,
    Decision,
    InvalidFactsError,
    NeedsInfo,
    Status,
    Tri,
    evaluate,
    load_journey,
)


@pytest.fixture(scope="module")
def toy():
    return load_journey(TOY_DIR)


def test_needs_info_ordered_by_weight_desc(toy) -> None:
    result = evaluate({}, toy)
    assert isinstance(result, NeedsInfo)
    assert [f.name for f in result.missing_facts] == ["monthly_sales", "has_shop", "city_tier"]
    assert result.next_fact.name == "monthly_sales"
    assert result.next_fact.question_hint.startswith("About how much")
    assert result.next_fact.blocking_weight == 3
    assert result.undecided_requirements == ("toy_permit", "toy_signboard", "toy_ledger")


def test_needs_info_ties_broken_by_name(tmp_path: Path) -> None:
    facts = [fact("b"), fact("zz", weight=5), fact("a")]
    rules = [rule("r1", "q", {"all": [eq("b", True), eq("a", True), eq("zz", True)]})]
    result = evaluate({}, load_journey(write_journey(tmp_path, facts, rules)))
    assert [f.name for f in result.missing_facts] == ["zz", "a", "b"]


def test_needs_info_lists_only_facts_that_could_change_an_undecided_requirement(toy) -> None:
    # has_shop=False decides the signboard (INAPPLICABLE), so city_tier is not asked.
    result = evaluate({"has_shop": False}, toy)
    assert isinstance(result, NeedsInfo)
    assert [f.name for f in result.missing_facts] == ["monthly_sales"]


def test_full_decision(toy) -> None:
    result = evaluate({"monthly_sales": 1500, "has_shop": True, "city_tier": "metro"}, toy)
    assert isinstance(result, Decision)
    got = {r.requirement_id: (r.status, r.rule_id, r.explanation_key) for r in result.requirements}
    assert got == {
        "toy_permit": (Status.CONFIRMED, "toy_permit_required", "toy_permit.required"),
        "toy_signboard": (Status.CONDITIONAL, "toy_signboard_metro", "toy_signboard.metro_rules"),
        "toy_ledger": (Status.CONFIRMED, "toy_sales_ledger", "toy_ledger.keep_records"),
    }
    assert all(r.source.title == "TOY - not real law" for r in result.requirements)
    assert [(t.rule_id, t.result) for t in result.trace] == [
        ("toy_permit_required", Tri.TRUE),
        ("toy_permit_small_seller", Tri.FALSE),
        ("toy_signboard_metro", Tri.TRUE),
        ("toy_signboard_not_needed", Tri.FALSE),
        ("toy_sales_ledger", Tri.TRUE),
    ]


def test_changed_fact_changes_decision(toy) -> None:
    result = evaluate({"monthly_sales": 500, "has_shop": False}, toy)
    assert isinstance(result, Decision)  # city_tier never needed
    assert [r.status for r in result.requirements] == [
        Status.INAPPLICABLE,
        Status.INAPPLICABLE,
        Status.CONFIRMED,
    ]


def test_no_rule_matched_is_unresolved(toy) -> None:
    result = evaluate({"monthly_sales": 1500, "has_shop": False, "city_tier": "village"}, toy)
    permit = result.requirements[0]
    assert permit.requirement_id == "toy_permit"
    assert permit.status is Status.UNRESOLVED
    assert permit.reason == NO_RULE_MATCHED
    assert (permit.rule_id, permit.source, permit.explanation_key) == (None, None, None)


def test_never_invents_a_requirement(toy) -> None:
    result = evaluate({"monthly_sales": 1500, "has_shop": True, "city_tier": "metro"}, toy)
    assert tuple(r.requirement_id for r in result.requirements) == toy.requirement_ids


def test_needs_info_lists_undecided_requirements_in_journey_order(toy) -> None:
    result = evaluate({"has_shop": True}, toy)
    assert result.undecided_requirements == ("toy_permit", "toy_signboard", "toy_ledger")
    result = evaluate({"has_shop": False}, toy)  # signboard decided, the others not
    assert result.undecided_requirements == ("toy_permit", "toy_ledger")
    assert result.to_dict()["undecided_requirements"] == ["toy_permit", "toy_ledger"]


@pytest.mark.parametrize(
    ("status", "key"),
    [("INAPPLICABLE", "x"), ("CONFIRMED", "y")],
    ids=["different status", "different explanation_key"],
)
def test_unknown_rule_with_different_outcome_blocks_decision(
    tmp_path: Path, status: str, key: str
) -> None:
    rules = [
        rule("r1", "q", eq("a", True), status="CONFIRMED", key="x"),
        rule("r2", "q", eq("b", True), status=status, key=key),
        rule("r3", "q", eq("n", 1), status="CONFIRMED", key="x"),  # same outcome as r1
    ]
    result = evaluate({"a": True}, load_journey(write_journey(tmp_path, rules=rules)))
    assert isinstance(result, NeedsInfo)
    assert result.undecided_requirements == ("q",)
    # only the blocking rule's facts are asked for: n (same outcome) is not
    assert [f.name for f in result.missing_facts] == ["b"]


def test_unknown_rule_with_same_outcome_does_not_block(tmp_path: Path) -> None:
    rules = [rule("r1", "q", eq("a", True), key="x"), rule("r2", "q", eq("b", True), key="x")]
    result = evaluate({"a": True}, load_journey(write_journey(tmp_path, rules=rules)))
    assert isinstance(result, Decision)
    assert result.requirements[0].rule_id == "r1"
    assert result.trace[1].result is Tri.UNKNOWN


def test_true_rule_with_no_unknown_rules_decides(tmp_path: Path) -> None:
    rules = [
        rule("r1", "q", eq("a", True), status="CONFIRMED"),
        rule("r2", "q", eq("b", True), status="INAPPLICABLE"),
    ]
    result = evaluate({"a": True, "b": False}, load_journey(write_journey(tmp_path, rules=rules)))
    assert isinstance(result, Decision)
    assert (result.requirements[0].rule_id, result.requirements[0].status) == (
        "r1",
        Status.CONFIRMED,
    )


def test_conflict_when_true_rules_disagree_on_status(tmp_path: Path) -> None:
    rules = [
        rule("r1", "q", eq("a", True), status="CONFIRMED"),
        rule("r2", "q", {"gte": {"fact": "n", "value": 1}}, status="INAPPLICABLE"),
        rule("r3", "other", eq("b", True)),  # undecided: conflict still wins
    ]
    result = evaluate({"a": True, "n": 5}, load_journey(write_journey(tmp_path, rules=rules)))
    assert isinstance(result, Conflict)
    assert [(c.requirement_id, c.rule_ids) for c in result.conflicts] == [("q", ("r1", "r2"))]
    assert len(result.trace) == 3


def test_conflict_when_true_rules_disagree_on_explanation(tmp_path: Path) -> None:
    rules = [rule("r1", "q", eq("a", True), key="x"), rule("r2", "q", eq("b", True), key="y")]
    result = evaluate({"a": True, "b": True}, load_journey(write_journey(tmp_path, rules=rules)))
    assert isinstance(result, Conflict)


def test_agreeing_true_rules_are_not_a_conflict(tmp_path: Path) -> None:
    rules = [rule("r1", "q", eq("a", True), key="x"), rule("r2", "q", eq("b", True), key="x")]
    result = evaluate({"a": True, "b": True}, load_journey(write_journey(tmp_path, rules=rules)))
    assert isinstance(result, Decision)
    assert result.requirements[0].rule_id == "r1"  # first in file order


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"ghost": 1}, "undeclared fact 'ghost'"),
        ({"has_shop": None}, "leave the key out if it is unknown"),
        ({"has_shop": "yes"}, "'yes' is not a valid bool"),
        ({"monthly_sales": True}, "True is not a valid number"),
        ({"monthly_sales": float("nan")}, "nan is not a valid number"),
        ({"city_tier": "Metro"}, "'Metro' is not allowed for enum fact 'city_tier'"),
    ],
)
def test_invalid_facts_are_refused(toy, facts, expected: str) -> None:
    with pytest.raises(InvalidFactsError) as info:
        evaluate(facts, toy)
    assert expected in str(info.value)


def test_invalid_facts_reports_all_problems_sorted(toy) -> None:
    with pytest.raises(InvalidFactsError) as info:
        evaluate({"zeta": 1, "alpha": 2}, toy)
    assert info.value.problems == ("undeclared fact 'alpha'", "undeclared fact 'zeta'")


CASES = [
    {},
    {"has_shop": False},
    {"monthly_sales": 1500, "has_shop": True, "city_tier": "metro"},
    {"monthly_sales": 1500, "has_shop": False, "city_tier": "village"},
]


@pytest.mark.parametrize("facts", CASES)
def test_same_input_twice_gives_identical_output(toy, facts) -> None:
    first, second = evaluate(facts, toy), evaluate(dict(facts), toy)
    assert first == second
    assert json.dumps(first.to_dict()) == json.dumps(second.to_dict())


def test_same_output_across_processes_and_hash_seeds() -> None:
    script = (
        "import json; from manzoor_rules import evaluate, load_journey, JOURNEYS_DIR;"
        "j = load_journey(JOURNEYS_DIR / 'example_toy');"
        f"print(json.dumps([evaluate(f, j).to_dict() for f in {CASES!r}]))"
    )
    outputs = set()
    for seed in ("0", "1", "12345"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        run = subprocess.run(
            [sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True
        )
        outputs.add(run.stdout)
    assert len(outputs) == 1


def test_every_result_kind_serialises_to_json(toy, tmp_path: Path) -> None:
    rules = [rule("r1", "q", eq("a", True), key="x"), rule("r2", "q", eq("b", True), key="y")]
    conflict = evaluate({"a": True, "b": True}, load_journey(write_journey(tmp_path, rules=rules)))
    for result in (evaluate({}, toy), evaluate(CASES[2], toy), evaluate(CASES[3], toy), conflict):
        doc = json.loads(json.dumps(result.to_dict()))
        assert doc["kind"] in {"NEEDS_INFO", "DECISION", "CONFLICT"}
    assert conflict.to_dict()["conflicts"] == [{"requirement_id": "q", "rule_ids": ["r1", "r2"]}]
