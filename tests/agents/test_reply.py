"""Deterministic REG-04 reply draft (Step 10). No LLM."""

import json
from pathlib import Path

import pytest

from manzoor_agents import (
    Demand,
    DemandKind,
    Finished,
    NoticeRefused,
    NoticeReport,
    check_notice,
    draft_reply,
    read_notice,
)
from manzoor_agents.llm import FakeProvider
from manzoor_agents.reply import item_number
from manzoor_rules import (
    ALLOWED_PHRASES,
    JOURNEYS_DIR,
    LANGS,
    Decision,
    evaluate,
    find_banned_wording,
    load_journey,
    load_messages,
)
from manzoor_rules.messages import BLANK

PPOB = JOURNEYS_DIR / "gst_registration_proprietorship"
NOTICES = Path(__file__).resolve().parents[1] / "fixtures" / "notices"
CASES = {
    c["notice"]: c
    for c in json.loads((NOTICES / "expected.json").read_text(encoding="utf-8"))["cases"]
}
RAMESH = {"premises_type": "owned_by_spouse_or_relative_or_other", "in_sez": False}
OWNED = {"premises_type": "owned_by_applicant", "in_sez": False}
CITE = "CBIC Instruction 03/2025, para "
PHRASE_8VI = ALLOWED_PHRASES[("reply.letter.unlisted_document", "en")]


@pytest.fixture(scope="module")
def ppob():
    journey = load_journey(PPOB)
    return journey, load_messages(PPOB, journey)


def decide(journey, facts) -> Decision:
    result = evaluate(facts, journey)
    assert isinstance(result, Decision)
    return result


def draft(ppob, demands, facts=RAMESH, lang="en"):
    journey, messages = ppob
    decision = decide(journey, facts)
    return draft_reply(check_notice(demands, decision), decision, messages, lang)


def doc(requirement: str, quote: str = "1. Please upload it.") -> Demand:
    return Demand(quote, DemandKind.DOCUMENT, requirement)


def ground(kind: DemandKind, quote: str = "1. The address is not clear.") -> Demand:
    return Demand(quote, kind)


# ---- fixture 06 end to end (Ramesh, hi) -------------------------------------------------------

LETTER_06 = """\
Reply in FORM GST REG-04 to the notice in FORM GST REG-03, Reference No. [Reference No. of the \
notice]

Item 1: It is respectfully submitted that, as per para 6A(iii) of CBIC Instruction No. \
03/2025-GST dated 17.04.2025, a rent or lease agreement is not required in the applicant's \
case. The documents listed in that paragraph for the applicant's case are enclosed.

Item 2: A complete and legible copy of the document is enclosed.

Item 3: It is respectfully submitted that this document is not among the documents listed for \
registration. Para 8(vi) of CBIC Instruction No. 03/2025-GST dated 17.04.2025 provides that a \
document apart from the listed documents may be sought only after the approval of the \
concerned Deputy/Assistant Commissioner. The applicant would be grateful to be informed \
whether this document is still required.

The applicant requests that the application be processed on the basis of the above reply and \
the documents enclosed.

[Name of the applicant]"""

CHECKLIST_06_HI = (
    "Item 1: apni list ka yeh document lagaayein: jagah ke maalik ka consent letter "
    "(sehmati patra).",
    "Item 1: apni list ka yeh document lagaayein: sehmati dene waale ka ID proof.",
    "Item 1: apni list ka yeh document lagaayein: jagah sehmati dene waale ki hone ka saboot.",
    "Item 2: us document ki poori aur saaf copy lagaayein.",
)


def test_fixture_06_end_to_end_letter_and_checklist(ppob) -> None:
    journey, messages = ppob
    case = CASES["06_ramesh_three_demands.txt"]
    decision = decide(journey, case["facts"])
    demands = [{k: d[k] for k in ("quote", "kind", "requirement")} for d in case["demands"]]
    text = (NOTICES / case["notice"]).read_text(encoding="utf-8")
    read = read_notice(text, decision, FakeProvider([{"demands": demands}]), messages, "hi")

    reply = draft_reply(read.report, decision, messages, "hi")
    assert reply.letter == LETTER_06
    assert reply.checklist == CHECKLIST_06_HI
    assert [(o.key, o.blank) for o in reply.open_items] == [
        ("reference_no", "[Reference No. of the notice]"),
        ("applicant_name", "[Name of the applicant]"),
    ]
    assert [o.text for o in reply.open_items] == [
        "Letter ke upar notice ka Reference No. likhein. Yeh notice mein diya hota hai.",
        "Letter ke neeche apna naam likhein.",
    ]
    assert reply.complete is True
    assert reply.draft_notice == (
        "DRAFT: GST portal par submit karne se pehle har line jaanch lein. "
        "Is app se kuch bhi apne aap submit nahi hota."
    )
    assert reply.text().startswith(reply.draft_notice + "\n\n" + LETTER_06)


# ---- every verdict type ---------------------------------------------------------------------

VERDICT_CASES = [
    # (id, demand, facts, letter key, checklist keys, open item keys besides header/signature)
    ("listed", doc("consent_letter"), RAMESH, "listed_document", ["attach_document"], []),
    ("ground a", ground(DemandKind.GROUND_A_ILLEGIBLE), RAMESH, "allowed_ground_a",
     ["clear_copy"], []),
    ("ground b", ground(DemandKind.GROUND_B_ADDRESS_MISMATCH), RAMESH, "allowed_ground_b",
     ["address_documents"], ["ground_b_documents"]),
    ("ground c", ground(DemandKind.GROUND_C_ADDRESS_VAGUE), RAMESH, "allowed_ground_c",
     ["address_proof"], ["ground_c_address"]),
    ("ground d", ground(DemandKind.GROUND_D_GSTIN_CANCELLED), RAMESH, "allowed_ground_d",
     [], ["ground_d_clarification"]),
    ("should not be sought", doc("rent_or_lease_agreement"), RAMESH, "should_not_be_sought",
     ["from_your_list"] * 3, []),
    ("query should not be raised", doc("original_physical_copies"), OWNED,
     "query_should_not_be_raised", ["from_your_list"], []),
    ("unlisted", doc("unlisted"), RAMESH, "unlisted_document", [], []),
    ("needs CA (unresolved)", doc("original_physical_copies"), RAMESH, "needs_ca", [],
     ["with_ca"]),
    ("needs CA (unclear)", Demand("1. Upload your photograph.", DemandKind.UNCLEAR), RAMESH,
     "needs_ca", [], ["with_ca"]),
    ("not on their path", doc("sez_government_documents"), RAMESH, "not_on_their_path", [],
     ["with_ca"]),
]  # fmt: skip
CA_KEYS = {"ground_d_clarification", "with_ca"}


@pytest.mark.parametrize(
    ("demand", "facts", "key", "checklist", "open_keys"),
    [c[1:] for c in VERDICT_CASES],
    ids=[c[0] for c in VERDICT_CASES],
)
def test_every_verdict_type(ppob, demand, facts, key, checklist, open_keys) -> None:
    _, messages = ppob
    reply = draft(ppob, [demand], facts)
    header, line, closing, signature = reply.letter_lines
    assert [header.key, closing.key, signature.key] == ["header", "closing", "signature"]
    assert line.key == key and line.item == "1"
    expected = messages.reply.letter[key].en.replace("{item}", "1")
    assert line.text.startswith(expected.split("{")[0])
    assert "{" not in reply.letter and "}" not in reply.letter
    assert len(reply.checklist) == len(checklist)
    for text, checklist_key in zip(reply.checklist, checklist, strict=True):
        template = messages.reply.checklist[checklist_key].en.replace("{item}", "1")
        assert text.startswith(template.split("{document}")[0])
    keys = [o.key for o in reply.open_items]
    assert keys == ["reference_no", *open_keys, "applicant_name"]
    assert reply.complete is not any(k in CA_KEYS for k in keys)


def test_should_not_be_sought_names_the_document_and_the_para(ppob) -> None:
    reply = draft(ppob, [doc("rent_or_lease_agreement")])
    line = reply.letter_lines[1]
    assert "as per para 6A(iii) of CBIC Instruction No. 03/2025-GST dated 17.04.2025, " in line.text
    assert "a rent or lease agreement is not required in the applicant's case." in line.text
    assert line.cites == (f"{CITE}6A(iii)",)
    assert reply.checklist == (
        "Item 1: attach this document from your list: a consent letter from the owner of the "
        "place.",
        "Item 1: attach this document from your list: the ID proof of the person giving consent.",
        "Item 1: attach this document from your list: proof that the person giving consent owns "
        "the place.",
    )


def test_query_should_not_be_raised_uses_para_6a_i_and_the_owners_list(ppob) -> None:
    reply = draft(ppob, [doc("original_physical_copies")], OWNED)
    line = reply.letter_lines[1]
    assert "para 6A(i) of CBIC Instruction No. 03/2025-GST" in line.text
    assert line.cites == (f"{CITE}6A(i)",)
    assert reply.checklist == (
        "Item 1: attach this document from your list: proof that you own the place.",
    )


def test_listed_document_uses_the_english_name_in_the_letter_and_lang_in_checklist(ppob) -> None:
    reply = draft(ppob, [doc("consent_letter")], lang="hi_deva")
    assert reply.letter_lines[1].text == (
        "Item 1: The requested document (a consent letter from the owner of the place) is enclosed."
    )
    assert reply.letter_lines[1].cites == (f"{CITE}6A(iii)",)
    assert reply.checklist == ("आइटम 1: यह दस्तावेज़ लगाएँ: जगह के मालिक का सहमति पत्र।",)


@pytest.mark.parametrize(
    ("key", "cites"),
    [
        ("header", (f"{CITE}8(vii)",)),
        ("allowed_ground_a", (f"{CITE}8(v)(a)",)),
        ("unlisted_document", (f"{CITE}8(vi)",)),
        ("needs_ca", ()),
        ("closing", (f"{CITE}8(vii)",)),
        ("signature", ()),
    ],
)
def test_letter_line_cites(ppob, key, cites) -> None:
    demands = [
        ground(DemandKind.GROUND_A_ILLEGIBLE),
        doc("unlisted", "2. Upload a photo of the shop."),
        Demand("3. Upload your photograph.", DemandKind.UNCLEAR),
    ]
    lines = {line.key: line for line in draft(ppob, demands).letter_lines}
    assert lines[key].cites == cites


def test_ground_with_a_requirement_from_9a_still_cites_only_8v(ppob) -> None:
    demand = Demand(
        "1. Bill not legible.", DemandKind.GROUND_A_ILLEGIBLE, "ownership_proof_consenter"
    )
    reply = draft(ppob, [demand])
    assert reply.letter_lines[1].cites == (f"{CITE}8(v)(a)",)
    assert reply.checklist == ("Item 1: attach a complete, clear copy of the document.",)


# ---- item numbers ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("quote", "position", "expected"),
    [
        ("1. Upload it.", 4, "1"),
        ("  2. Upload it.", 1, "2"),
        ("12) Upload it.", 1, "12"),
        ("3 . Upload it.", 1, "3"),
        ("Upload it.", 3, "3"),
        ("1.5 kg of documents", 2, "2"),
        ("2025. was the year", 1, "1"),
    ],
)
def test_item_number_from_the_notice_line_else_the_order(quote, position, expected) -> None:
    assert item_number(quote, position) == expected


def test_items_follow_the_notice_lines_and_fall_back_to_order(ppob) -> None:
    demands = [
        doc("consent_letter", "2. Upload the consent letter."),
        doc("identity_proof_consenter", "Upload the ID proof of your father."),
        doc("unlisted", "5. Upload a photo of the shop."),
    ]
    reply = draft(ppob, demands)
    assert [line.item for line in reply.letter_lines] == [None, "2", "2", "5", None, None]
    assert reply.letter_lines[2].text.startswith("Item 2: ")
    assert reply.checklist[1].startswith("Item 2: attach the ID proof")


def test_same_line_attached_twice_is_listed_once(ppob) -> None:
    reply = draft(ppob, [doc("consent_letter"), doc("consent_letter")])
    assert reply.checklist == ("Item 1: attach a consent letter from the owner of the place.",)


# ---- blanks, CA items, banned words ---------------------------------------------------------

ALL_DEMANDS = [
    doc("consent_letter", "1. Upload the consent letter."),
    ground(DemandKind.GROUND_A_ILLEGIBLE, "2. Not legible."),
    ground(DemandKind.GROUND_B_ADDRESS_MISMATCH, "3. Address does not match."),
    ground(DemandKind.GROUND_C_ADDRESS_VAGUE, "4. Address is vague."),
    ground(DemandKind.GROUND_D_GSTIN_CANCELLED, "5. Explain the cancelled GSTIN."),
    doc("rent_or_lease_agreement", "6. Upload the rent agreement."),
    doc("unlisted", "7. Upload a photo of the shop."),
    doc("original_physical_copies", "8. Produce the originals."),
    Demand("9. Upload your photograph.", DemandKind.UNCLEAR),
    doc("sez_government_documents", "10. Upload SEZ documents."),
]


@pytest.mark.parametrize("lang", LANGS)
def test_every_blank_in_the_letter_is_an_open_item(ppob, lang) -> None:
    reply = draft(ppob, ALL_DEMANDS, lang=lang)
    assert BLANK.findall(reply.letter) == [o.blank for o in reply.open_items]
    assert all("{" not in o.text and o.text.strip() for o in reply.open_items)
    numbered = [o for o in reply.open_items if o.item is not None]
    assert [o.item for o in numbered] == ["3", "4", "5", "8", "9", "10"]
    assert all(o.text.startswith(("Item ", "आइटम ")) for o in numbered)


def test_complete_is_false_whenever_a_ca_item_exists(ppob) -> None:
    reply = draft(ppob, ALL_DEMANDS)
    ca = [o for o in reply.open_items if o.needs_ca]
    assert [o.key for o in ca] == ["ground_d_clarification", "with_ca", "with_ca", "with_ca"]
    assert reply.complete is False
    assert draft(ppob, ALL_DEMANDS[:4]).complete is True  # blanks to fill, but none for a CA


@pytest.mark.parametrize("lang", LANGS)
def test_no_banned_or_accusing_word_in_a_draft(ppob, lang) -> None:
    reply = draft(ppob, ALL_DEMANDS, lang=lang)
    for line in reply.letter_lines:
        allowed = PHRASE_8VI if line.key == "unlisted_document" else None
        assert find_banned_wording(line.text, notice=True, allowed=allowed) == [], line.key
    for text in (*reply.checklist, *(o.text for o in reply.open_items)):
        assert find_banned_wording(text, notice=True) == [], text
    assert find_banned_wording(reply.draft_notice, notice=True) == []


def test_approval_appears_only_in_the_quoted_8vi_phrase(ppob) -> None:
    reply = draft(ppob, ALL_DEMANDS)
    assert reply.letter.count("approval") == 1 and PHRASE_8VI in reply.letter
    without = reply.letter.replace(PHRASE_8VI, "")
    assert "approv" not in without.lower()


# ---- the draft as a whole -------------------------------------------------------------------


@pytest.mark.parametrize("lang", LANGS)
def test_every_draft_begins_with_the_draft_notice(ppob, lang) -> None:
    _, messages = ppob
    reply = draft(ppob, [doc("unlisted")], lang=lang)
    assert reply.draft_notice == getattr(messages.reply.draft_notice, lang)
    assert reply.text().startswith(reply.draft_notice + "\n")
    assert reply.checklist == ()  # nothing to attach for an unlisted document
    assert reply.text().endswith(reply.open_items[-1].text)


def test_empty_report_gives_header_closing_and_signature(ppob) -> None:
    reply = draft(ppob, [])
    assert [line.key for line in reply.letter_lines] == ["header", "closing", "signature"]
    assert reply.complete is True


def test_finished_intake_result_is_accepted(ppob) -> None:
    journey, messages = ppob
    decision = decide(journey, RAMESH)
    report = check_notice([doc("consent_letter")], decision)
    reply = draft_reply(report, Finished(decision, (), {}), messages)
    assert reply.letter_lines[1].key == "listed_document"


def test_undecided_pathway_is_refused(ppob) -> None:
    journey, messages = ppob
    with pytest.raises(NoticeRefused, match="NEEDS_INFO"):
        draft_reply(NoticeReport(()), evaluate({}, journey), messages)


def test_unknown_language_is_refused(ppob) -> None:
    journey, messages = ppob
    with pytest.raises(ValueError, match="lang must be one of hi, hi_deva, en"):
        draft_reply(NoticeReport(()), decide(journey, RAMESH), messages, "fr")
