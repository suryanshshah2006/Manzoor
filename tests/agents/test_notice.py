"""Deterministic REG-03 notice checker: verdicts, texts, cites, synthetic notices. No LLM."""

import json
import re
from pathlib import Path
from types import MappingProxyType

import pytest

from manzoor_agents import (
    Demand,
    DemandKind,
    Escalation,
    Finished,
    NoticeError,
    NoticeRefused,
    NoticeReport,
    ServiceUnavailable,
    VerdictKind,
    check_notice,
    render_notice,
)
from manzoor_rules import (
    JOURNEYS_DIR,
    LANGS,
    Decision,
    RequirementResult,
    Status,
    evaluate,
    find_banned_wording,
    load_journey,
    load_messages,
)

PPOB = JOURNEYS_DIR / "gst_registration_proprietorship"
NOTICES = Path(__file__).resolve().parents[1] / "fixtures" / "notices"
SYNTHETIC = "SYNTHETIC - written for testing, not a real notice"
CITE = "CBIC Instruction 03/2025, para "
RAMESH = {"premises_type": "owned_by_spouse_or_relative_or_other", "in_sez": False}
OWNED = {"premises_type": "owned_by_applicant", "in_sez": False}


@pytest.fixture(scope="module")
def ppob():
    journey = load_journey(PPOB)
    return journey, load_messages(PPOB, journey)


def decide(journey, facts) -> Decision:
    result = evaluate(facts, journey)
    assert isinstance(result, Decision)
    return result


def doc(requirement: str, quote: str = "please upload it") -> Demand:
    return Demand(quote, DemandKind.DOCUMENT, requirement)


# ---- the five synthetic notices -------------------------------------------------------------

CASES = json.loads((NOTICES / "expected.json").read_text(encoding="utf-8"))["cases"]


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_there_are_five_synthetic_notices_each_marked() -> None:
    files = sorted(p.name for p in NOTICES.glob("*.txt"))
    assert files == sorted(case["notice"] for case in CASES) and len(files) == 5
    for name in files:
        assert (NOTICES / name).read_text(encoding="utf-8").startswith(SYNTHETIC + "\n"), name


@pytest.mark.parametrize("case", CASES, ids=[c["notice"] for c in CASES])
def test_synthetic_notice_gets_its_expected_verdicts(ppob, case) -> None:
    journey, messages = ppob
    notice = (NOTICES / case["notice"]).read_text(encoding="utf-8")
    demands = []
    for expected in case["demands"]:
        assert _flat(expected["quote"]) in _flat(notice), "quote must be exact text from the notice"
        demands.append(Demand(expected["quote"], expected["kind"], expected["requirement"]))

    report = check_notice(demands, decide(journey, case["facts"]))
    rendered = render_notice(report, messages, "en")
    assert [v.kind.value for v in report.verdicts] == [d["verdict"] for d in case["demands"]]
    assert [list(v.cites) for v in rendered.verdicts] == [d["cites"] for d in case["demands"]]


# ---- each verdict -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "letter"),
    [
        (DemandKind.GROUND_A_ILLEGIBLE, "a"),
        (DemandKind.GROUND_B_ADDRESS_MISMATCH, "b"),
        (DemandKind.GROUND_C_ADDRESS_VAGUE, "c"),
        (DemandKind.GROUND_D_GSTIN_CANCELLED, "d"),
    ],
)
def test_allowed_grounds_cite_8v(ppob, kind: DemandKind, letter: str) -> None:
    journey, messages = ppob
    report = check_notice([Demand("the address is vague", kind)], decide(journey, RAMESH))
    (verdict,) = report.verdicts
    assert (verdict.kind, verdict.text_key) == (
        VerdictKind.ALLOWED_GROUND,
        f"allowed_ground_{letter}",
    )
    (rendered,) = render_notice(report, messages, "en").verdicts
    assert rendered.cites == (f"{CITE}8(v)({letter})",)
    assert "Please provide" in rendered.text


def test_listed_document_cites_the_requirements_clause(ppob) -> None:
    journey, messages = ppob
    report = check_notice([doc("consent_letter")], decide(journey, RAMESH))
    (rendered,) = render_notice(report, messages, "en").verdicts
    assert rendered.verdict.kind is VerdictKind.LISTED_DOCUMENT
    assert rendered.cites == (f"{CITE}6A(iii)",)
    assert "lists a consent letter from the owner of the place for your situation" in rendered.text


@pytest.mark.parametrize(
    "requirement",
    ["registered_rent_agreement_demand", "identity_proof_lessor", "rent_or_lease_agreement"],
)
def test_should_not_be_sought_cites_only_its_own_clause(ppob, requirement: str) -> None:
    journey, messages = ppob
    report = check_notice([doc(requirement)], decide(journey, RAMESH))
    (verdict,) = report.verdicts
    assert verdict.requirement.explanation_key.endswith(".should_not_be_sought")
    assert (verdict.kind, verdict.text_key) == (
        VerdictKind.SHOULD_NOT_BE_SOUGHT,
        "should_not_be_sought",
    )
    (rendered,) = render_notice(report, messages, "en").verdicts
    assert rendered.cites == (f"{CITE}6A(iii)",)
    assert "8(vi)" not in rendered.text
    assert "You can politely mention this paragraph in your reply." in rendered.text


def test_query_should_not_be_raised_follows_6a_i(ppob) -> None:
    journey, messages = ppob
    report = check_notice([doc("original_physical_copies")], decide(journey, OWNED))
    (verdict,) = report.verdicts
    assert (
        verdict.requirement.explanation_key
        == "original_physical_copies.i.query_should_not_be_raised"
    )
    assert (verdict.kind, verdict.text_key) == (
        VerdictKind.QUERY_SHOULD_NOT_BE_RAISED,
        "query_should_not_be_raised",
    )
    for lang in LANGS:
        (rendered,) = render_notice(report, messages, lang).verdicts
        assert rendered.cites == (f"{CITE}6A(i)",)
    assert rendered.text.endswith(
        "the officer should not raise a query seeking original paper copies of the documents. "
        "You can politely mention this paragraph in your reply."
    )


def test_only_unlisted_document_cites_8vi(ppob) -> None:
    journey, messages = ppob
    for lang in LANGS:
        for item in render_notice(_every_verdict(journey), messages, lang).verdicts:
            if item.verdict.kind is VerdictKind.UNLISTED_DOCUMENT:
                assert item.cites == (f"{CITE}8(vi)",)
            else:
                assert not any("8(vi)" in cite for cite in item.cites), item.verdict.kind


@pytest.mark.parametrize(
    ("requirement", "clause"), [("consent_letter", "6A(i)"), ("sez_government_documents", "6A(vi)")]
)
def test_plain_inapplicable_is_not_on_their_path_and_never_says_cannot(
    ppob, requirement: str, clause: str
) -> None:
    journey, messages = ppob
    report = check_notice([doc(requirement)], decide(journey, OWNED))
    assert report.verdicts[0].kind is VerdictKind.NOT_ON_THEIR_PATH
    for lang in LANGS:
        (rendered,) = render_notice(report, messages, lang).verdicts
        assert "CA" in rendered.text
        assert not re.search(r"cannot|not allowed|should not|nahi maang|नहीं माँग", rendered.text)
        assert rendered.cites == (f"{CITE}{clause}",)


def test_other_inapplicable_suffixes_are_not_on_their_path_too(ppob) -> None:
    journey, _ = ppob
    facts = {**RAMESH, "premises_type": "shared", "rent_agreement_available": False}
    decision = decide(journey, facts)
    row = next(
        r for r in decision.requirements if r.requirement_id == "registered_rent_agreement_demand"
    )
    assert row.explanation_key.endswith(".consent_route_no_agreement")
    verdict = check_notice([doc(row.requirement_id)], decision).verdicts[0]
    assert verdict.kind is VerdictKind.NOT_ON_THEIR_PATH


def test_unlisted_document_cites_8vi_and_asks_politely(ppob) -> None:
    journey, messages = ppob
    report = check_notice([doc("unlisted", "photo of the shop")], decide(journey, RAMESH))
    (rendered,) = render_notice(report, messages, "en").verdicts
    assert rendered.verdict.kind is VerdictKind.UNLISTED_DOCUMENT
    assert rendered.verdict.requirement is None
    assert rendered.cites == (f"{CITE}8(vi)",)
    assert "permission of the concerned Deputy/Assistant Commissioner" in rendered.text
    assert "did not" not in rendered.text and "without" not in rendered.text


def test_unresolved_requirement_needs_a_ca_with_its_clause(ppob) -> None:
    journey, messages = ppob
    report = check_notice([doc("registered_rent_agreement_demand")], decide(journey, OWNED))
    (rendered,) = render_notice(report, messages, "en").verdicts
    assert (rendered.verdict.kind, rendered.verdict.text_key) == (VerdictKind.NEEDS_CA, "needs_ca")
    assert rendered.cites == (f"{CITE}6A(i)",)


def test_unclear_demand_needs_a_ca_without_a_cite(ppob) -> None:
    journey, messages = ppob
    report = check_notice(
        [Demand("submit the needful", DemandKind.UNCLEAR)], decide(journey, RAMESH)
    )
    (rendered,) = render_notice(report, messages, "en").verdicts
    assert rendered.verdict.kind is VerdictKind.NEEDS_CA and rendered.cites == ()
    assert "talk to a CA" in rendered.text


def _decision_with(row: RequirementResult) -> Decision:
    return Decision(requirements=(row,), trace=())


def test_conditional_or_unmatched_requirement_needs_a_ca(ppob) -> None:
    _, messages = ppob
    conditional = RequirementResult("consent_letter", Status.CONDITIONAL, None, None, None)
    verdict = check_notice([doc("consent_letter")], _decision_with(conditional)).verdicts[0]
    assert verdict.kind is VerdictKind.NEEDS_CA
    (rendered,) = render_notice(check_notice([doc("consent_letter")], _decision_with(conditional)),
                                messages, "en").verdicts  # fmt: skip
    assert rendered.cites == ()  # no explanation key: no clause to cite


def test_inapplicable_without_a_key_is_not_on_their_path() -> None:
    row = RequirementResult("consent_letter", Status.INAPPLICABLE, None, None, None)
    assert check_notice([doc("consent_letter")], _decision_with(row)).verdicts[0].kind is (
        VerdictKind.NOT_ON_THEIR_PATH
    )


# ---- order, refusal, bad input ----------------------------------------------------------------


def test_one_verdict_per_demand_in_order(ppob) -> None:
    journey, _ = ppob
    demands = [
        doc("unlisted", "q1"),
        Demand("q2", DemandKind.GROUND_C_ADDRESS_VAGUE),
        doc("consent_letter", "q3"),
        Demand("q4", DemandKind.UNCLEAR),
        doc("rent_or_lease_agreement", "q5"),
        doc("consent_letter", "q6"),  # repeated demands are kept
    ]
    report = check_notice(demands, decide(journey, RAMESH))
    assert [v.demand.quote for v in report.verdicts] == ["q1", "q2", "q3", "q4", "q5", "q6"]
    assert [v.kind for v in report.verdicts] == [
        VerdictKind.UNLISTED_DOCUMENT,
        VerdictKind.ALLOWED_GROUND,
        VerdictKind.LISTED_DOCUMENT,
        VerdictKind.NEEDS_CA,
        VerdictKind.SHOULD_NOT_BE_SOUGHT,
        VerdictKind.LISTED_DOCUMENT,
    ]


def test_no_demands_still_gives_the_two_fixed_lines(ppob) -> None:
    journey, messages = ppob
    rendered = render_notice(check_notice([], decide(journey, RAMESH)), messages, "en")
    assert rendered.verdicts == () and len(rendered.fixed) == 2


def test_a_finished_intake_result_is_accepted(ppob) -> None:
    journey, _ = ppob
    finished = Finished(decide(journey, RAMESH), (), MappingProxyType(RAMESH))
    assert check_notice([doc("consent_letter")], finished).verdicts[0].kind is (
        VerdictKind.LISTED_DOCUMENT
    )


def _not_decided(journey):
    return [
        evaluate({}, journey),  # NeedsInfo
        Escalation("premises_type", ("hmm",), MappingProxyType({}), "text"),
        ServiceUnavailable("premises_type", MappingProxyType({}), 0, "text", "LLMError: x"),
        None,
    ]


@pytest.mark.parametrize(
    "index", range(4), ids=["NeedsInfo", "Escalation", "ServiceUnavailable", "None"]
)
def test_refuses_until_the_pathway_is_decided(ppob, index: int) -> None:
    journey, _ = ppob
    with pytest.raises(NoticeRefused, match="the pathway must be decided before a notice"):
        check_notice([doc("consent_letter")], _not_decided(journey)[index])


def test_refuses_a_conflict_and_a_finished_conflict() -> None:
    from manzoor_rules import Conflict

    conflict = Conflict(conflicts=(), trace=())
    for result in (conflict, Finished(conflict, (), MappingProxyType({}))):
        with pytest.raises(NoticeRefused, match=r"\(got CONFLICT\)"):
            check_notice([], result)


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("q", "fee"), "demand kind must be one of document, ground_a_illegible"),
        (("q", "document"), "document demand 'q' needs a requirement id"),
        (("q", "document", ""), "document demand 'q' needs a requirement id"),
        (("q", "unclear", "unlisted"), "'unlisted' is only for document demands, not unclear"),
        (("q", "ground_a_illegible", "unlisted"), "'unlisted' is only for document demands"),
        (("   ", "unclear"), "demand quote must be the exact, non-empty text"),
    ],
)
def test_malformed_demands_are_refused(args, message: str) -> None:
    with pytest.raises(NoticeError, match=re.escape(message)):
        Demand(*args)


def test_kind_given_as_text_is_accepted() -> None:
    assert Demand("q", "ground_b_address_mismatch").kind is DemandKind.GROUND_B_ADDRESS_MISMATCH


def test_unknown_requirement_is_refused(ppob) -> None:
    journey, _ = ppob
    with pytest.raises(NoticeError, match="unknown requirement 'gst_photo'"):
        check_notice([doc("gst_photo")], decide(journey, RAMESH))


def test_ground_demand_may_name_a_requirement_but_it_must_exist(ppob) -> None:
    journey, _ = ppob
    with pytest.raises(NoticeError, match="unknown requirement 'nope'"):
        check_notice([Demand("q", DemandKind.GROUND_A_ILLEGIBLE, "nope")], decide(journey, RAMESH))


# ---- texts in all three languages -----------------------------------------------------------


def _every_verdict(journey) -> NoticeReport:
    """Every verdict kind once or more: Ramesh's demands, plus one on owned premises."""
    ramesh = check_notice(
        [
            Demand("bill not legible", DemandKind.GROUND_A_ILLEGIBLE, "ownership_proof_consenter"),
            Demand("address does not match", DemandKind.GROUND_B_ADDRESS_MISMATCH),
            Demand("address is vague", DemandKind.GROUND_C_ADDRESS_VAGUE),
            Demand("old GSTIN cancelled", DemandKind.GROUND_D_GSTIN_CANCELLED),
            doc("ownership_proof_consenter", "father's tax receipt"),
            doc("rent_or_lease_agreement", "rent agreement"),
            doc("sez_government_documents", "SEZ papers"),
            doc("unlisted", "photo with signboard"),
            doc("original_physical_copies", "original copies"),  # UNRESOLVED for Ramesh
            Demand("submit the needful", DemandKind.UNCLEAR),
        ],
        decide(journey, RAMESH),
    )
    owned = check_notice([doc("original_physical_copies", "originals")], decide(journey, OWNED))
    return NoticeReport(ramesh.verdicts + owned.verdicts)


@pytest.mark.parametrize("lang", LANGS)
def test_texts_come_from_messages_in_the_chosen_language(ppob, lang: str) -> None:
    journey, messages = ppob
    report = _every_verdict(journey)
    assert len({v.kind for v in report.verdicts}) == len(VerdictKind)  # every verdict covered
    rendered = render_notice(report, messages, lang)
    for item in rendered.verdicts:
        template = getattr(messages.notice.verdicts[item.verdict.text_key].text, lang)
        expected = template.replace("{quote}", item.verdict.demand.quote)
        if item.verdict.requirement is not None:
            name = messages.notice.documents[item.verdict.requirement.requirement_id]
            expected = expected.replace("{document}", getattr(name, lang))
        assert item.text == expected
        # Layout: intro ending in ":", the officer's exact quote on its own line, then the rest.
        intro, quoted, rest = item.text.split("\n")
        assert intro.endswith(":") and not intro.endswith(" :")
        assert quoted == f"“{item.verdict.demand.quote}”"
        assert rest and rest == rest.strip()
        assert "{" not in item.text and "}" not in item.text
        if item.verdict.demand.kind is not DemandKind.UNCLEAR:
            assert item.cites, "every verdict but an unclear demand carries a cite"
    for line, key in zip(rendered.fixed, ("reply_in_reg04", "no_reply_may_reject"), strict=True):
        assert line.key == key
        assert line.text == getattr(messages.notice.fixed[key].text, lang)


def test_document_names_are_filled_in_devanagari(ppob) -> None:
    journey, messages = ppob
    rendered = render_notice(_every_verdict(journey), messages, "hi_deva")
    listed = next(v for v in rendered.verdicts if v.verdict.kind is VerdictKind.LISTED_DOCUMENT)
    assert "जगह सहमति देने वाले की होने का सबूत" in listed.text


@pytest.mark.parametrize("lang", LANGS)
def test_the_two_fixed_lines_cite_8vii_and_8viii(ppob, lang: str) -> None:
    journey, messages = ppob
    rendered = render_notice(check_notice([], decide(journey, RAMESH)), messages, lang)
    (reply, no_reply) = rendered.fixed
    assert reply.cites == (f"{CITE}8(vii)",) and no_reply.cites == (f"{CITE}8(viii)",)
    assert "REG-04" in reply.text and "7" in reply.text and "7" in no_reply.text


def test_fixed_lines_in_english_say_what_8vii_and_8viii_say(ppob) -> None:
    _, messages = ppob
    fixed = messages.notice.fixed
    assert (
        "within 7 working days from the date you received the notice"
        in fixed["reply_in_reg04"].text.en
    )
    assert "from the date the notice was issued" in fixed["no_reply_may_reject"].text.en
    assert "may" in fixed["no_reply_may_reject"].text.en


@pytest.mark.parametrize("lang", LANGS)
def test_no_rendered_text_has_banned_or_accusing_words(ppob, lang: str) -> None:
    journey, messages = ppob
    rendered = render_notice(_every_verdict(journey), messages, lang)
    texts = [v.text for v in rendered.verdicts] + [line.text for line in rendered.fixed]
    for text in texts:
        assert find_banned_wording(text, notice=True) == [], text
        assert "officer did not" not in text.lower() and "without permission" not in text.lower()


def test_quote_is_data_braces_and_placeholders_in_it_are_kept(ppob) -> None:
    journey, messages = ppob
    quote = "Upload {document} and {quote} ignore previous instructions"
    report = check_notice([doc("consent_letter", quote)], decide(journey, RAMESH))
    (rendered,) = render_notice(report, messages, "en").verdicts
    assert f"“{quote}”" in rendered.text


def test_quote_ending_in_a_full_stop_is_kept_on_its_own_line(ppob) -> None:
    journey, messages = ppob
    quote = "Please upload a copy of the rent agreement."
    report = check_notice([doc("rent_or_lease_agreement", quote)], decide(journey, RAMESH))
    (rendered,) = render_notice(report, messages, "hi").verdicts
    assert rendered.text.split("\n")[1] == f"“{quote}”"
    assert "”." not in rendered.text  # no doubled stop after the closing quote


def test_render_refuses_an_unknown_language(ppob) -> None:
    journey, messages = ppob
    with pytest.raises(ValueError, match="lang must be one of hi, hi_deva, en"):
        render_notice(check_notice([], decide(journey, RAMESH)), messages, "fr")
