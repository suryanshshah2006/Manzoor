"""The CA handoff brief (Step 18): deterministic, cited word for word, no LLM, nothing kept."""

import logging
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import product
from pathlib import Path
from types import MappingProxyType

import pytest

from manzoor_agents import (
    Asked,
    DocumentNames,
    Escalation,
    Finished,
    HandoffPack,
    HandoffRefused,
    IntakeAgent,
    NoticeRecord,
    build_handoff,
    notice_record,
)
from manzoor_agents.handoff import (
    DEMANDS,
    NOTICE_VERDICTS,
    QUERY_GROUNDS_CLAUSE,
    VERDICTS,
    NoticeLine,
    session_date,
)
from manzoor_agents.llm import FakeProvider
from manzoor_agents.notice import Demand, DemandKind, VerdictKind, check_notice
from manzoor_agents.reply import draft_reply
from manzoor_rules import (
    JOURNEYS_DIR,
    NO_RULE_MATCHED,
    Conflict,
    ConflictEntry,
    Decision,
    NeedsInfo,
    RequirementResult,
    Status,
    evaluate,
    find_banned_wording,
    load_clauses,
    load_document_rules,
    load_journey,
    load_messages,
)

REPO = Path(__file__).resolve().parents[2]
PACK_DIR = JOURNEYS_DIR / "gst_registration_proprietorship"
JOURNEY = load_journey(PACK_DIR)
MESSAGES = load_messages(PACK_DIR, JOURNEY)
RULES = load_document_rules(PACK_DIR, JOURNEY)
CLAUSES = load_clauses(PACK_DIR, JOURNEY)
PACK = HandoffPack(JOURNEY, MESSAGES, RULES, CLAUSES)
DAY = date(2026, 12, 30)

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
SPOUSE = {"premises_type": "owned_by_spouse_or_relative_or_other", "in_sez": False}
RENTED_UNREGISTERED = {
    "premises_type": "rented_or_leased",
    "rent_agreement_available": True,
    "utility_in_applicant_name": False,
    "rent_agreement_registered": False,
    "in_sez": False,
}
APP_NAME_FOOTER = "Prepared by Manzoor from the applicant's own answers."


@dataclass(frozen=True)
class Record:
    verdict: str
    findings: tuple[tuple[str, str | None], ...] = ()


# Each checkable upload gets the next of these, in turn.
RECORDS = (
    Record("OK"),
    Record("FIX", (("not_legible", None),)),
    Record("CHECK", (("old_date", None),)),
    Record("ASK_CA", (("instructions_in_document", None),)),
)


@dataclass
class Case:
    turn: object
    names: DocumentNames = field(default_factory=DocumentNames)
    checks: dict = field(default_factory=dict)
    preflight_run: bool = False
    notice: NoticeRecord | None = None
    started: date = DAY


def asked(answers: dict) -> dict:
    known: dict = {}
    while isinstance(result := evaluate(known, JOURNEY), NeedsInfo):
        known[result.next_fact.name] = answers[result.next_fact.name]
    return known


def finished(answers: dict) -> Finished:
    turn = IntakeAgent(JOURNEY, MESSAGES, FakeProvider([])).start(asked(answers))
    assert isinstance(turn, Finished) and isinstance(turn.result, Decision)
    return turn


def checkable(turn: Finished) -> list[str]:
    return [
        r.requirement_id
        for r in turn.result.requirements
        if r.status is Status.CONFIRMED and r.requirement_id in RULES
    ]


def a_notice(turn: Finished) -> NoticeRecord:
    """A notice that asks for every requirement of the journey, plus one unclear demand."""
    demands = [
        Demand(f"{n}. Please provide this.", DemandKind.DOCUMENT, r.requirement_id)
        for n, r in enumerate(turn.result.requirements, start=1)
    ]
    demands.append(Demand("Explain the business.", DemandKind.UNCLEAR))
    report = check_notice(demands, turn)
    return notice_record(report, draft_reply(report, turn, MESSAGES, "en"))


def full_case(turn: Finished, offset: int = 0) -> Case:
    checks = {rid: RECORDS[(i + offset) % len(RECORDS)] for i, rid in enumerate(checkable(turn))}
    names = DocumentNames("Ramesh Kumar", "Sunita Devi")
    return Case(turn, names, checks, True, a_notice(turn))


def every_case():
    for offset, combo in enumerate(COMBINATIONS):
        turn = finished(combo)
        yield Case(turn)
        yield full_case(turn, offset)
    for fact in ANSWER_FACTS:
        facts = {}
        yield Case(Escalation(fact, ("hmm", "pata nahi"), MappingProxyType(facts), "x"))


def sources_text() -> str:
    lines = (REPO / "docs" / "sources.md").read_text(encoding="utf-8").splitlines()
    return " ".join(" ".join(line.lstrip(">").strip() for line in lines).split())


def clean_of_quotes(text: str, brief) -> str:
    """The text without the verbatim clause texts (CBIC's own words may say "approval") and
    without the footer sentence that names the app."""
    for item in brief.open_items:
        for quote in item.quotes:
            text = text.replace(quote.text, " ")
    return text.replace(APP_NAME_FOOTER, " ")


def all_text(brief) -> str:
    parts = [brief.outcome, brief.source, brief.footer]
    parts += [f"{label} {name}" for label, name in brief.names]
    for item in brief.open_items:
        parts += [item.title, item.detail, *(q.clause + " " + q.text for q in item.quotes)]
    parts += [f"{f.question} {f.answer} {f.words or ''}" for f in brief.facts]
    parts += [
        f"{d.name} {d.status} {d.verdict or ''} {' '.join(d.findings)}" for d in brief.documents
    ]
    for group in brief.preflight or ():
        parts += [group.heading, *group.lines]
    parts += [*(brief.notice or ()), *(brief.reply or ())]
    return "\n".join(parts)


# ---- every case --------------------------------------------------------------------------


def test_the_brief_builds_for_every_case_with_cited_word_for_word_open_items(caplog) -> None:
    caplog.set_level(logging.DEBUG)
    sources = sources_text()
    seen = {"open": 0, "escalation": 0, "notice_ca": 0, "ask_ca_check": 0}
    for case in every_case():
        brief = build_handoff(case, PACK)
        for item in brief.open_items:
            assert item.quotes, item.title  # every open item has its paragraph
            for quote in item.quotes:
                assert quote.text == CLAUSES.texts[quote.clause]
                assert " ".join(quote.text.split()) in sources, quote.clause
        seen["open"] += len(brief.open_items)
        seen["escalation"] += isinstance(case.turn, Escalation)
        seen["notice_ca"] += any(i.title.startswith("Notice item") for i in brief.open_items)
        seen["ask_ca_check"] += any("document check says" in i.title for i in brief.open_items)
        text = clean_of_quotes(all_text(brief), brief)
        assert find_banned_wording(text, notice=True) == [], text
        assert brief.footer.endswith("Session date: 30 Dec 2026.")
    assert all(seen.values()), seen
    assert caplog.records == []  # nothing logged


def test_the_brief_never_holds_the_notice_text_or_an_id() -> None:
    for case in every_case():
        text = all_text(build_handoff(case, PACK))
        assert "Please provide this" not in text and "Explain the business" not in text
        assert not re.search(
            r"[A-Z]{5}\d{4}[A-Z]|\b\d{12}\b|\b\d{10}\b", text
        )  # PAN, Aadhaar, phone


# ---- a. why this came to you -------------------------------------------------------------


def test_ramesh_spouse_path_with_all_three_documents_and_the_preflight() -> None:
    turn = finished(SPOUSE)
    checks = {
        "consent_letter": Record("OK"),
        "identity_proof_consenter": Record("CHECK", (("old_date", None),)),
        "ownership_proof_consenter": Record("ASK_CA", (("instructions_in_document", None),)),
    }
    assert set(checks) == set(checkable(turn))
    case = Case(turn, DocumentNames("Ramesh Kumar", "Sunita Devi"), checks, True)
    brief = build_handoff(case, PACK)
    titles = [item.title for item in brief.open_items]
    assert any("document check says to ask a CA" in t for t in titles)
    (ask,) = [i for i in brief.open_items if "document check" in i.title]
    assert [q.clause for q in ask.quotes] == ["Para 6A(iii)"]
    text = MESSAGES.documents.findings["instructions_in_document"].en
    assert ask.detail == f"What the applicant was told: “{text}”"
    assert [d.status for d in brief.documents] == ["Uploaded and checked"] * 3
    assert [d.verdict for d in brief.documents] == [
        VERDICTS[checks[r].verdict] for r in checkable(turn)
    ]
    assert brief.counts == {"Uploaded and checked": 3}
    assert brief.preflight and brief.notice is None and brief.reply is None
    assert brief.names == (
        (
            "Applicant's name (as typed by the applicant, not checked against any record)",
            "Ramesh Kumar",
        ),
        (
            "Premises owner's name (as typed by the applicant, not checked against any record)",
            "Sunita Devi",
        ),
    )


def test_unresolved_rows_carry_their_explanation_and_paragraph() -> None:
    turn = finished(RENTED_UNREGISTERED)
    brief = build_handoff(Case(turn), PACK)
    rows = [r for r in turn.result.requirements if r.status is Status.UNRESOLVED]
    assert rows
    for row in rows:
        name = MESSAGES.notice.documents[row.requirement_id].en
        (item,) = [i for i in brief.open_items if i.title.lower().startswith(name.lower())]
        assert item.title[0].isupper()
        told = MESSAGES.explanations[row.explanation_key].text.en
        assert item.detail == f"What the applicant was told: “{told}”"
        assert [q.clause for q in item.quotes] == [row.source.clause]


def test_a_conditional_row_and_a_row_no_rule_matched() -> None:
    rule = next(r for r in JOURNEY.rules if r.requirement_id == "consent_letter")
    rows = (
        RequirementResult(
            "consent_letter", Status.CONDITIONAL, rule.explanation_key, rule.id, rule.source
        ),
        RequirementResult(
            "rent_or_lease_agreement", Status.UNRESOLVED, None, None, None, NO_RULE_MATCHED
        ),
    )
    brief = build_handoff(Case(Finished(Decision(rows, ()), (), {})), PACK)
    conditional, unmatched = brief.open_items
    assert conditional.title.endswith("The rules leave this CONDITIONAL")
    assert [q.clause for q in conditional.quotes] == [rule.source.clause]
    assert (
        unmatched.quotes == ()
        and unmatched.detail == "No rule of the journey covers this requirement."
    )


def test_an_upload_the_check_does_not_cover_is_an_open_item() -> None:
    rule = next(r for r in JOURNEY.rules if r.requirement_id == "consent_letter")
    rows = (
        RequirementResult(
            "consent_letter", Status.CONFIRMED, rule.explanation_key, rule.id, rule.source
        ),
    )
    pack = replace(PACK, documents={})
    brief = build_handoff(Case(Finished(Decision(rows, ()), (), {})), pack)
    (item,) = brief.open_items
    assert (
        item.title.endswith("no automatic check exists")
        and item.quotes[0].clause == rule.source.clause
    )
    assert [(d.status, d.verdict) for d in brief.documents] == [("Not checked by the app", None)]


def test_an_ask_ca_check_with_no_findings_says_so() -> None:
    turn = finished(SPOUSE)
    brief = build_handoff(Case(turn, checks={"consent_letter": Record("ASK_CA")}), PACK)
    (item,) = [i for i in brief.open_items if "document check" in i.title]
    assert item.detail == "Better shown to a CA."


def test_notice_needs_ca_items_cite_8v_or_the_rows_paragraph() -> None:
    turn = finished(RENTED_UNREGISTERED)
    unresolved = next(r for r in turn.result.requirements if r.status is Status.UNRESOLVED)
    lines = (
        NoticeLine("1", "unclear", VerdictKind.NEEDS_CA, None),
        NoticeLine("2", "unclear", VerdictKind.NEEDS_CA, unresolved.requirement_id),
        NoticeLine("3", "document", VerdictKind.NEEDS_CA, unresolved.requirement_id),
        NoticeLine("4", "document", VerdictKind.LISTED_DOCUMENT, "consent_letter"),
    )
    brief = build_handoff(
        Case(turn, notice=NoticeRecord(False, lines, "Letter.", (("Fill X", True),))), PACK
    )
    items = [i for i in brief.open_items if i.title.startswith("Notice item")]
    assert [[q.clause for q in i.quotes] for i in items] == [
        [QUERY_GROUNDS_CLAUSE],
        [QUERY_GROUNDS_CLAUSE, unresolved.source.clause],
        [unresolved.source.clause],
    ]
    assert items[2].detail.endswith("which the rules leave UNRESOLVED.")
    assert (
        brief.notice[0] == f"Item 1: {DEMANDS['unclear']}. {NOTICE_VERDICTS[VerdictKind.NEEDS_CA]}."
    )
    assert brief.notice[3].startswith("Item 4: Asks for a document (")
    assert brief.reply == ("Letter.", "To fill in (needs a CA): Fill X")


def test_a_notice_that_could_not_be_read_is_an_open_item() -> None:
    brief = build_handoff(Case(finished(SPOUSE), notice=NoticeRecord(escalated=True)), PACK)
    (item,) = [i for i in brief.open_items if "REG-03" in i.title]
    assert [q.clause for q in item.quotes] == [QUERY_GROUNDS_CLAUSE]
    assert brief.notice == ("The notice could not be read safely; it is listed above for the CA.",)
    assert brief.reply is None


def test_a_conflict_cites_every_disagreeing_rules_paragraph() -> None:
    rules = [r for r in JOURNEY.rules if r.requirement_id == "consent_letter"][:2]
    conflict = Conflict((ConflictEntry("consent_letter", tuple(r.id for r in rules)),), ())
    brief = build_handoff(Case(Finished(conflict, (), {"in_sez": False})), PACK)
    (item,) = brief.open_items
    assert item.title.endswith("the rules disagree")
    assert [q.clause for q in item.quotes] == list(dict.fromkeys(r.source.clause for r in rules))
    assert brief.documents == () and brief.counts == {}
    assert "no pathway was decided" in brief.outcome


def test_an_escalation_cites_the_paragraphs_that_use_that_fact_and_keeps_his_words() -> None:
    facts = MappingProxyType({"premises_type": "rented_or_leased"})
    turn = Escalation("utility_in_applicant_name", ("hmm", "pata nahi"), facts, "x")
    brief = build_handoff(Case(turn), PACK)
    (item,) = brief.open_items
    assert [q.clause for q in item.quotes] == ["Para 6A(iia)", "Para 6A(iib)"]
    *given, stuck = brief.facts
    assert [f.answer for f in given] == ["Rented or leased"] and given[0].words is None
    assert stuck.words == "“hmm” / “pata nahi”"
    assert stuck.question == MESSAGES.questions["utility_in_applicant_name"].text.en


def test_preflight_on_a_conflict_is_empty() -> None:
    conflict = Conflict((ConflictEntry("consent_letter", (JOURNEY.rules[0].id,)),), ())
    case = Case(Finished(conflict, (), {}), preflight_run=True)
    assert build_handoff(case, PACK).preflight == ()


def test_no_brief_while_a_question_is_open() -> None:
    with pytest.raises(HandoffRefused):
        build_handoff(Case(Asked("premises_type", "q?", None, {})), PACK)


def test_names_are_left_out_unless_typed() -> None:
    assert build_handoff(Case(finished(SPOUSE)), PACK).names == ()
    case = Case(finished(SPOUSE), DocumentNames(owner_name="Sunita Devi"))
    assert [n for _, n in build_handoff(case, PACK).names] == ["Sunita Devi"]


def test_session_date_is_written_out() -> None:
    assert session_date(date(2027, 1, 5)) == "5 Jan 2027"


def test_the_record_keeps_no_notice_text() -> None:
    record = a_notice(finished(SPOUSE))
    assert "Please provide" not in repr(record) and "Explain" not in repr(record)
    assert record.letter and record.lines[0].item == "1"


def test_every_text_is_nfc_clean_english() -> None:
    brief = build_handoff(full_case(finished(SPOUSE)), PACK)
    text = all_text(brief)
    assert unicodedata.normalize("NFC", text) == text
    assert not re.search(r"[\u0900-\u097F]", text)  # English only, for the CA


def test_his_words_are_shown_for_each_accepted_answer() -> None:
    turn = replace(finished(SPOUSE), evidence=MappingProxyType({"premises_type": "wife ke naam"}))
    premises, sez = build_handoff(Case(turn), PACK).facts
    assert premises.words == "“wife ke naam”" and sez.words is None
