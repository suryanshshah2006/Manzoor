"""GST registration, proprietorship: proof of principal place of business (S1 para 6A)."""

import itertools
import re
import subprocess
import sys
from pathlib import Path

import pytest

from manzoor_rules import (
    JOURNEYS_DIR,
    Conflict,
    Decision,
    NeedsInfo,
    Status,
    evaluate,
    load_journey,
)

REPO = Path(__file__).resolve().parents[2]
SOURCES_MD = REPO / "docs" / "sources.md"
GENERATOR = REPO / "tools" / "gen_ppob_rules.py"
PPOB_DIR = JOURNEYS_DIR / "gst_registration_proprietorship"

OWNED, RENTED = "owned_by_applicant", "rented_or_leased"
SPOUSE, SHARED = "owned_by_spouse_or_relative_or_other", "shared"

REQUIREMENTS = (
    "ownership_proof_applicant",
    "rent_or_lease_agreement",
    "ownership_proof_lessor",
    "identity_proof_lessor",
    "utility_document_applicant",
    "consent_letter",
    "identity_proof_consenter",
    "ownership_proof_consenter",
    "affidavit_no_agreement",
    "possession_proof_applicant",
    "sez_government_documents",
    "original_physical_copies",
    "registered_rent_agreement_demand",
)

# Expected outcome per pathway, written independently of rules.yaml.
# C = CONFIRMED, I = INAPPLICABLE, S = INAPPLICABLE *.should_not_be_sought,
# N = UNRESOLVED reason not_stated_in_source.  ":x" = paragraph 6A(x) cited.
# Order follows REQUIREMENTS (sez_government_documents is filled in separately, from in_sez).
_ = None
EXPECTED = {
    # columns: the 13 REQUIREMENTS above, in order
    "owned":             ("C:i", "I:i", "I:i", "I:i", "I:i", "I:i", "I:i", "I:i",
                          "I:i", "I:i", _, "I:i", "N:i"),
    "rented_unregistered": ("I:iia", "C:iia", "C:iia", "C:iib", "I:iib", "I:iia", "I:iia", "I:iia",
                            "I:iia", "I:iia", _, "N:i", "I:iib"),
    "rented_registered":  ("I:iia", "C:iia", "C:iia", "S:iib", "I:iib", "I:iia", "I:iia", "I:iia",
                           "I:iia", "I:iia", _, "N:i", "I:iib"),
    "rented_utility":     ("I:iia", "C:iia", "S:iib", "S:iib", "C:iib", "I:iia", "I:iia", "I:iia",
                           "I:iia", "I:iia", _, "N:i", "I:iib"),
    "rented_no_agreement": ("I:v", "I:v", "I:v", "I:v", "I:v", "I:v", "I:v", "I:v",
                            "C:v", "C:v", _, "N:i", "N:v"),
    "spouse":             ("S:iii", "S:iii", "S:iii", "S:iii", "S:iii", "C:iii", "C:iii", "C:iii",
                           "S:iii", "S:iii", _, "N:i", "S:iii"),
    "shared_unregistered": ("I:iva", "C:iva", "C:iva", "C:iva", "I:iva", "I:iva", "I:iva", "I:iva",
                            "I:iva", "I:iva", _, "N:i", "I:iva"),
    "shared_registered":  ("I:iva", "C:iva", "C:iva", "S:iva", "I:iva", "I:iva", "I:iva", "I:iva",
                           "I:iva", "I:iva", _, "N:i", "I:iva"),
    "shared_no_agreement": ("I:ivb", "I:ivb", "I:ivb", "I:ivb", "I:ivb", "C:ivb", "C:ivb", "C:ivb",
                            "I:ivb", "I:ivb", _, "N:i", "I:ivb"),
}  # fmt: skip

FACT_VALUES = {
    "premises_type": [OWNED, RENTED, SPOUSE, SHARED],
    "in_sez": [True, False],
    "rent_agreement_available": [True, False],
    "utility_in_applicant_name": [True, False],
    "rent_agreement_registered": [True, False],
}
MISSING = object()


def all_fact_combinations():
    """Every fact either missing or set to each allowed value: 5 * 3**4 = 405 combinations."""
    names = list(FACT_VALUES)
    for values in itertools.product(*([MISSING, *FACT_VALUES[n]] for n in names)):
        yield {n: v for n, v in zip(names, values, strict=True) if v is not MISSING}


def expected_pathway(f: dict) -> str | None:
    """The 6A pathway the facts pin down, or None if a needed fact is still missing."""
    premises = f.get("premises_type")
    if premises in (None, OWNED, SPOUSE):
        return {None: None, OWNED: "owned", SPOUSE: "spouse"}[premises]
    agreement = f.get("rent_agreement_available")
    if agreement is None:
        return None
    kind = "rented" if premises == RENTED else "shared"
    if agreement is False:
        return f"{kind}_no_agreement"
    if kind == "rented":
        utility = f.get("utility_in_applicant_name")
        if utility is None:
            return None
        if utility:
            return "rented_utility"
    registered = f.get("rent_agreement_registered")
    if registered is None:
        return None
    return f"{kind}_{'registered' if registered else 'unregistered'}"


def expected_next_question(f: dict) -> str:
    """The first fact (in asking order) that is still needed and missing. in_sez is asked last."""
    premises = f.get("premises_type")
    agreement = f.get("rent_agreement_available")
    needed = {
        "premises_type": True,
        "rent_agreement_available": premises in (RENTED, SHARED),
        "utility_in_applicant_name": premises == RENTED and agreement is True,
        "rent_agreement_registered": agreement is True
        and (
            premises == SHARED
            or (premises == RENTED and f.get("utility_in_applicant_name") is False)
        ),
        "in_sez": True,
    }
    return next(name for name, need in needed.items() if need and name not in f)


@pytest.fixture(scope="module")
def ppob():
    return load_journey(PPOB_DIR)


def assert_cell(result_row, code_and_para: str) -> None:
    code, para = code_and_para.split(":")
    status = {"C": Status.CONFIRMED, "I": Status.INAPPLICABLE, "S": Status.INAPPLICABLE,
              "N": Status.UNRESOLVED}[code]  # fmt: skip
    where = result_row.requirement_id
    assert result_row.status is status, where
    assert result_row.source.clause == f"Para 6A({para})", where
    assert result_row.explanation_key.endswith(".should_not_be_sought") is (code == "S"), where
    if code == "N":
        assert result_row.reason == "not_stated_in_source", where
        assert result_row.explanation_key.endswith(".not_stated_in_source"), where
    else:
        assert result_row.reason is None, where


def test_matrix_every_decision_and_every_requirement(ppob) -> None:
    reached = set()
    for facts in all_fact_combinations():
        result = evaluate(facts, ppob)
        pathway = expected_pathway(facts)
        if pathway is None or "in_sez" not in facts:
            assert isinstance(result, NeedsInfo), facts
            assert result.next_fact.name == expected_next_question(facts), facts
            continue
        assert isinstance(result, Decision), facts
        rows = {r.requirement_id: r for r in result.requirements}
        assert tuple(rows) == REQUIREMENTS
        for requirement, cell in zip(REQUIREMENTS, EXPECTED[pathway], strict=True):
            if requirement == "sez_government_documents":
                cell = "C:vi" if facts["in_sez"] else "I:vi"
            assert_cell(rows[requirement], cell)
        reached.add((pathway, facts["in_sez"]))
    assert reached == {(p, sez) for p in EXPECTED for sez in (True, False)}


def test_no_conflict_on_any_combination(ppob) -> None:
    for facts in all_fact_combinations():
        assert not isinstance(evaluate(facts, ppob), Conflict), facts


def test_no_rule_ever_needs_no_rule_matched(ppob) -> None:
    for facts in all_fact_combinations():
        result = evaluate(facts, ppob)
        if isinstance(result, Decision):
            assert all(r.reason != "no_rule_matched" for r in result.requirements), facts


def test_ramesh_spouse_premises_not_in_sez(ppob) -> None:
    result = evaluate({"premises_type": SPOUSE, "in_sez": False}, ppob)
    assert isinstance(result, Decision)
    rows = {r.requirement_id: r for r in result.requirements}
    for requirement in ("consent_letter", "identity_proof_consenter", "ownership_proof_consenter"):
        assert rows[requirement].status is Status.CONFIRMED
        assert rows[requirement].source.clause == "Para 6A(iii)"
    assert rows["rent_or_lease_agreement"].status is Status.INAPPLICABLE
    demand = rows["registered_rent_agreement_demand"]
    assert demand.status is Status.INAPPLICABLE
    assert demand.explanation_key == "registered_rent_agreement_demand.iii.should_not_be_sought"
    assert rows["sez_government_documents"].status is Status.INAPPLICABLE


def test_needs_info_from_nothing_asks_premises_type_first(ppob) -> None:
    result = evaluate({}, ppob)
    assert isinstance(result, NeedsInfo)
    assert result.next_fact.name == "premises_type"
    assert result.undecided_requirements == REQUIREMENTS


def test_every_rule_cites_s1_with_the_agreed_source(ppob) -> None:
    for rule in ppob.rules:
        assert rule.source.title == "CBIC Instruction No. 03/2025-GST", rule.id
        assert rule.source.url == "https://cbic-gst.gov.in/pdf/ins-gst-no-03-2025.pdf", rule.id
        assert rule.source.retrieved_on == "2026-12-27", rule.id
        assert re.fullmatch(r"Para 6A\((i|iia|iib|iii|iva|ivb|v|vi)\)", rule.source.clause), rule.id


def test_every_clause_is_a_heading_in_sources_md(ppob) -> None:
    headings = [line for line in SOURCES_MD.read_text(encoding="utf-8").splitlines()
                if line.startswith("### ")]  # fmt: skip
    for clause in {rule.source.clause for rule in ppob.rules}:
        assert any(h == f"### {clause}" or h.startswith(f"### {clause} ") for h in headings), clause


def _verbatim_text_of(clause: str) -> str:
    """The blockquote under '### <clause> ...' in sources.md, joined into one line."""
    lines = SOURCES_MD.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"### {clause} "))
    quoted = []
    for line in lines[start + 1 :]:
        if not line.startswith(">"):
            break
        quoted.append(line.lstrip(">").strip())
    return " ".join(quoted)


def test_every_quote_in_a_rule_description_is_verbatim_from_its_paragraph(ppob) -> None:
    for rule in ppob.rules:
        for quote in re.findall(r'"([^"]+)"', rule.description):
            assert quote in _verbatim_text_of(rule.source.clause), (rule.id, quote)


ASKING_ORDER = [
    "premises_type",
    "rent_agreement_available",
    "utility_in_applicant_name",
    "rent_agreement_registered",
    "in_sez",
]


def test_question_order_premises_first_in_sez_last(ppob) -> None:
    by_weight = sorted(ppob.facts.values(), key=lambda f: -f.blocking_weight)
    assert [f.name for f in by_weight] == ASKING_ORDER
    assert len({f.blocking_weight for f in by_weight}) == len(by_weight)  # no ties


def test_in_sez_is_asked_after_the_pathway_is_known(ppob) -> None:
    facts = {"premises_type": RENTED}
    asked = []
    answers = {
        "rent_agreement_available": True,
        "utility_in_applicant_name": False,
        "rent_agreement_registered": True,
        "in_sez": False,
    }
    while isinstance(result := evaluate(facts, ppob), NeedsInfo):
        asked.append(result.next_fact.name)
        facts[result.next_fact.name] = answers[result.next_fact.name]
    assert asked == ASKING_ORDER[1:]
    assert isinstance(result, Decision)


def test_changed_cells_use_plain_inapplicable_keys(ppob) -> None:
    rows = {
        r.requirement_id: r
        for r in evaluate({"premises_type": SHARED, "rent_agreement_available": False,
                           "in_sez": False}, ppob).requirements
    }  # fmt: skip
    demand = rows["registered_rent_agreement_demand"]
    assert (demand.status, demand.source.clause) == (Status.INAPPLICABLE, "Para 6A(ivb)")
    expected_key = "registered_rent_agreement_demand.ivb.consent_route_no_agreement"
    assert demand.explanation_key == expected_key
    rows = {
        r.requirement_id: r
        for r in evaluate({"premises_type": OWNED, "in_sez": False}, ppob).requirements
    }
    copies = rows["original_physical_copies"]
    assert (copies.status, copies.source.clause) == (Status.INAPPLICABLE, "Para 6A(i)")
    assert copies.explanation_key == "original_physical_copies.i.query_should_not_be_raised"


# "should be sought", "should not be sought", "should be requested", "no <words> should be sought"
SHOULD_NOT_BE_SOUGHT_WORDING = re.compile(
    r"should be sought|should not be sought|should be requested|\bno\b.*\bshould be sought",
    re.IGNORECASE,
)


def test_should_not_be_sought_is_backed_by_that_wording_in_the_same_paragraph(ppob) -> None:
    guarded = [r for r in ppob.rules if r.explanation_key.endswith(".should_not_be_sought")]
    assert guarded, "expected some should_not_be_sought rules"
    for rule in guarded:
        paragraph = _verbatim_text_of(rule.source.clause)
        quotes = re.findall(r'"([^"]+)"', rule.description)
        assert any(SHOULD_NOT_BE_SOUGHT_WORDING.search(q) and q in paragraph for q in quotes), (
            rule.id,
            rule.source.clause,
            quotes,
        )


def test_should_not_be_sought_guard_rejects_other_wording() -> None:
    assert SHOULD_NOT_BE_SOUGHT_WORDING.search("no identity proof of the lessor should be sought")
    assert SHOULD_NOT_BE_SOUGHT_WORDING.search("no additional document should be requested")
    assert not SHOULD_NOT_BE_SOUGHT_WORDING.search("query should not be raised by the officer")
    assert not SHOULD_NOT_BE_SOUGHT_WORDING.search("should suffice")


def test_generator_output_is_byte_identical_to_committed_rules_yaml(tmp_path: Path) -> None:
    out = tmp_path / "rules.yaml"
    subprocess.run([sys.executable, str(GENERATOR), str(out)], check=True)
    assert out.read_bytes() == (PPOB_DIR / "rules.yaml").read_bytes(), (
        "rules.yaml is out of date or was edited by hand: run python tools/gen_ppob_rules.py"
    )


def test_preflight_marks_name_real_should_not_be_sought_rules(ppob) -> None:
    """The marks are our display order only: each names a real rule, and only on rules the
    notice checker treats as should_not_be_sought; the YAML says it is not a CBIC statement."""
    marks = ppob.preflight_priorities
    assert marks == {
        "registered_rent_agreement_demand.spouse": 1,
        "rent_or_lease_agreement.spouse": 2,
    }
    by_id = {r.id: r for r in ppob.rules}
    for rule_id in marks:
        assert by_id[rule_id].explanation_key.endswith(".should_not_be_sought")
    text = (PPOB_DIR / "rules.yaml").read_text(encoding="utf-8")
    assert text.count("# our pre-flight display order, not a CBIC statement") == len(marks)
    assert "It is our choice, not a CBIC statement." in text
