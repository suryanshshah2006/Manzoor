"""messages.yaml: loading, validation, and wording rules for the PPOB journey."""

import copy
import re
import unicodedata
from pathlib import Path

import pytest
import yaml
from rules_helpers import (
    documents_section,
    handoff_section,
    notice_section,
    preflight_section,
    reply_section,
    speech_section,
    whatif_section,
    write_journey,
)

from manzoor_rules import (
    ALLOWED_PHRASES,
    JOURNEYS_DIR,
    LANGS,
    NO_RULE_MATCHED,
    Decision,
    FactType,
    JourneyLoadError,
    RequirementResult,
    Status,
    applicant_cite,
    evaluate,
    find_banned_wording,
    load_journey,
    load_messages,
)
from manzoor_rules.schema import SYSTEM_KEYS

PPOB_DIR = JOURNEYS_DIR / "gst_registration_proprietorship"


@pytest.fixture(scope="module")
def ppob():
    journey = load_journey(PPOB_DIR)
    return journey, load_messages(PPOB_DIR, journey)


def _status_by_key(journey):
    return {rule.explanation_key: rule.status for rule in journey.rules}


# ---- the real PPOB messages -------------------------------------------------------------


def test_every_fact_has_a_question_in_all_three_forms(ppob) -> None:
    journey, messages = ppob
    assert list(messages.questions) == list(journey.facts)
    for name, fact in journey.facts.items():
        question = messages.questions[name]
        assert all(getattr(question.text, lang).strip() for lang in LANGS), name
        expected = {"true", "false"} if fact.type is FactType.BOOL else set(fact.allowed)
        assert set(question.answers) == expected, name
        for label in question.answers.values():
            assert all(getattr(label, lang).strip() for lang in LANGS), name


def test_system_texts_are_exactly_the_five_reviewed_ones(ppob) -> None:
    _, messages = ppob
    assert (
        tuple(messages.system)
        == SYSTEM_KEYS
        == (
            "reask",
            "name_reask",
            "escalation",
            "notice_escalation",
            "service_unavailable",
            "outcome_question",
        )
    )
    name = messages.system["name_reask"]
    assert (name.hi, name.en) == (
        "Kripya poora naam batayein, jaise document par likha hai, jaise Ramesh Kumar.",
        "Please say the full name as it is written on the document, for example Ramesh Kumar.",
    )
    assert unicodedata.normalize("NFC", name.hi_deva) == unicodedata.normalize(
        "NFC", "कृपया पूरा नाम बताएँ, जैसा दस्तावेज़ पर लिखा है, जैसे रमेश कुमार।"
    )
    notice = messages.system["notice_escalation"]
    assert notice.hi == "Is notice ko kisi CA ke saath padhna behtar hoga."
    assert unicodedata.normalize("NFC", notice.hi_deva) == unicodedata.normalize(
        "NFC", "इस नोटिस को किसी CA के साथ पढ़ना बेहतर होगा।"
    )
    assert notice.en == "It is better to go through this notice with a CA."
    assert messages.system["reask"].en == "Sorry, that wasn't clear. Please tell me once more:"
    assert (
        messages.system["escalation"].hi == "Is sawaal ke liye kisi CA se baat karna behtar hoga."
    )
    assert unicodedata.normalize("NFC", messages.system["service_unavailable"].hi_deva) == (
        unicodedata.normalize("NFC", "अभी सिस्टम में दिक़्क़त है। थोड़ी देर बाद फिर कोशिश करें।")
    )


# Nothing stores facts yet (no store / API step), so no system text may promise that answers
# are saved. Remove this test only when a store exists and actually saves them.
SAVE_WORDING = re.compile(r"\bsav(?:e|ed|es|ing)\b|सेव", re.IGNORECASE)


def test_no_system_text_claims_answers_are_saved(ppob) -> None:
    _, messages = ppob
    for key, text in messages.system.items():
        for lang in LANGS:
            assert not SAVE_WORDING.search(getattr(text, lang)), f"system.{key}.{lang}"


@pytest.mark.parametrize("text", ["Answers are saved", "jawaab SAVE hain", "जवाब सेव हैं"])
def test_save_wording_pattern_catches_each_script(text: str) -> None:
    assert SAVE_WORDING.search(text)


CITE = "CBIC Instruction 03/2025, para "
NOTICE_CITES = {
    "allowed_ground_a": CITE + "8(v)(a)",
    "allowed_ground_b": CITE + "8(v)(b)",
    "allowed_ground_c": CITE + "8(v)(c)",
    "allowed_ground_d": CITE + "8(v)(d)",
    "listed_document": None,  # the requirement's own clause, from the Decision
    "should_not_be_sought": None,
    "query_should_not_be_raised": None,
    "not_on_their_path": None,
    "unlisted_document": CITE + "8(vi)",
    "needs_ca": None,
    "reply_in_reg04": CITE + "8(vii)",
    "no_reply_may_reject": CITE + "8(viii)",
}


def test_notice_texts_cite_the_paragraph_they_paraphrase(ppob) -> None:
    _, messages = ppob
    entries = {**messages.notice.verdicts, **messages.notice.fixed}
    assert {key: entry.cite for key, entry in entries.items()} == NOTICE_CITES


def test_every_requirement_has_a_plain_name_in_all_three_forms(ppob) -> None:
    journey, messages = ppob
    assert set(messages.notice.documents) == {rule.requirement_id for rule in journey.rules}
    for name, text in messages.notice.documents.items():
        assert all(getattr(text, lang).strip() for lang in LANGS), name


def test_unlisted_text_says_permission_and_never_approval(ppob) -> None:
    _, messages = ppob
    text = messages.notice.verdicts["unlisted_document"].text
    assert "permission" in text.en and "anumati" in text.hi and "अनुमति" in text.hi_deva
    assert "Deputy/Assistant Commissioner" in text.en


@pytest.mark.parametrize(
    "text",
    ["This is illegal", "WRONG demand", "a violation", "yeh galat hai", "galaat", "avaidh maang",
     "kanoon ke khilaaf", "ghair-kanooni", "यह ग़लत है", "गलत", "अवैध", "उल्लंघन",
     "कानून के खिलाफ", "ग़ैरक़ानूनी"],
)  # fmt: skip
def test_notice_banned_wording_is_found_only_with_the_notice_flag(text: str) -> None:
    assert find_banned_wording(text, notice=True)
    assert not find_banned_wording(text)


@pytest.mark.parametrize("text", ["not legible", "illegible copy", "Galatta", "kanoon ki kitaab"])
def test_notice_wording_allowed(text: str) -> None:
    assert not find_banned_wording(text, notice=True)


def test_every_explanation_key_has_text_and_no_orphans(ppob) -> None:
    journey, messages = ppob
    assert set(messages.explanations) == {rule.explanation_key for rule in journey.rules}
    for explanation in messages.explanations.values():
        assert all(getattr(explanation.text, lang).strip() for lang in LANGS), explanation.key


def test_each_cite_matches_the_clause_of_every_rule_using_the_key(ppob) -> None:
    journey, messages = ppob
    for rule in journey.rules:
        para = rule.source.clause.removeprefix("Para ")  # the pathway adds the rest: applicant_cite
        assert messages.explanations[rule.explanation_key].cite == (
            f"CBIC Instruction 03/2025, para {para}"
        ), rule.id


COPIES = "original_physical_copies"
PATHS = {  # the applicant's pathway -> the original-copies cite the applicant sees
    "rented, unregistered agreement": (
        {"premises_type": "rented_or_leased", "rent_agreement_available": True,
         "utility_in_applicant_name": False, "rent_agreement_registered": False},
        "para 6A(i), 6A(iia), 6A(iib)",
    ),
    "rented, registered agreement": (
        {"premises_type": "rented_or_leased", "rent_agreement_available": True,
         "utility_in_applicant_name": False, "rent_agreement_registered": True},
        "para 6A(i), 6A(iia)",
    ),
    "rented, no agreement": (
        {"premises_type": "rented_or_leased", "rent_agreement_available": False},
        "para 6A(i), 6A(v)",
    ),
    "shared, unregistered agreement": (
        {"premises_type": "shared", "rent_agreement_available": True,
         "rent_agreement_registered": False},
        "para 6A(i), 6A(iva)",
    ),
    "shared, no agreement": (
        {"premises_type": "shared", "rent_agreement_available": False},
        "para 6A(i), 6A(ivb)",
    ),
    "spouse": ({"premises_type": "owned_by_spouse_or_relative_or_other"}, "para 6A(i), 6A(iii)"),
    "owned (no reason: the rule's own clause only)": (
        {"premises_type": "owned_by_applicant"}, "para 6A(i)",
    ),
}  # fmt: skip


@pytest.mark.parametrize("name", list(PATHS))
@pytest.mark.parametrize("in_sez", [False, True])
def test_the_applicant_cite_names_only_the_reason_clauses_of_their_pathway(
    ppob, name, in_sez
) -> None:
    journey, messages = ppob
    facts, expected = PATHS[name]
    result = evaluate({**facts, "in_sez": in_sez}, journey)
    assert isinstance(result, Decision)
    row = next(r for r in result.requirements if r.requirement_id == COPIES)
    assert applicant_cite(row, messages) == f"CBIC Instruction 03/2025, {expected}"
    rule = next(r for r in journey.rules if r.id == row.rule_id)
    assert set(row.cite_clauses) <= set(rule.clauses)  # the brief keeps the full list
    assert row.to_dict()["cite_clauses"] == list(row.cite_clauses)


def test_the_brief_keeps_every_clause_while_the_applicant_sees_their_path(ppob) -> None:
    journey, _ = ppob
    rule = next(r for r in journey.rules if r.id == f"{COPIES}.rented_or_shared")
    assert rule.clauses == tuple(f"Para 6A({p})" for p in ("i", "iia", "iib", "iva", "ivb", "v"))


def test_a_row_without_cite_clauses_cites_its_explanation_alone(ppob) -> None:
    _, messages = ppob
    key = f"{COPIES}.i.not_stated_in_source"
    bare = RequirementResult(COPIES, Status.UNRESOLVED, key, None, None)  # hand-made
    assert applicant_cite(bare, messages) == messages.explanations[key].cite
    no_rule = RequirementResult(COPIES, Status.UNRESOLVED, None, None, None, NO_RULE_MATCHED)
    assert applicant_cite(no_rule, messages) is None


# Independent of the loader's own list: the words of non-negotiable rule 2, both scripts.
BANNED_IN_TEST = [
    r"approv", r"guarant", r"complian", r"certify", r"certified", r"\bpakk", r"manzoo?r",
    r"ho jayega", r"मंज़ूर", r"मंजूर", r"पक्क", r"गारंट", r"अप्रूव", r"कंप्लायंट", r"सर्टिफाई",
]  # fmt: skip


# The app's own name, only in the one sentence of the handoff note that says it sends nothing.
APP_NAME_SENTENCES = {
    "hi": "Manzoor kuch bhi kahin nahi bhejta.",
    "hi_deva": "मंज़ूर कुछ भी कहीं नहीं भेजता।",
    "en": "Manzoor does not send anything anywhere.",
}


def test_no_banned_word_anywhere_in_either_script(ppob) -> None:
    _, messages = ppob
    patterns = [re.compile(unicodedata.normalize("NFC", p), re.IGNORECASE) for p in BANNED_IN_TEST]
    for where, text in messages.all_texts():
        for lang in LANGS:
            value = unicodedata.normalize("NFC", getattr(text, lang))
            if where == "handoff.note":  # only the exact sentence, once, at the end
                sentence = unicodedata.normalize("NFC", APP_NAME_SENTENCES[lang])
                assert value.count(sentence) == 1 and value.endswith(sentence), lang
                value = value.replace(sentence, " ")
            hits = [p.pattern for p in patterns if p.search(value)]
            assert not hits, (where, lang, hits)


def test_no_legal_jargon(ppob) -> None:
    _, messages = ppob
    for where, text in messages.all_texts():
        for lang in LANGS:
            value = getattr(text, lang).casefold()
            for word in ("ppob", "lessor", "principal place of business", "consenter"):
                assert word not in value, (where, lang, word)


QUERY_CLAUSE = {
    "hi": "officer ko iske liye query nahi uthaani chahiye",
    "hi_deva": "अधिकारी को इसके लिए क्वेरी नहीं उठानी चाहिए",
    "en": "officers should not raise a query asking for them",
}
OFFICER_CLAUSE = {
    "hi": "officer ko yeh nahi maangna chahiye",
    "hi_deva": "अधिकारी को यह नहीं माँगना चाहिए",
    "en": "officers should not ask for it",
}
OFFICER_WORD = {"hi": "officer", "hi_deva": "अधिकारी", "en": "officer"}
NOT_NEEDED = {"hi": "zaroori nahi", "hi_deva": "ज़रूरी नहीं", "en": "not needed"}
ASK_A_CA = {"hi": "CA se confirm", "hi_deva": "CA से पुष्टि", "en": "confirm with a CA"}
UPLOAD = {"hi": "upload", "hi_deva": "अपलोड", "en": "upload"}


def test_explanation_wording_follows_its_status(ppob) -> None:
    journey, messages = ppob
    for key, status in _status_by_key(journey).items():
        text = messages.explanations[key].text
        for lang in LANGS:
            value = getattr(text, lang)
            where = (key, lang)
            if key.endswith(".should_not_be_sought"):
                assert NOT_NEEDED[lang] in value and OFFICER_CLAUSE[lang] in value, where
            elif key.endswith(".query_should_not_be_raised"):
                assert NOT_NEEDED[lang] in value and QUERY_CLAUSE[lang] in value, where
            elif status is Status.INAPPLICABLE:
                assert NOT_NEEDED[lang] in value, where
                assert OFFICER_WORD[lang] not in value.casefold(), where
            elif status is Status.UNRESOLVED:
                assert ASK_A_CA[lang] in value, where
            else:
                assert status is Status.CONFIRMED
                assert UPLOAD[lang] in value.casefold(), where


def test_ramesh_explanations_exist_in_all_three_forms(ppob) -> None:
    _, messages = ppob
    for key in (
        "consent_letter.iii.required",
        "identity_proof_consenter.iii.required",
        "ownership_proof_consenter.iii.required",
        "registered_rent_agreement_demand.iii.should_not_be_sought",
    ):
        assert messages.explanations[key].cite == "CBIC Instruction 03/2025, para 6A(iii)"


# ---- find_banned_wording ------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Your application will be APPROVED",
        "Registration guaranteed",
        "You are Compliant",
        "We certify this",
        "Sab pakka hai",
        "Aapka registration manzoor ho jayega",
        "\u092e\u0902\u091c\u093c\u0942\u0930",  # मंज़ूर with a separate nukta mark
        "\u092e\u0902\u095b\u0942\u0930",  # मंज़ूर with precomposed U+095B
        "यह पक्का है",
        "पूरी गारंटी",
    ],
)
def test_banned_wording_is_found_case_insensitively_in_both_scripts(text: str) -> None:
    assert find_banned_wording(text)


@pytest.mark.parametrize(
    "text",
    [
        "Upload the certificates issued by the Government of India",
        "Koi ek document kaafi hona chahiye",
    ],
)
def test_allowed_wording_is_not_flagged(text: str) -> None:
    assert find_banned_wording(text) == []


# ---- refusals -------------------------------------------------------------------------

TEXT = {"hi": "hi text", "hi_deva": "हिंदी", "en": "en text"}


def _base_messages() -> dict:
    """Valid messages for rules_helpers' default journey (facts a, b, n, s, colour; rule r1)."""
    yes_no = {"true": TEXT, "false": TEXT}
    return {
        "system": {key: dict(TEXT) for key in SYSTEM_KEYS},
        "questions": {
            "a": {**TEXT, "answers": yes_no},
            "b": {**TEXT, "answers": yes_no},
            "n": dict(TEXT),
            "s": dict(TEXT),
            "colour": {**TEXT, "answers": {"red": TEXT, "green": TEXT}},
        },
        "explanations": {"r1.why": {"cite": "TOY, TOY - not real law", **TEXT}},
        "notice": notice_section(["req1"]),
        "reply": reply_section(),
        "speech": speech_section(),
        "preflight": preflight_section(),
        "whatif": whatif_section(facts=("a", "b", "colour")),
        "handoff": handoff_section(),
        "documents": documents_section(),
    }


class _NoAliasDumper(yaml.SafeDumper):
    """Write shared values out in full: the journey loader refuses YAML anchors."""

    def ignore_aliases(self, data) -> bool:
        return True


def _load(tmp_path: Path, messages):
    folder = write_journey(tmp_path / "j")
    if not isinstance(messages, str):
        messages = yaml.dump(messages, Dumper=_NoAliasDumper, allow_unicode=True)
    text = messages
    (folder / "messages.yaml").write_text(text, encoding="utf-8")
    return load_messages(folder, load_journey(folder))


def test_valid_base_messages_load(tmp_path: Path) -> None:
    messages = _load(tmp_path, _base_messages())
    assert messages.questions["n"].answers == {}
    assert messages.explanations["r1.why"].text.hi_deva == "हिंदी"


def _mutated(change):
    doc = copy.deepcopy(_base_messages())
    change(doc)
    return doc


REFUSALS = [
    ("no question", _mutated(lambda d: d["questions"].pop("b")), "no question for fact 'b'"),
    ("orphan question", _mutated(lambda d: d["questions"].update(ghost=dict(TEXT))),
     "question 'ghost' is for an undeclared fact"),
    ("missing language", _mutated(lambda d: d["questions"]["a"].pop("hi_deva")),
     "'hi_deva' is a required property"),
    ("empty text", _mutated(lambda d: d["questions"]["a"].update(en="")), "should be non-empty"),
    ("no enum label", _mutated(lambda d: d["questions"]["colour"]["answers"].pop("green")),
     "question 'colour': no answer label for 'green'"),
    ("extra enum label", _mutated(lambda d: d["questions"]["colour"]["answers"].update(blue=TEXT)),
     "question 'colour': answer 'blue' is not a value of this fact"),
    ("no bool label", _mutated(lambda d: d["questions"]["a"]["answers"].pop("false")),
     "question 'a': no answer label for 'false'"),
    ("labels on number fact", _mutated(lambda d: d["questions"]["n"].update(answers={"1": TEXT})),
     "question 'n': answer '1' is not a value of this fact"),
    ("no explanation", _mutated(lambda d: d["explanations"].clear()),
     "no explanation for key 'r1.why'"),
    ("orphan explanation",
     _mutated(lambda d: d["explanations"].update({"r9.why": {"cite": "x, TOY", **TEXT}})),
     "explanation 'r9.why' is not used by any rule"),
    ("cite mismatch",
     _mutated(lambda d: d["explanations"]["r1.why"].update(cite="CBIC, para 6A(i)")),
     "cite 'CBIC, para 6A(i)' does not match rule clause 'TOY - not real law'"),
    ("no cite", _mutated(lambda d: d["explanations"]["r1.why"].pop("cite")),
     "'cite' is a required property"),
    ("banned in explanation",
     _mutated(lambda d: d["explanations"]["r1.why"].update(hi="Aapka kaam PAKKA ho jayega")),
     "explanations.r1.why.hi: banned wording 'PAKKA'"),
    ("banned in label, Devanagari",
     _mutated(lambda d: d["questions"]["a"]["answers"]["true"].update(hi_deva="मंज़ूर")),
     "questions.a.answers.true.hi_deva: banned wording"),
    ("banned in question",
     _mutated(lambda d: d["questions"]["s"].update(en="Approval is guaranteed")),
     "questions.s.en: banned wording 'Approv'"),
    ("unquoted bool answer key",
     "questions:\n  a: {hi: x, hi_deva: x, en: x, answers: {true: {hi: x, hi_deva: x, en: x}}}\n"
     "explanations: {}\n",
     "True is not of type 'string' (value parsed as boolean; quote it, e.g. 'yes')"),
    ("not a mapping", "- a list\n", "messages.yaml: <root>: "),
    ("no system section", _mutated(lambda d: d.pop("system")), "'system' is a required property"),
    # ---- handoff.pathways: a label for exactly the clauses CONFIRMED rules cite
    ("no pathways", _mutated(lambda d: d["handoff"].pop("pathways")),
     "'pathways' is a required property"),
    ("no pathway label", _mutated(lambda d: d["handoff"].update(pathways={"Other": "x"})),
     "handoff.pathways: no label for clause 'TOY - not real law'"),
    ("orphan pathway label",
     _mutated(lambda d: d["handoff"]["pathways"].update(Other="x")),
     "handoff.pathways: 'Other' is not cited by any CONFIRMED rule"),
    ("empty pathway label",
     _mutated(lambda d: d["handoff"]["pathways"].update({"TOY - not real law": ""})),
     "should be non-empty"),
    ("banned in pathway label",
     _mutated(lambda d: d["handoff"]["pathways"].update({"TOY - not real law": "Approved path"})),
     "handoff.pathways.TOY - not real law.en: banned wording 'Approv'"),
    ("missing system text", _mutated(lambda d: d["system"].pop("escalation")),
     "'escalation' is a required property"),
    ("missing notice escalation text", _mutated(lambda d: d["system"].pop("notice_escalation")),
     "'notice_escalation' is a required property"),
    ("unknown system text", _mutated(lambda d: d["system"].update(hello=dict(TEXT))),
     "Additional properties are not allowed ('hello' was unexpected)"),
    ("system text missing a language", _mutated(lambda d: d["system"]["reask"].pop("en")),
     "'en' is a required property"),
    ("banned in system text",
     _mutated(lambda d: d["system"]["escalation"].update(hi="Jawaab pakka karne ke liye CA")),
     "system.escalation.hi: banned wording 'pakka'"),
    # ---- notice section
    ("no notice section", _mutated(lambda d: d.pop("notice")), "'notice' is a required property"),
    ("missing verdict text", _mutated(lambda d: d["notice"]["verdicts"].pop("needs_ca")),
     "'needs_ca' is a required property"),
    ("unknown verdict text",
     _mutated(lambda d: d["notice"]["verdicts"].update(maybe=dict(TEXT))),
     "Additional properties are not allowed ('maybe' was unexpected)"),
    ("missing fixed line", _mutated(lambda d: d["notice"]["fixed"].pop("reply_in_reg04")),
     "'reply_in_reg04' is a required property"),
    ("cite missing where required",
     _mutated(lambda d: d["notice"]["verdicts"]["unlisted_document"].pop("cite")),
     "'cite' is a required property"),
    ("cite where the requirement's clause is used",
     _mutated(lambda d: d["notice"]["verdicts"]["listed_document"].update(cite="TOY, 6A")),
     "Additional properties are not allowed ('cite' was unexpected)"),
    ("no speech section", _mutated(lambda d: d.pop("speech")),
     "'speech' is a required property"),
    ("no spoken upload title", _mutated(lambda d: d["speech"].clear()),
     "'upload_title' is a required property"),
    ("unknown spoken text", _mutated(lambda d: d["speech"].update(letter=dict(TEXT))),
     "Additional properties are not allowed ('letter' was unexpected)"),
    ("spoken title without its count",
     _mutated(lambda d: d["speech"]["upload_title"].update(hi="x", hi_deva="x", en="x")),
     "speech.upload_title.hi: must use {n}"),
    ("spoken title with another placeholder",
     _mutated(lambda d: d["speech"]["upload_title"].update(en="{n} {who}")),
     "speech.upload_title.en: placeholder {who} is not allowed here (allowed: {n})"),
    ("spoken title with a bad placeholder",
     _mutated(lambda d: d["speech"]["upload_title"].update(hi="{n:>3}")),
     "speech.upload_title.hi: only plain {name} placeholders are allowed"),
    ("banned word in a spoken text",
     _mutated(lambda d: d["speech"]["upload_title"].update(en="{n} guaranteed")),
     "speech.upload_title.en: banned wording"),
    ("no preflight section", _mutated(lambda d: d.pop("preflight")),
     "'preflight' is a required property"),
    ("preflight count without its {n}",
     _mutated(lambda d: d["preflight"]["summary_asked"].update(hi="x", hi_deva="x", en="x")),
     "preflight.summary_asked.hi: must use {n}"),
    ("preflight text with a placeholder",
     _mutated(lambda d: d["preflight"]["missing"].update(en="{document} missing")),
     "preflight.missing.en: placeholder {document} is not allowed here (allowed: none)"),
    ("preflight text claiming an outcome",
     _mutated(lambda d: d["preflight"]["final_say"].update(en="You will be approved.")),
     "preflight.final_say.en: banned wording"),
    ("preflight text accusing the officer",
     _mutated(lambda d: d["preflight"]["check"].update(en="This query is illegal.")),
     "preflight.check.en: banned wording"),
    ("no whatif section", _mutated(lambda d: d.pop("whatif")), "'whatif' is a required property"),
    ("whatif changed line without {new}",
     _mutated(lambda d: d["whatif"]["changed"].update(
         hi="{question} {old}", hi_deva="{question} {old}", en="{question} {old}")),
     "whatif.changed.hi: must use {new}"),
    ("whatif text claiming an outcome",
     _mutated(lambda d: d["whatif"]["final_say"].update(en="This would be approved.")),
     "whatif.final_say.en: banned wording"),
    ("whatif example for an unknown fact",
     _mutated(lambda d: d["whatif"]["examples"].update(ghost={"true": dict(TEXT)})),
     "whatif example 'ghost': not a bool or enum fact"),
    ("whatif example for a number fact",
     _mutated(lambda d: d["whatif"]["examples"].update(n={"true": dict(TEXT)})),
     "whatif example 'n': not a bool or enum fact"),
    ("whatif example for a value the fact does not have",
     _mutated(lambda d: d["whatif"]["examples"].update(colour={"blue": dict(TEXT)})),
     "whatif example 'colour': 'blue' is not a value of this fact"),
    ("whatif example with a placeholder",
     _mutated(lambda d: d["whatif"]["examples"].update(a={"true": {**TEXT, "en": "{n}?"}})),
     "whatif.examples.a.true.en: placeholder {n} is not allowed here (allowed: none)"),
    ("whatif example claiming an outcome",
     _mutated(lambda d: d["whatif"]["examples"].update(a={"false": {**TEXT, "en": "Guaranteed?"}})),
     "whatif.examples.a.false.en: banned wording"),
    ("no plain name for a requirement", _mutated(lambda d: d["notice"]["documents"].clear()),
     "notice.documents: no plain name for requirement 'req1'"),
    ("plain name for an unknown requirement",
     _mutated(lambda d: d["notice"]["documents"].update(ghost=dict(TEXT))),
     "notice.documents: 'ghost' is not a requirement of this journey"),
    ("unknown placeholder",
     _mutated(lambda d: d["notice"]["verdicts"]["needs_ca"].update(en="{quote} {officer}")),
     "notice.verdicts.needs_ca.en: placeholder {officer} is not allowed here (allowed: {quote})"),
    ("document placeholder where no requirement is known",
     _mutated(lambda d: d["notice"]["verdicts"]["allowed_ground_a"].update(
         hi="{quote} {document}", hi_deva="{quote} {document}", en="{quote} {document}")),
     "notice.verdicts.allowed_ground_a.hi: placeholder {document} is not allowed here"),
    ("placeholder in a fixed line",
     _mutated(lambda d: d["notice"]["fixed"]["reply_in_reg04"].update(en="by {date}")),
     "notice.fixed.reply_in_reg04.en: placeholder {date} is not allowed here (allowed: none)"),
    ("placeholder in a plain name",
     _mutated(lambda d: d["notice"]["documents"]["req1"].update(hi="{quote}")),
     "notice.documents.req1.hi: placeholder {quote} is not allowed here (allowed: none)"),
    ("languages use different placeholders",
     _mutated(lambda d: d["notice"]["verdicts"]["listed_document"].update(en="{quote}")),
     "notice.verdicts.listed_document: the three languages use different placeholders"),
    ("format spec", _mutated(lambda d: d["notice"]["verdicts"]["needs_ca"].update(en="{quote:>9}")),
     "notice.verdicts.needs_ca.en: only plain {name} placeholders are allowed, not {quote}"),
    ("positional placeholder",
     _mutated(lambda d: d["notice"]["verdicts"]["needs_ca"].update(hi="{quote} {}")),
     "notice.verdicts.needs_ca.hi: only plain {name} placeholders are allowed, not {}"),
    ("stray brace",
     _mutated(lambda d: d["notice"]["verdicts"]["needs_ca"].update(hi_deva="{quote")),
     "notice.verdicts.needs_ca.hi_deva: "),
    ("banned 'approval' in notice",
     _mutated(lambda d: d["notice"]["verdicts"]["unlisted_document"].update(
         en="{quote} needs approval")),
     "notice.verdicts.unlisted_document.en: banned wording 'approv'"),
    ("notice-only banned word, Hinglish",
     _mutated(lambda d: d["notice"]["verdicts"]["needs_ca"].update(hi="{quote} yeh galat hai")),
     "notice.verdicts.needs_ca.hi: banned wording 'galat'"),
    ("notice-only banned word, Devanagari",
     _mutated(lambda d: d["notice"]["fixed"]["no_reply_may_reject"].update(
         hi_deva="यह क़ानून के ख़िलाफ़ है")),
     "notice.fixed.no_reply_may_reject.hi_deva: banned wording"),
    ("notice-only banned word in a plain name",
     _mutated(lambda d: d["notice"]["documents"]["req1"].update(en="illegal demand")),
     "notice.documents.req1.en: banned wording 'illegal'"),
    # ---- reply section
    ("no reply section", _mutated(lambda d: d.pop("reply")), "'reply' is a required property"),
    ("no draft notice", _mutated(lambda d: d["reply"].pop("draft_notice")),
     "'draft_notice' is a required property"),
    ("missing letter text", _mutated(lambda d: d["reply"]["letter"].pop("closing")),
     "'closing' is a required property"),
    ("unknown letter text", _mutated(lambda d: d["reply"]["letter"].update(ps={"en": "x"})),
     "Additional properties are not allowed ('ps' was unexpected)"),
    ("letter text in Hindi", _mutated(lambda d: d["reply"]["letter"]["closing"].update(hi="x")),
     "Additional properties are not allowed ('hi' was unexpected)"),
    ("letter cite missing", _mutated(lambda d: d["reply"]["letter"]["header"].pop("cite")),
     "'cite' is a required property"),
    ("letter cite where the Decision gives it",
     _mutated(lambda d: d["reply"]["letter"]["listed_document"].update(cite="TOY, 6A")),
     "Additional properties are not allowed ('cite' was unexpected)"),
    ("missing checklist text", _mutated(lambda d: d["reply"]["checklist"].pop("clear_copy")),
     "'clear_copy' is a required property"),
    ("missing open item text", _mutated(lambda d: d["reply"]["open_items"].pop("with_ca")),
     "'with_ca' is a required property"),
    ("letter placeholder not allowed",
     _mutated(lambda d: d["reply"]["letter"]["listed_document"].update(en="{item} {quote}")),
     "reply.letter.listed_document.en: placeholder {quote} is not allowed here "
     "(allowed: {document}, {item})"),
    ("letter placeholder malformed",
     _mutated(lambda d: d["reply"]["letter"]["unlisted_document"].update(en="{item:>3}")),
     "reply.letter.unlisted_document.en: only plain {name} placeholders are allowed"),
    ("letter blank missing", _mutated(lambda d: d["reply"]["letter"]["header"].update(en="Reply")),
     "reply.letter.header.en: has 0 [blank](s), expected 1 (one per open item: reference_no)"),
    ("letter blank without an open item",
     _mutated(lambda d: d["reply"]["letter"]["closing"].update(en="Thanks [date]")),
     "reply.letter.closing.en: has 1 [blank](s), expected 0 (one per open item: none)"),
    ("draft notice placeholder",
     _mutated(lambda d: d["reply"]["draft_notice"].update(hi="DRAFT {item}")),
     "reply.draft_notice.hi: placeholder {item} is not allowed here (allowed: none)"),
    ("checklist placeholder not allowed",
     _mutated(lambda d: d["reply"]["checklist"]["clear_copy"].update(en="{item} {document}")),
     "reply.checklist.clear_copy.en: placeholder {document} is not allowed here"),
    ("checklist languages differ",
     _mutated(lambda d: d["reply"]["checklist"]["attach_document"].update(hi="{item}")),
     "reply.checklist.attach_document: the three languages use different placeholders"),
    ("open item placeholder not allowed",
     _mutated(lambda d: d["reply"]["open_items"]["reference_no"].update(en="{item}")),
     "reply.open_items.reference_no.en: placeholder {item} is not allowed here (allowed: none)"),
    ("banned in letter", _mutated(lambda d: d["reply"]["letter"]["closing"].update(
        cite="TOY, c", en="Registration granted, guaranteed")),
     "reply.letter.closing.en: banned wording 'guarant'"),
    ("accusing word in checklist",
     _mutated(lambda d: d["reply"]["checklist"]["clear_copy"].update(hi="{item} yeh galat hai")),
     "reply.checklist.clear_copy.hi: banned wording 'galat'"),
    ("accusing word in letter",
     _mutated(lambda d: d["reply"]["letter"]["needs_ca"].update(en="{item} illegal demand [x]")),
     "reply.letter.needs_ca.en: banned wording 'illegal'"),
]  # fmt: skip


# ---- the one exception: "approval" in the 8(vi) phrase of the unlisted letter text ---------

PHRASE_8VI = "approval of the concerned Deputy/Assistant Commissioner"


def _with(where: list[str], value: str):
    def change(doc):
        target = doc
        for key in where[:-1]:
            target = target[key]
        target[where[-1]] = value

    return _mutated(change)


def test_approval_phrase_of_8vi_is_allowed_in_the_unlisted_letter_text(tmp_path: Path) -> None:
    doc = _with(
        ["reply", "letter", "unlisted_document", "en"], f"{{item}} only after the {PHRASE_8VI}."
    )
    messages = _load(tmp_path, doc)
    assert PHRASE_8VI in messages.reply.letter["unlisted_document"].en


APPROVAL_ELSEWHERE = [
    ("other letter text", ["reply", "letter", "listed_document", "en"],
     f"{{item}} {{document}} {PHRASE_8VI}"),
    ("phrase plus another approval", ["reply", "letter", "unlisted_document", "en"],
     f"{{item}} {PHRASE_8VI}; approved."),
    ("phrase in another case", ["reply", "letter", "unlisted_document", "en"],
     "{item} Approval of the concerned Deputy/Assistant Commissioner"),
    ("phrase cut short", ["reply", "letter", "unlisted_document", "en"],
     "{item} approval of the concerned Deputy Commissioner"),
    ("checklist", ["reply", "checklist", "clear_copy", "en"], f"{{item}} {PHRASE_8VI}"),
    ("open item", ["reply", "open_items", "with_ca", "en"], f"{{item}} {PHRASE_8VI}"),
    ("draft notice", ["reply", "draft_notice", "en"], f"DRAFT {PHRASE_8VI}"),
    ("notice verdict", ["notice", "verdicts", "unlisted_document", "en"],
     f"{{quote}} {PHRASE_8VI}"),
    ("system text", ["system", "escalation", "en"], PHRASE_8VI),
    ("explanation", ["explanations", "r1.why", "en"], PHRASE_8VI),
]  # fmt: skip


@pytest.mark.parametrize(
    ("where", "value"), [c[1:] for c in APPROVAL_ELSEWHERE], ids=[c[0] for c in APPROVAL_ELSEWHERE]
)
def test_approval_anywhere_else_is_still_refused(tmp_path: Path, where, value) -> None:
    with pytest.raises(JourneyLoadError) as info:
        _load(tmp_path, _with(where, value))
    assert any("banned wording" in p and "pprov" in p for p in info.value.problems)


def test_only_these_exceptions_exist() -> None:
    assert ALLOWED_PHRASES == {
        ("reply.letter.unlisted_document", "en"): PHRASE_8VI,
        **{("handoff.note", lang): sentence for lang, sentence in APP_NAME_SENTENCES.items()},
    }


@pytest.mark.parametrize("lang", LANGS)
def test_the_app_name_exception_is_only_that_sentence_in_that_text(tmp_path, lang) -> None:
    """Elsewhere in the note, or in any other text, the app name is still refused."""
    with pytest.raises(JourneyLoadError, match=r"handoff\.note.*banned wording"):
        _load(
            tmp_path,
            _with(["handoff", "note", lang], f"Manzoor bhejta hai. {APP_NAME_SENTENCES[lang]}"),
        )
    with pytest.raises(JourneyLoadError, match=r"handoff\.copy.*banned wording"):
        _load(tmp_path, _with(["handoff", "copy", lang], APP_NAME_SENTENCES[lang]))


@pytest.mark.parametrize("lang", LANGS)
def test_handoff_texts_take_no_placeholders(tmp_path, lang) -> None:
    with pytest.raises(JourneyLoadError, match=r"handoff\.button.*placeholder"):
        _load(tmp_path, _with(["handoff", "button", lang], "File {n}"))


@pytest.mark.parametrize("lang", LANGS)
def test_product_name_is_refused_even_in_the_draft_notice(tmp_path, lang) -> None:
    with pytest.raises(JourneyLoadError, match="banned wording"):
        _load(tmp_path, _with(["reply", "draft_notice", lang], "DRAFT. Manzoor submits nothing."))


def test_reply_texts_have_no_banned_word_except_the_8vi_phrase(ppob) -> None:
    """Independent of the loader: the PPOB reply texts, with only the exact phrase removed."""
    _, messages = ppob
    patterns = [re.compile(unicodedata.normalize("NFC", p), re.IGNORECASE) for p in BANNED_IN_TEST]
    exceptions = {("reply.letter.unlisted_document", "en"): PHRASE_8VI}
    for where, lang, value in messages.reply.all_texts():
        value = unicodedata.normalize("NFC", value)
        phrase = exceptions.get((where, lang))
        if phrase is not None:
            phrase = unicodedata.normalize("NFC", phrase)
            assert phrase in value, (where, lang)
            value = value.replace(phrase, "")
        hits = [p.pattern for p in patterns if p.search(value)]
        assert not hits, (where, lang, hits)


LETTER = {
    "header": "Reply in FORM GST REG-04 to the notice in FORM GST REG-03, Reference No. [Reference No. of the notice]",  # noqa: E501
    "listed_document": "Item {item}: The requested document ({document}) is enclosed.",
    "allowed_ground_a": "Item {item}: A complete and legible copy of the document is enclosed.",
    "allowed_ground_b": "Item {item}: Additional documents confirming the address of the place of business are enclosed: [list the documents].",  # noqa: E501
    "allowed_ground_c": "Item {item}: The complete address of the place of business is: [complete address]. The supporting document is enclosed.",  # noqa: E501
    "allowed_ground_d": "Item {item}: [Clarification regarding the cancelled or suspended GSTIN - to be completed with your CA]",  # noqa: E501
    "should_not_be_sought": "Item {item}: It is respectfully submitted that, as per para {para} of CBIC Instruction No. 03/2025-GST dated 17.04.2025, {document} is not required in the applicant's case. The documents listed in that paragraph for the applicant's case are enclosed.",  # noqa: E501
    "query_should_not_be_raised": "Item {item}: It is respectfully submitted that para {para} of CBIC Instruction No. 03/2025-GST dated 17.04.2025 provides that a query should not be raised by the officer seeking original physical copies of these documents. Copies of the documents are enclosed.",  # noqa: E501
    "unlisted_document": "Item {item}: It is respectfully submitted that this document is not among the documents listed for registration. Para 8(vi) of CBIC Instruction No. 03/2025-GST dated 17.04.2025 provides that a document apart from the listed documents may be sought only after the approval of the concerned Deputy/Assistant Commissioner. The applicant would be grateful to be informed whether this document is still required.",  # noqa: E501
    "needs_ca": "Item {item}: [To be completed with your CA]",
    "not_on_their_path": "Item {item}: [To be completed with your CA]",
    "closing": "The applicant requests that the application be processed on the basis of the above reply and the documents enclosed.",  # noqa: E501
    "signature": "[Name of the applicant]",
}  # fmt: skip
LETTER_CITES = {
    "header": CITE + "8(vii)",
    "allowed_ground_a": CITE + "8(v)(a)",
    "allowed_ground_b": CITE + "8(v)(b)",
    "allowed_ground_c": CITE + "8(v)(c)",
    "allowed_ground_d": CITE + "8(v)(d)",
    "unlisted_document": CITE + "8(vi)",
    "closing": CITE + "8(vii)",
}


def test_letter_texts_are_exactly_the_reviewed_ones(ppob) -> None:
    _, messages = ppob
    assert {key: entry.en for key, entry in messages.reply.letter.items()} == LETTER
    assert {k: e.cite for k, e in messages.reply.letter.items() if e.cite} == LETTER_CITES


def test_draft_notice_says_it_is_a_draft_in_every_language(ppob) -> None:
    _, messages = ppob
    notice = messages.reply.draft_notice
    assert notice.en == (
        "DRAFT: check every line before you submit it on the GST portal. "
        "This app does not submit anything."
    )
    assert notice.hi == (
        "DRAFT: GST portal par submit karne se pehle har line jaanch lein. "
        "Is app se kuch bhi apne aap submit nahi hota."
    )
    assert unicodedata.normalize("NFC", notice.hi_deva) == unicodedata.normalize(
        "NFC",
        "ड्राफ़्ट: GST पोर्टल पर सबमिट करने से पहले हर लाइन जाँच लें। इस ऐप से कुछ भी अपने आप सबमिट नहीं होता।",
    )


@pytest.mark.parametrize(
    ("messages", "expected"), [c[1:] for c in REFUSALS], ids=[c[0] for c in REFUSALS]
)
def test_refuses_bad_messages(tmp_path: Path, messages, expected: str) -> None:
    with pytest.raises(JourneyLoadError) as info:
        _load(tmp_path, messages)
    assert any(expected in p for p in info.value.problems), info.value.problems


def test_refuses_missing_messages_file(tmp_path: Path) -> None:
    folder = write_journey(tmp_path / "j")
    with pytest.raises(JourneyLoadError, match="cannot read file"):
        load_messages(folder, load_journey(folder))


def test_spoken_upload_title_matches_the_page_label(ppob) -> None:
    _, messages = ppob
    title = messages.speech["upload_title"]
    assert tuple(messages.speech) == ("upload_title",)
    assert title.hi == "Yeh {n} upload karein" and title.en == "Upload these {n}"
    assert unicodedata.normalize("NFC", title.hi_deva) == unicodedata.normalize(
        "NFC", "ये {n} अपलोड करें"
    )
    assert ("speech.upload_title", title) in list(messages.all_texts())


# ---- documents: the document check's texts ---------------------------------------------------


def test_document_texts_are_all_there_in_three_forms(ppob) -> None:
    from manzoor_rules import DOC_TYPES, DOCUMENT_DETAILS, DOCUMENT_FINDINGS, DOCUMENT_VERDICTS

    _, messages = ppob
    docs = messages.documents
    assert tuple(docs.details) == DOCUMENT_DETAILS and tuple(docs.types) == DOC_TYPES
    assert tuple(docs.verdicts) == DOCUMENT_VERDICTS
    assert tuple(docs.findings) == tuple(DOCUMENT_FINDINGS)
    for where, text in docs.all_texts():
        assert where.startswith("documents.") and all(getattr(text, lang) for lang in LANGS)
        assert (where, text) in list(messages.all_texts())


def test_ok_says_only_that_it_looks_like_the_right_document(ppob) -> None:
    _, messages = ppob
    ok = messages.documents.verdicts["OK"]
    assert ok.en == "This looks like the right document for this item."
    assert ok.hi == "Yeh is item ke liye sahi document lagta hai."
    for text in messages.documents.verdicts.values():
        for lang in LANGS:
            assert not find_banned_wording(getattr(text, lang), document=True)


def test_the_latest_receipt_texts_say_check_never_fail(ppob) -> None:
    _, messages = ppob
    old = messages.documents.findings["old_date"]
    assert old.en == (
        "CBIC asks for the latest property tax receipt. This one is from before the previous"
        " financial year; check you have no newer one."
    )


@pytest.mark.parametrize(
    "text", ["This is a valid document", "VALID copy", "yeh valid hai", "यह वैध दस्तावेज़ है", "invalid"]
)
def test_valid_is_banned_in_document_texts_only(text: str) -> None:
    assert find_banned_wording(text, document=True)
    assert not find_banned_wording(text)  # elsewhere CBIC's own "valid" may be quoted


def _docs(change):
    def apply(doc):
        change(doc["documents"])

    return _mutated(apply)


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        (
            _docs(lambda d: d["verdicts"]["OK"].update(en="This document is valid")),
            "documents.verdicts.OK.en: banned wording 'valid'",
        ),
        (
            _docs(lambda d: d["verdicts"]["OK"].update(hi="Pakka sahi hai")),
            "documents.verdicts.OK.hi: banned wording 'Pakka'",
        ),
        (
            _docs(lambda d: d["findings"]["name_missing"].update(en="No name here")),
            "documents.findings.name_missing.en: must use {whose}",
        ),
        (
            _docs(lambda d: d["findings"]["not_legible"].update(en="Blurred {date}")),
            "documents.findings.not_legible.en",
        ),
        (_docs(lambda d: d["findings"].pop("odd_date")), "'odd_date' is a required property"),
        (_docs(lambda d: d["types"].update(pan_card=dict(TEXT))), "Additional properties"),
        (_docs(lambda d: d.pop("details")), "'details' is a required property"),
    ],
)
def test_refuses_bad_document_texts(tmp_path: Path, messages, expected: str) -> None:
    with pytest.raises(JourneyLoadError) as info:
        _load(tmp_path, messages)
    assert any(expected in p for p in info.value.problems), info.value.problems


def test_no_document_text_has_a_name_placeholder(ppob) -> None:
    """A document result never contains a name: it says "the owner's name" or "your name"
    (documents.whose). No document text may hold a placeholder that a name would fill."""
    from manzoor_rules import DOCUMENT_FINDINGS

    _, messages = ppob
    placeholders = {name for names in DOCUMENT_FINDINGS.values() for name in names}
    assert placeholders == {"accepted", "whose"}  # the types, and whose name: never a name
    for where, text in messages.documents.all_texts():
        for lang in LANGS:
            used = set(re.findall(r"{(\w+)}", getattr(text, lang)))
            assert used <= placeholders, (where, lang, used)
            assert "{name}" not in getattr(text, lang), (where, lang)
    assert messages.documents.whose["owner_name"].en == "the owner's name"
    assert messages.documents.whose["applicant_name"].en == "your name"


@pytest.mark.parametrize(
    ("key", "texts"),
    [
        (
            "wrong_file",
            (
                "Yeh file nahi khul payi. Photo ya PDF bhejein.",
                "यह फ़ाइल नहीं खुल पाई। फ़ोटो या PDF भेजें।",
                "This file could not be opened. Send a photo or a PDF.",
            ),
        ),
        (
            "too_big",
            (
                "Yeh file bahut badi hai. 5 MB se chhoti photo ya PDF bhejein.",
                "यह फ़ाइल बहुत बड़ी है। 5 MB से छोटी फ़ोटो या PDF भेजें।",
                "This file is too big. Send a photo or PDF under 5 MB.",
            ),
        ),
    ],
)
def test_the_refusal_texts(ppob, key, texts) -> None:
    _, messages = ppob
    refusal = messages.documents.refusals[key]
    assert (refusal.hi, refusal.hi_deva, refusal.en) == texts
