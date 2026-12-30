"""Loading the toy pack, and every way a journey pack must be refused."""

from pathlib import Path

import pytest
from rules_helpers import DEFAULT_FACTS, TOY_DIR, eq, fact, rule, source, write_journey

from manzoor_rules import (
    FactType,
    JourneyLoadError,
    Status,
    UnresolvedReason,
    join_clauses,
    load_journey,
)

REASON = {"clauses": ["Toy 2", "TOY - not real law"], "reading": "Ours."}


def unresolved(reason: dict) -> dict:
    return {**rule("r1", "req1", eq("a", True), "UNRESOLVED"), "unresolved_reason": reason}


def test_toy_journey_loads() -> None:
    journey = load_journey(TOY_DIR)
    assert journey.name == "example_toy"
    assert list(journey.facts) == ["monthly_sales", "has_shop", "city_tier"]
    assert journey.facts["city_tier"].type is FactType.ENUM
    assert journey.facts["city_tier"].allowed == ("metro", "town", "village")
    assert len(journey.rules) == 5
    assert journey.requirement_ids == ("toy_permit", "toy_signboard", "toy_ledger")
    assert {r.source.title for r in journey.rules} == {"TOY - not real law"}
    assert journey.rules[1].status is Status.INAPPLICABLE


def test_load_accepts_str_path(tmp_path: Path) -> None:
    assert load_journey(str(write_journey(tmp_path / "j"))).name == "j"


def test_toy_pack_has_no_anchors_and_every_rule_has_full_source() -> None:
    text = (TOY_DIR / "rules.yaml").read_text(encoding="utf-8")
    assert "&" not in text and "*" not in text
    assert text.count("retrieved_on:") == len(load_journey(TOY_DIR).rules)


def test_quoted_yes_is_a_valid_enum_value(tmp_path: Path) -> None:
    facts = FACTS_TEXT.format(allowed="['yes', 'no']")
    rules = RULE_TEXT.format(when="{eq: {fact: answer, value: 'yes'}}")
    journey = load_journey(write_journey(tmp_path, facts=facts, rules=rules))
    assert journey.facts["answer"].allowed == ("yes", "no")


def test_known_on_any_declared_fact_loads(tmp_path: Path) -> None:
    rules = [rule("r1", "q", {"known": {"fact": "colour"}})]
    assert load_journey(write_journey(tmp_path, rules=rules)).rules[0].id == "r1"


def test_unquoted_date_stays_a_string(tmp_path: Path) -> None:
    rules_text = """
rules:
  - id: r1
    description: d
    requirement_id: req1
    when: {eq: {fact: a, value: true}}
    then: {status: CONFIRMED, explanation_key: k}
    source: {title: t, clause: c, url: "https://example.com", retrieved_on: 2026-12-27}
"""
    journey = load_journey(write_journey(tmp_path, rules=rules_text))
    assert journey.rules[0].source.retrieved_on == "2026-12-27"


def test_preflight_priority_is_optional_and_read_when_given(tmp_path: Path) -> None:
    marked = {**rule("r1", "req1", eq("a", True)), "preflight_priority": 3}
    plain = rule("r2", "req2", eq("a", True))
    journey = load_journey(write_journey(tmp_path, rules=[marked, plain]))
    assert [r.preflight_priority for r in journey.rules] == [3, None]
    assert journey.preflight_priorities == {"r1": 3}
    assert load_journey(TOY_DIR).preflight_priorities == {}


def test_unresolved_reason_is_optional_and_its_clauses_are_the_rules(tmp_path: Path) -> None:
    only_own = unresolved({"clauses": ["TOY - not real law"], "reading": "Mine."})
    only_own["id"] = "r3"
    plain = rule("r2", "req2", eq("a", True), "UNRESOLVED")
    journey = load_journey(write_journey(tmp_path, rules=[unresolved(REASON), plain, only_own]))
    first, second, third = journey.rules
    assert first.unresolved_reason == UnresolvedReason(("Toy 2", "TOY - not real law"), "Ours.")
    assert first.clauses == ("Toy 2", "TOY - not real law")  # in the order listed
    assert second.unresolved_reason is None and second.clauses == ("TOY - not real law",)
    assert third.clauses == ("TOY - not real law",)  # one clause: the rule's own


@pytest.mark.parametrize(
    ("clauses", "joined"),
    [
        (("Para 6A(i)",), "Para 6A(i)"),
        (("Para 6A(i)", "Para 6A(iii)"), "Para 6A(i), 6A(iii)"),
        (("Para 8(v)", "Rule 9"), "Para 8(v), Rule 9"),
        (("Toy", "Toy 2"), "Toy, Toy 2"),  # one word: nothing to drop
    ],
)
def test_join_clauses_does_not_repeat_the_first_word(clauses, joined) -> None:
    assert join_clauses(clauses) == joined


def _no_source() -> dict:
    r = rule("r1", "req1", eq("a", True))
    del r["source"]
    return r


def _source_without(field: str) -> dict:
    r = rule("r1", "req1", eq("a", True))
    del r["source"][field]
    return r


def _with_source(**overrides: str) -> dict:
    r = rule("r1", "req1", eq("a", True))
    r["source"] = source(**overrides)
    return r


def _without(key: str) -> dict:
    r = rule("r1", "req1", eq("a", True))
    del r[key]
    return r


R_OK = rule("r1", "req1", eq("a", True))

# Raw YAML, so unquoted yes/no/on/off reach the loader exactly as a person would write them.
RULE_TEXT = """
rules:
  - id: r1
    description: d
    requirement_id: q
    when: {when}
    then: {{status: CONFIRMED, explanation_key: k}}
    source: {{title: t, clause: c, url: "https://example.com", retrieved_on: "2026-12-27"}}
"""
FACTS_TEXT = """
facts:
  - {{name: answer, type: enum, allowed: {allowed}, question_hint: "?", blocking_weight: 1}}
  - {{name: a, type: bool, question_hint: "?", blocking_weight: 1}}
"""

REFUSALS = [
    # (case id, facts, rules, expected text in the error)
    ("no source", None, [_no_source()], "rules[0] (rule 'r1'): 'source' is a required property"),
    ("source no title", None, [_source_without("title")], "'title' is a required property"),
    ("source no clause", None, [_source_without("clause")], "'clause' is a required property"),
    ("source no url", None, [_source_without("url")], "'url' is a required property"),
    ("source no date", None, [_source_without("retrieved_on")], "'retrieved_on' is a required"),
    ("source empty title", None, [_with_source(title="")], "should be non-empty"),
    ("source bad url", None, [_with_source(url="example.com")], "does not match"),
    ("source date format", None, [_with_source(retrieved_on="27-12-2026")], "does not match"),
    ("source unreal date", None, [_with_source(retrieved_on="2026-02-30")], "not a real date"),
    (
        "duplicate rule id",
        None,
        [R_OK, rule("r1", "req2", eq("b", True))],
        "duplicate rule id 'r1'",
    ),
    ("duplicate fact name", [fact("a"), fact("a", "number")], [R_OK], "duplicate fact name 'a'"),
    (
        "undeclared fact",
        None,
        [rule("r1", "q", {"any": [eq("a", True), {"not": eq("ghost", 1)}]})],
        "rule 'r1': uses undeclared fact 'ghost'",
    ),
    (
        "enum eq not allowed",
        None,
        [rule("r1", "q", eq("colour", "blue"))],
        "value 'blue' is not allowed for enum fact 'colour' (allowed: red, green)",
    ),
    (
        "enum in not allowed",
        None,
        [rule("r1", "q", {"in": {"fact": "colour", "values": ["red", "pink"]}})],
        "value 'pink' is not allowed for enum fact 'colour'",
    ),
    ("enum non-string", None, [rule("r1", "q", eq("colour", 5))], "5 is not a valid enum"),
    ("bool eq string", None, [rule("r1", "q", eq("a", "yes"))], "'yes' is not a valid bool"),
    ("str eq number", None, [rule("r1", "q", eq("s", 3))], "3 is not a valid str"),
    ("number eq bool", None, [rule("r1", "q", eq("n", True))], "True is not a valid number"),
    (
        "gte on bool",
        None,
        [rule("r1", "q", {"gte": {"fact": "a", "value": 1}})],
        "gte needs a number fact, but 'a' is bool",
    ),
    (
        "lte on enum",
        None,
        [rule("r1", "q", {"lte": {"fact": "colour", "value": 1}})],
        "lte needs a number fact",
    ),
    (
        "gte infinite",
        None,
        [rule("r1", "q", {"gte": {"fact": "n", "value": float("inf")}})],
        "inf is not a valid number",
    ),
    (
        "gte string value",
        None,
        [rule("r1", "q", {"gte": {"fact": "n", "value": "5"}})],
        "'5' is not of type 'number'",
    ),
    (
        "enum without allowed",
        [fact("c", "enum")],
        [rule("r1", "q", {"known": {"fact": "c"}})],
        "facts[0] (fact 'c'): 'allowed' is a required property",
    ),
    ("allowed on non-enum", [fact("a", "bool", allowed=["x"])], [R_OK], "facts[0] (fact 'a'): "),
    ("bad fact type", [fact("a", "date")], [R_OK], "'date' is not one of"),
    (
        "unknown operator",
        None,
        [rule("r1", "q", {"between": {"fact": "n"}})],
        "Additional properties are not allowed ('between'",
    ),
    (
        "two operators",
        None,
        [rule("r1", "q", {**eq("a", True), **eq("b", True)} | {"known": {}})],
        "has too many properties",
    ),
    ("empty all", None, [rule("r1", "q", {"all": []})], "should be non-empty"),
    (
        "bad status",
        None,
        [rule("r1", "q", eq("a", True), status="APPROVED")],
        "'APPROVED' is not one of",
    ),
    ("rule without id", None, [_without("id")], "rules[0]: 'id' is a required property"),
    ("rule not a mapping", None, [5], "rules[0]: 5 is not of type 'object'"),
    ("root not a mapping", None, "- just\n- a list\n", "rules.yaml: <root>: "),
    ("no rules", None, [], "rules.yaml: rules: [] should be non-empty"),
    ("invalid yaml", None, "rules: [unclosed\n", "invalid YAML"),
    ("duplicate yaml key", None, "rules:\n  - id: r1\n    id: r2\n", "duplicate key 'id'"),
    ("unhashable yaml key", None, "? [a, b]\n: 1\n", "found unhashable key"),
    ("yaml anchor", None, "rules:\n  - &first {id: r1}\n", "anchors and aliases"),
    ("yaml alias", None, "rules:\n  - *nowhere\n", "anchors and aliases"),
    (
        "yaml merge key",
        None,
        "base: &b {x: 1}\nrules:\n  - <<: *b\n",
        "anchors and aliases (&name / *name) are not allowed",
    ),
    (
        "enum eq unquoted yes",
        None,
        RULE_TEXT.format(when="{eq: {fact: colour, value: yes}}"),
        "value True for enum fact 'colour': value parsed as boolean; quote it, e.g. 'yes'",
    ),
    (
        "enum in unquoted on/off",
        None,
        RULE_TEXT.format(when="{in: {fact: colour, values: [red, off]}}"),
        "value False for enum fact 'colour': value parsed as boolean; quote it, e.g. 'yes'",
    ),
    (
        "str eq unquoted no",
        None,
        RULE_TEXT.format(when="{eq: {fact: s, value: no}}"),
        "value False for str fact 's': value parsed as boolean",
    ),
    (
        "enum allowed unquoted",
        FACTS_TEXT.format(allowed="[yes, no]"),
        [R_OK],
        "facts.yaml: facts[0].allowed[0] (fact 'answer'): True is not of type 'string' "
        "(value parsed as boolean; quote it, e.g. 'yes')",
    ),
    (
        "bool where integer expected",
        [{**fact("a"), "blocking_weight": True}],
        [R_OK],
        "True is not of type 'integer'",
    ),
    ("preflight_priority zero", None, [{**R_OK, "preflight_priority": 0}], "less than the minimum"),
    (
        "preflight_priority text",
        None,
        [{**R_OK, "preflight_priority": "1"}],
        "not of type 'integer'",
    ),
    (
        "preflight_priority bool",
        None,
        [{**R_OK, "preflight_priority": True}],
        "not of type 'integer'",
    ),
    (
        "unresolved_reason on a CONFIRMED rule",
        None,
        [{**R_OK, "unresolved_reason": REASON}],
        "rule 'r1': unresolved_reason on a CONFIRMED rule",
    ),
    (
        "unresolved_reason without the rule's own clause",
        None,
        [unresolved({**REASON, "clauses": ["Other", "Toy 2"]})],
        "unresolved_reason: the rule's own clause 'TOY - not real law' is not among its clauses",
    ),
    (
        "unresolved_reason without its reading",
        None,
        [unresolved({"clauses": ["TOY - not real law"]})],
        "'reading' is a required property",
    ),
    (
        "unresolved_reason with no clause",
        None,
        [unresolved({**REASON, "clauses": []})],
        "should be non-empty",
    ),
    (
        "unresolved_reason with a clause twice",
        None,
        [unresolved({**REASON, "clauses": ["TOY - not real law", "TOY - not real law"]})],
        "has non-unique elements",
    ),
    (
        "unresolved_reason with the old shape",
        None,
        [
            unresolved(
                {"neighbour_clause": "TOY - not real law", "path_clause": "x", "reading": "r"}
            )
        ],
        "'clauses' is a required property",
    ),
]


@pytest.mark.parametrize(
    ("facts", "rules", "expected"),
    [case[1:] for case in REFUSALS],
    ids=[case[0] for case in REFUSALS],
)
def test_refuses_bad_journey(tmp_path: Path, facts, rules, expected: str) -> None:
    folder = write_journey(tmp_path / "bad", facts=facts, rules=rules)
    with pytest.raises(JourneyLoadError) as info:
        load_journey(folder)
    assert any(expected in problem for problem in info.value.problems), info.value.problems
    assert str(info.value).startswith("Cannot load journey:\n  - ")


def test_refuses_missing_folder(tmp_path: Path) -> None:
    with pytest.raises(JourneyLoadError, match="cannot read file"):
        load_journey(tmp_path / "nope")


def test_reports_every_problem_at_once(tmp_path: Path) -> None:
    rules = [
        rule("r1", "q", eq("ghost", 1)),
        rule("r1", "q", eq("colour", "blue")),
    ]
    folder = write_journey(tmp_path, facts=DEFAULT_FACTS, rules=rules)
    with pytest.raises(JourneyLoadError) as info:
        load_journey(folder)
    assert len(info.value.problems) == 3  # undeclared fact, duplicate id, bad enum value


def test_reports_facts_and_rules_schema_problems_together(tmp_path: Path) -> None:
    folder = write_journey(tmp_path, facts=[fact("c", "enum")], rules=[_no_source()])
    with pytest.raises(JourneyLoadError) as info:
        load_journey(folder)
    assert [p.split(":")[0] for p in info.value.problems] == ["facts.yaml", "rules.yaml"]
