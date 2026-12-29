"""Pre-flight check ("Officer ki nazar se"): deterministic, no LLM, nothing logged."""

import logging
import sys
from dataclasses import dataclass
from itertools import product
from types import SimpleNamespace

import pytest

from manzoor_agents import (
    Demand,
    DemandKind,
    Finished,
    NoticeReport,
    PreflightItem,
    PreflightKind,
    PreflightPack,
    PreflightRefused,
    VerdictKind,
    check_notice,
    draft_reply,
    item_text,
    preflight,
    render_notice,
    summary,
)
from manzoor_rules import (
    JOURNEYS_DIR,
    LANGS,
    NO_RULE_MATCHED,
    PREFLIGHT_KINDS,
    Decision,
    NeedsInfo,
    RequirementResult,
    Status,
    evaluate,
    find_banned_wording,
    load_document_rules,
    load_journey,
    load_messages,
)

module = sys.modules["manzoor_agents.preflight"]  # the package exports the function by this name
PACK_DIR = JOURNEYS_DIR / "gst_registration_proprietorship"
JOURNEY = load_journey(PACK_DIR)
MESSAGES = load_messages(PACK_DIR, JOURNEY)
RULES = load_document_rules(PACK_DIR, JOURNEY)
PACK = PreflightPack(MESSAGES, RULES, JOURNEY.preflight_priorities)
UNMARKED = PreflightPack(MESSAGES, RULES)  # no preflight_priority marks: rulebook order
LEGIBLE_CITE = "CBIC Instruction 03/2025, para 8(v)(a)"
NAMES = ("Ramesh", "Mohan", "रमेश", "मोहन")
NOT_TO_BE_ASKED = (VerdictKind.SHOULD_NOT_BE_SOUGHT, VerdictKind.QUERY_SHOULD_NOT_BE_RAISED)


@dataclass(frozen=True)
class Record:
    verdict: str
    findings: tuple[tuple[str, str | None], ...] = ()


ANSWER_FACTS = {
    "premises_type": [
        "owned_by_applicant",
        "rented_or_leased",
        "owned_by_spouse_or_relative_or_other",
        "shared",
    ],
    "rent_agreement_available": [True, False],
    "utility_in_applicant_name": [True, False],
    "rent_agreement_registered": [True, False],
    "in_sez": [True, False],
}
COMBINATIONS = [dict(zip(ANSWER_FACTS, v, strict=True)) for v in product(*ANSWER_FACTS.values())]
# Every document verdict state a stored check can be in, with typical findings.
STATES = {
    "OK": Record("OK"),
    "FIX name": Record("FIX", (("name_missing", "owner_name"),)),
    "FIX type": Record("FIX", (("wrong_type", None),)),
    "FIX legible": Record("FIX", (("not_legible", None),)),
    "CHECK date": Record("CHECK", (("old_date", None),)),
    "CHECK spelling": Record("CHECK", (("name_spelling", "applicant_name"),)),
    "CHECK unclear": Record("CHECK", (("maybe_unclear", None),)),
    "CHECK small": Record("CHECK", (("doc_small", None),)),
    "ASK_CA": Record("ASK_CA", (("instructions_in_document", None), ("name_missing", None))),
}
RENTED = {
    "premises_type": "rented_or_leased",
    "rent_agreement_available": True,
    "utility_in_applicant_name": False,
    "rent_agreement_registered": False,
    "in_sez": False,
}
SPOUSE = {"premises_type": "owned_by_spouse_or_relative_or_other", "in_sez": False}


def decide(facts) -> Decision:
    result = evaluate(facts, JOURNEY)
    assert isinstance(result, Decision)
    return result


def checkable(decision: Decision) -> list[str]:
    return [
        r.requirement_id
        for r in decision.requirements
        if r.status is Status.CONFIRMED and r.requirement_id in RULES
    ]


def by_id(items) -> dict[str, PreflightItem]:
    return {item.item_id: item for item in items}


# ---- every answer combination, every check state --------------------------------------------


@pytest.mark.parametrize("state", [None, *STATES], ids=lambda s: s or "no uploads")
def test_every_combination_has_cited_loading_clean_items(state) -> None:
    for facts in COMBINATIONS:
        decision = decide(facts)
        checks = {} if state is None else dict.fromkeys(checkable(decision), STATES[state])
        items = preflight(decision, checks, PACK)
        assert [i.kind for i in items] == sorted(
            (i.kind for i in items), key=list(PreflightKind).index
        )  # grouped, in kind order
        for item in items:
            assert item.cite and item.cite.startswith("CBIC Instruction 03/2025, para "), item
            for lang in LANGS:
                text = item_text(item, MESSAGES, lang)
                assert text and "{" not in text
                for value in (text, *(() if item.reply is None else (item.reply.text,))):
                    assert find_banned_wording(value, notice=True) == [], value
                    assert find_banned_wording(value, document=True) == [], value
                    assert not any(name in value for name in NAMES)
        for lang in LANGS:
            said = summary(items, MESSAGES, lang)
            assert "/" not in said and find_banned_wording(said, notice=True) == []
            assert "%" not in said


def test_every_new_text_is_clean_speakable_and_says_could_not_will() -> None:
    for key, text in MESSAGES.preflight.items():
        for lang in LANGS:
            value = getattr(text, lang)
            assert "/" not in value, (key, lang)
            assert find_banned_wording(value, notice=True) == [], (key, lang)
            assert find_banned_wording(value, document=True) == [], (key, lang)
            lower = value.lower()
            for prediction in ("will reject", "will be rejected", "will approve", "reject"):
                assert prediction not in lower, (key, lang)
            assert "%" not in value and not any(name in value for name in NAMES)


# ---- WILL_LIKELY_BE_ASKED, MAY_BE_ASKED, ASK_CA -----------------------------------------------


def test_a_missing_upload_will_likely_be_asked_with_its_clause() -> None:
    decision = decide(RENTED)
    items = by_id(preflight(decision, {}, PACK))
    missing = items["identity_proof_lessor"]
    assert missing == PreflightItem(
        PreflightKind.WILL_LIKELY_BE_ASKED,
        "identity_proof_lessor",
        (),
        "preflight.missing",
        "CBIC Instruction 03/2025, para 6A(iib)",
    )
    assert {i.kind for i in items.values() if i.item_id in checkable(decision)} == {
        PreflightKind.WILL_LIKELY_BE_ASKED
    }


def test_ramesh_rented_old_receipt_and_no_id() -> None:
    """The screenshot case: agreement OK, receipt five years old, ID not uploaded."""
    checks = {
        "rent_or_lease_agreement": Record("OK"),
        "ownership_proof_lessor": Record("CHECK", (("old_date", None),)),
    }
    items = preflight(decide(RENTED), checks, PACK)
    assert [(i.kind, i.item_id, i.finding_codes, i.cite) for i in items] == [
        (
            PreflightKind.WILL_LIKELY_BE_ASKED,
            "identity_proof_lessor",
            (),
            "CBIC Instruction 03/2025, para 6A(iib)",
        ),
        (
            PreflightKind.MAY_BE_ASKED,
            "ownership_proof_lessor",
            ("old_date",),
            RULES["ownership_proof_lessor"].cite,  # the document check's own cite
        ),
        (
            PreflightKind.ASK_CA,
            "original_physical_copies",
            (),
            MESSAGES.explanations[
                next(
                    r.explanation_key
                    for r in decide(RENTED).requirements
                    if r.requirement_id == "original_physical_copies"
                )
            ].cite,
        ),
    ]
    assert summary(items, MESSAGES, "hi") == (
        "Jin baaton par officer pooch sakte hain: 2.\nJin par kisi CA se baat karein: 1."
    )


@pytest.mark.parametrize(
    ("record", "kind", "text_key", "cite"),
    [
        (STATES["FIX name"], PreflightKind.WILL_LIKELY_BE_ASKED, "preflight.fix", None),
        (STATES["FIX type"], PreflightKind.WILL_LIKELY_BE_ASKED, "preflight.fix", None),
        (STATES["FIX legible"], PreflightKind.WILL_LIKELY_BE_ASKED, "preflight.fix", LEGIBLE_CITE),
        (STATES["CHECK date"], PreflightKind.MAY_BE_ASKED, "preflight.check", None),
        (STATES["CHECK spelling"], PreflightKind.MAY_BE_ASKED, "preflight.check", None),
        (STATES["CHECK unclear"], PreflightKind.MAY_BE_ASKED, "preflight.check", None),
        (STATES["CHECK small"], PreflightKind.MAY_BE_ASKED, "preflight.check", None),
        (STATES["ASK_CA"], PreflightKind.ASK_CA, "documents.verdicts.ASK_CA", None),
    ],
)
def test_each_check_verdict_goes_to_its_kind_with_the_document_checks_cite(
    record, kind, text_key, cite
) -> None:
    item = by_id(preflight(decide(RENTED), {"ownership_proof_lessor": record}, PACK))[
        "ownership_proof_lessor"
    ]
    assert (item.kind, item.text_key) == (kind, text_key)
    assert item.finding_codes == tuple(code for code, _ in record.findings)
    assert item.cite == (cite or RULES["ownership_proof_lessor"].cite)


def test_an_ok_check_shows_nothing_for_that_upload() -> None:
    items = by_id(preflight(decide(RENTED), {"ownership_proof_lessor": Record("OK")}, PACK))
    assert "ownership_proof_lessor" not in items


def test_uploads_the_check_does_not_cover_are_ask_ca() -> None:
    no_agreement = {**RENTED, "rent_agreement_available": False}
    items = by_id(preflight(decide(no_agreement), {}, PACK))
    for requirement in ("affidavit_no_agreement", "possession_proof_applicant"):
        item = items[requirement]
        assert (item.kind, item.text_key) == (PreflightKind.ASK_CA, "documents.tips.not_checked")
        assert item.cite == "CBIC Instruction 03/2025, para 6A(v)"
    sez = by_id(preflight(decide({**RENTED, "in_sez": True}), {}, PACK))
    assert sez["sez_government_documents"].kind is PreflightKind.ASK_CA


def test_cbic_unclear_items_are_ask_ca_with_their_explanation() -> None:
    decision = decide(RENTED)
    unclear = [r for r in decision.requirements if r.status is Status.UNRESOLVED]
    items = by_id(preflight(decision, {}, PACK))
    assert unclear
    for row in unclear:
        item = items[row.requirement_id]
        assert item.kind is PreflightKind.ASK_CA
        assert item.text_key == f"explanations.{row.explanation_key}"
        assert item.cite == MESSAGES.explanations[row.explanation_key].cite


def test_a_conditional_item_and_a_requirement_no_rule_matched_are_ask_ca() -> None:
    rows = (
        RequirementResult(
            "consent_letter", Status.CONDITIONAL, "consent_letter.iii.required", "r", None
        ),
        RequirementResult(
            "rent_or_lease_agreement", Status.UNRESOLVED, None, None, None, NO_RULE_MATCHED
        ),
    )
    items = preflight(Decision(rows, ()), {}, PACK)
    assert [(i.kind, i.text_key, i.cite) for i in items] == [
        (
            PreflightKind.ASK_CA,
            "explanations.consent_letter.iii.required",
            "CBIC Instruction 03/2025, para 6A(iii)",
        ),
        (PreflightKind.ASK_CA, "documents.verdicts.ASK_CA", None),  # nothing to cite
    ]


# ---- SHOULD_NOT_BE_ASKED: the notice checker's own verdicts --------------------------------


def notice_verdicts(decision: Decision) -> list:
    rows = [r for r in decision.requirements if r.status is Status.INAPPLICABLE]
    demands = [Demand("q", DemandKind.DOCUMENT, r.requirement_id) for r in rows]
    return [v for v in check_notice(demands, decision).verdicts if v.kind in NOT_TO_BE_ASKED]


def marked_first(verdicts: list) -> list:
    """The notice checker's verdicts with preflight_priority-marked rules first, then the rest
    in rulebook order (written out here, not taken from preflight.py)."""
    marks = JOURNEY.preflight_priorities
    marked = [v for v in verdicts if v.requirement.rule_id in marks]
    marked.sort(key=lambda v: marks[v.requirement.rule_id])
    return marked + [v for v in verdicts if v.requirement.rule_id not in marks]


def test_should_not_be_asked_is_exactly_what_the_notice_checker_says() -> None:
    for facts in COMBINATIONS:
        decision = decide(facts)
        items = [
            i for i in preflight(decision, {}, PACK) if i.kind is PreflightKind.SHOULD_NOT_BE_ASKED
        ]
        expected = marked_first(notice_verdicts(decision))[: module.MAX_SHOULD_NOT_BE_ASKED]
        assert [i.item_id for i in items] == [v.requirement.requirement_id for v in expected]
        for item, verdict in zip(items, expected, strict=True):
            report = check_notice([Demand("Please upload it.", "document", item.item_id)], decision)
            (one,) = report.verdicts
            assert one.kind in NOT_TO_BE_ASKED  # the same rule
            (shown,) = render_notice(report, MESSAGES, "hi").verdicts
            assert shown.cites == (item.cite,)  # the same cite
            assert item.text_key == f"explanations.{verdict.requirement.explanation_key}"
            draft = draft_reply(NoticeReport((verdict,)), decision, MESSAGES, "en")
            (line,) = [line for line in draft.letter_lines if line.item is not None]
            assert line.text == f"Item 1: {item.reply.text}" and item.reply.cites == line.cites
            assert item.reply.text.startswith("It is respectfully submitted")


def not_to_be_asked(decision: Decision, pack: PreflightPack = PACK) -> list[PreflightItem]:
    return [i for i in preflight(decision, {}, pack) if i.kind is PreflightKind.SHOULD_NOT_BE_ASKED]


def test_the_spouse_path_shows_the_registered_rent_agreement_first() -> None:
    decision = decide(SPOUSE)
    assert len(notice_verdicts(decision)) == 8
    items = not_to_be_asked(decision)
    assert [i.item_id for i in items] == [
        "registered_rent_agreement_demand",  # preflight_priority 1
        "rent_or_lease_agreement",  # preflight_priority 2
        "ownership_proof_applicant",  # then rulebook order
    ]
    assert {i.cite for i in items} == {"CBIC Instruction 03/2025, para 6A(iii)"}
    assert "6A(iii)" in items[0].reply.text and "Item" not in items[0].reply.text


def test_without_marks_the_order_is_rulebook_order() -> None:
    assert [i.item_id for i in not_to_be_asked(decide(SPOUSE), UNMARKED)] == [
        "ownership_proof_applicant",
        "rent_or_lease_agreement",
        "ownership_proof_lessor",
    ]


def test_the_marks_are_exactly_the_two_chosen_rules() -> None:
    assert JOURNEY.preflight_priorities == {
        "registered_rent_agreement_demand.spouse": 1,
        "rent_or_lease_agreement.spouse": 2,
    }


def test_a_mark_only_reorders_never_adds_or_drops() -> None:
    decision = decide(SPOUSE)
    everything = PreflightPack(MESSAGES, RULES, JOURNEY.preflight_priorities)
    reversed_marks = PreflightPack(
        MESSAGES, RULES, {"ownership_proof_lessor.spouse": 1, "no_such_rule": 2}
    )
    assert [i.item_id for i in not_to_be_asked(decision, reversed_marks)][0] == (
        "ownership_proof_lessor"
    )
    for pack in (everything, reversed_marks, UNMARKED):
        ids = {i.item_id for i in not_to_be_asked(decision, pack)}
        assert ids <= {v.requirement.requirement_id for v in notice_verdicts(decision)}


def test_the_owned_path_shows_the_no_original_copies_query() -> None:
    owned = {**SPOUSE, "premises_type": "owned_by_applicant"}
    (item,) = [
        i for i in preflight(decide(owned), {}, PACK) if i.kind is PreflightKind.SHOULD_NOT_BE_ASKED
    ]
    assert item.item_id == "original_physical_copies"
    assert item.cite == "CBIC Instruction 03/2025, para 6A(i)"
    assert "original physical copies" in item.reply.text


# ---- refusals, texts, privacy ------------------------------------------------------------


@pytest.mark.parametrize(
    "turn",
    [
        SimpleNamespace(kind="CONFLICT"),
        NeedsInfo((), ()),
        Finished(SimpleNamespace(kind="CONFLICT"), (), {}),
        None,
    ],
)
def test_no_decision_no_preflight(turn) -> None:
    with pytest.raises(PreflightRefused, match="the pathway must be decided first"):
        preflight(turn, {}, PACK)


def test_a_finished_turn_is_read_for_its_decision() -> None:
    decision = decide(RENTED)
    finished = Finished(decision, (), {})
    assert preflight(finished, {}, PACK) == preflight(decision, {}, PACK)


def test_summary_counts_and_the_line_when_there_is_nothing() -> None:
    assert summary([], MESSAGES, "en") == "This check found nothing to point out."
    items = preflight(decide(SPOUSE), {}, PACK)
    assert summary(items, MESSAGES, "en") == "\n".join(
        [
            "Things the officer could ask about: 3.",
            "Things CBIC says should not be asked for: 3.",
            "Things to discuss with a CA: 1.",
        ]
    )
    assert summary(items, MESSAGES, "hi_deva").startswith("जिन बातों पर अधिकारी पूछ सकते हैं: 3।")


@pytest.mark.parametrize("call", [item_text, summary])
def test_an_unknown_language_is_refused(call) -> None:
    item = preflight(decide(RENTED), {}, PACK)[0]
    with pytest.raises(ValueError, match="lang must be one of"):
        call(item if call is item_text else [item], MESSAGES, "fr")


def test_the_kinds_are_one_list() -> None:
    assert tuple(PreflightKind) == PREFLIGHT_KINDS


def test_nothing_is_logged_and_no_llm_is_involved(caplog) -> None:
    caplog.set_level(logging.DEBUG)
    preflight(decide(RENTED), {"ownership_proof_lessor": STATES["CHECK date"]}, PACK)
    assert caplog.records == []
    assert "llm" not in preflight.__code__.co_varnames  # nothing to call
    assert not any("llm" in name.lower() for name in vars(module))
