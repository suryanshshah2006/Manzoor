"""messages.yaml: loading, validation, and wording rules for the PPOB journey."""

import copy
import re
import unicodedata
from pathlib import Path

import pytest
import yaml
from rules_helpers import notice_section, write_journey

from manzoor_rules import (
    JOURNEYS_DIR,
    LANGS,
    FactType,
    JourneyLoadError,
    Status,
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


def test_system_texts_are_exactly_the_four_reviewed_ones(ppob) -> None:
    _, messages = ppob
    assert (
        tuple(messages.system)
        == SYSTEM_KEYS
        == ("reask", "escalation", "notice_escalation", "service_unavailable")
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
        para = rule.source.clause.removeprefix("Para ")
        assert messages.explanations[rule.explanation_key].cite == (
            f"CBIC Instruction 03/2025, para {para}"
        ), rule.id


# Independent of the loader's own list: the words of non-negotiable rule 2, both scripts.
BANNED_IN_TEST = [
    r"approv", r"guarant", r"complian", r"certify", r"certified", r"\bpakk", r"manzoo?r",
    r"ho jayega", r"मंज़ूर", r"मंजूर", r"पक्क", r"गारंट", r"अप्रूव", r"कंप्लायंट", r"सर्टिफाई",
]  # fmt: skip


def test_no_banned_word_anywhere_in_either_script(ppob) -> None:
    _, messages = ppob
    patterns = [re.compile(unicodedata.normalize("NFC", p), re.IGNORECASE) for p in BANNED_IN_TEST]
    for where, text in messages.all_texts():
        for lang in LANGS:
            value = unicodedata.normalize("NFC", getattr(text, lang))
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
]  # fmt: skip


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
