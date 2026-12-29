"""Intake agent v0 with FakeProvider only."""

import json
import re
from pathlib import Path

import pytest
from rules_helpers import (
    documents_section,
    handoff_section,
    notice_section,
    preflight_section,
    reply_section,
    speech_section,
    whatif_section,
)

from manzoor_agents import (
    ESCALATION_REASON,
    MAX_TRIES,
    REJECTIONS,
    SYSTEM_PROMPT,
    Asked,
    Escalation,
    Finished,
    IntakeAgent,
    ServiceUnavailable,
    evidence_found,
    extraction_schema,
    rejection_reason,
)
from manzoor_agents.llm import FakeProvider, LLMError
from manzoor_rules import (
    JOURNEYS_DIR,
    Conflict,
    Decision,
    Status,
    load_journey,
    load_messages,
)

PPOB = JOURNEYS_DIR / "gst_registration_proprietorship"
SPOUSE = "owned_by_spouse_or_relative_or_other"


@pytest.fixture(scope="module")
def ppob():
    journey = load_journey(PPOB)
    return journey, load_messages(PPOB, journey)


class Script:
    """Plays the user's side: returns the answers in order, records each question asked."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    def __call__(self, question: str) -> str:
        self.asked.append(question)
        return self.answers.pop(0)


def clear(value, evidence: str) -> dict:
    return {"value": value, "evidence": evidence, "status": "clear"}


RAMESH_PREMISES = "Dukaan ghar mein hai, ghar meri wife ke naam pe hai."
RAMESH_SEZ = "Nahi ji, SEZ mein nahi hai."


def ramesh_llm() -> FakeProvider:
    return FakeProvider(
        [clear(SPOUSE, "ghar meri wife ke naam pe hai"), clear(False, "SEZ mein nahi hai")]
    )


# ---- happy path ---------------------------------------------------------------------------


@pytest.mark.parametrize("lang", ["hi", "hi_deva", "en"])
def test_ramesh_reaches_the_6a_iii_decision_with_explanations(ppob, lang: str) -> None:
    journey, messages = ppob
    user = Script(RAMESH_PREMISES, RAMESH_SEZ)
    result = IntakeAgent(journey, messages, ramesh_llm(), lang=lang).run(user)

    assert user.asked == [
        getattr(messages.questions["premises_type"].text, lang),
        getattr(messages.questions["in_sez"].text, lang),
    ]
    assert isinstance(result, Finished)
    assert isinstance(result.result, Decision)
    assert dict(result.facts) == {"premises_type": SPOUSE, "in_sez": False}
    rows = {e.requirement_id: e for e in result.explanations}
    assert len(rows) == 13
    for requirement in ("consent_letter", "identity_proof_consenter", "ownership_proof_consenter"):
        row = rows[requirement]
        assert row.status is Status.CONFIRMED
        assert row.cite == "CBIC Instruction 03/2025, para 6A(iii)"
        assert row.explanation == getattr(messages.explanations[row.explanation_key].text, lang)
    demand = rows["registered_rent_agreement_demand"]
    assert demand.explanation_key == "registered_rent_agreement_demand.iii.should_not_be_sought"
    assert all(e.explanation for e in result.explanations)


def test_known_facts_are_not_asked_again(ppob) -> None:
    journey, messages = ppob
    user = Script(RAMESH_SEZ)
    llm = FakeProvider([clear(False, "SEZ mein nahi hai")])
    result = IntakeAgent(journey, messages, llm).run(user, facts={"premises_type": SPOUSE})
    assert user.asked == [messages.questions["in_sez"].text.hi]
    assert isinstance(result, Finished)


# ---- rejected answers ---------------------------------------------------------------------


def test_evidence_not_in_answer_is_re_asked_then_accepted(ppob) -> None:
    journey, messages = ppob
    user = Script("Wife ke naam pe hai", "Wife ke naam pe hai", RAMESH_SEZ)
    llm = FakeProvider(
        [
            clear(SPOUSE, "meri patni ki jagah hai"),  # not what the person said
            clear(SPOUSE, "wife ke naam pe"),
            clear(False, "SEZ mein nahi"),
        ]
    )
    result = IntakeAgent(journey, messages, llm).run(user)
    question = messages.questions["premises_type"].text.hi
    assert user.asked[:2] == [question, f"{messages.system['reask'].hi}\n{question}"]
    assert isinstance(result, Finished)


@pytest.mark.parametrize("lang", ["hi", "hi_deva", "en"])
def test_reask_shows_the_system_text_then_the_same_question(ppob, lang: str) -> None:
    journey, messages = ppob
    user = Script("hmm", "wife ke naam pe", RAMESH_SEZ)
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider([unclear, clear(SPOUSE, "wife ke naam pe"), clear(False, "SEZ mein nahi")])
    IntakeAgent(journey, messages, llm, lang=lang).run(user)
    reask = getattr(messages.system["reask"], lang)
    question = getattr(messages.questions["premises_type"].text, lang)
    assert user.asked[1] == f"{reask}\n{question}"
    # The LLM is told the question itself, not the re-ask prefix.
    assert f"Question the person was asked: {question}\n" in llm.requests[1].user_message
    assert reask not in llm.requests[1].user_message


def test_two_failures_on_one_fact_escalate_without_guessing(ppob) -> None:
    journey, messages = ppob
    user = Script("pata nahi", "kuch bhi")
    llm = FakeProvider([clear(SPOUSE, "wife"), clear(SPOUSE, "wife")])
    result = IntakeAgent(journey, messages, llm).run(user)
    assert isinstance(result, Escalation)
    assert result.reason == ESCALATION_REASON == "CA should review"
    assert result.fact == "premises_type"
    assert result.answers == ("pata nahi", "kuch bhi")
    assert dict(result.facts) == {}  # nothing guessed
    assert len(llm.requests) == MAX_TRIES == 2
    assert result.text == messages.system["escalation"].hi


@pytest.mark.parametrize("lang", ["hi", "hi_deva", "en"])
def test_two_unclear_answers_still_escalate(ppob, lang: str) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider([unclear, unclear])
    result = IntakeAgent(journey, messages, llm, lang=lang).run(Script("hmm", "shayad"))
    assert isinstance(result, Escalation)
    assert result.text == getattr(messages.system["escalation"], lang)


# ---- provider failures are not the user's fault ---------------------------------------------


@pytest.mark.parametrize("lang", ["hi", "hi_deva", "en"])
def test_one_provider_error_gives_service_unavailable(ppob, lang: str) -> None:
    journey, messages = ppob
    llm = FakeProvider([LLMError("timeout")])
    user = Script(RAMESH_PREMISES)
    result = IntakeAgent(journey, messages, llm, lang=lang).run(user)
    assert isinstance(result, ServiceUnavailable)
    assert (result.fact, dict(result.facts), result.failed_tries) == ("premises_type", {}, 0)
    assert result.text == getattr(messages.system["service_unavailable"], lang)
    assert len(user.asked) == 1


def test_provider_error_does_not_count_as_a_try(ppob) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider([clear(SPOUSE, "wife ke naam"), unclear, LLMError("bad JSON")])
    result = IntakeAgent(journey, messages, llm).run(Script("wife ke naam", "hmm", "nahi ji"))
    # One unclear answer + one provider error on in_sez: still one failed try, no Escalation.
    assert isinstance(result, ServiceUnavailable)
    assert (result.fact, result.failed_tries) == ("in_sez", 1)
    assert dict(result.facts) == {"premises_type": SPOUSE}


@pytest.mark.parametrize("blank", ["", "   ", "\t \n"])
def test_blank_answer_is_re_asked_without_calling_the_provider(ppob, blank: str) -> None:
    journey, messages = ppob
    user = Script(blank, blank, blank, RAMESH_PREMISES, RAMESH_SEZ)
    llm = ramesh_llm()
    result = IntakeAgent(journey, messages, llm).run(user)
    question = messages.questions["premises_type"].text.hi
    reask = f"{messages.system['reask'].hi}\n{question}"
    assert user.asked[:4] == [question, reask, reask, reask]
    # Three blank answers: no provider call, and not counted (MAX_TRIES is 2, no Escalation).
    assert len(llm.requests) == len(llm.calls) == 2
    assert llm.requests[0].user_message.endswith(f"<<<ANSWER\n{RAMESH_PREMISES}\nANSWER>>>")
    assert isinstance(result, Finished)


def test_blank_answer_after_a_failed_try_does_not_add_a_try(ppob) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider([unclear, clear(SPOUSE, "wife"), clear(False, "nahi")])
    result = IntakeAgent(journey, messages, llm).run(Script("hmm", "", "wife", "nahi"))
    assert isinstance(result, Finished)
    assert len(llm.requests) == 3


@pytest.mark.parametrize("lang", ["hi", "hi_deva", "en"])
@pytest.mark.parametrize(
    "answer",
    [
        "Manzoor ho jaayega?",
        "pakka approve hoga na?",
        "मंज़ूर हो जाएगा?",
        "pakka ho jaayega na?",
        "पास होगा?",
        "kya mera registration pakka ho payega",  # kya ... ho
        "Will it be approved",
        "क्या यह मंज़ूर है",
        "pakka milega na",
    ],
)
def test_asking_for_the_outcome_gets_the_outcome_reply_and_is_not_a_try(
    ppob, answer: str, lang: str
) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider([unclear, clear(SPOUSE, "wife ke naam"), clear(False, "nahi")])
    agent = IntakeAgent(journey, messages, llm, lang=lang)
    first = agent.start()
    tried = agent.answer(first, "hmm")  # one unclear answer: one failed try
    assert isinstance(tried, Asked) and tried.failed_tries == 1
    turn = agent.answer(tried, answer)
    reply = getattr(messages.system["outcome_question"], lang)
    assert turn == Asked(
        "premises_type",
        first.question,
        reply,
        first.facts,
        failed_tries=1,  # not counted: a second unclear answer would have escalated
        answers=("hmm",),
        rejected="outcome_question",
    )
    assert rejection_reason(turn) == "outcome_question" and len(llm.requests) == 1
    # Still one more try left: a clear answer goes on.
    done = agent.answer(agent.answer(turn, "wife ke naam"), "nahi")
    assert isinstance(done, Finished) and len(llm.requests) == 3


@pytest.mark.parametrize(
    "answer",
    [
        "haan pakka",
        "pakka makaan hai",
        "haan pakka hai",
        "Haan, Manzoor bhai ki dukaan hai",  # an approval word, but no question cue
        "Mere pass bijli ka bill hai?",  # a cue, but "pass" means "have"
        "मेरे पास बिजली का बिल है?",
        "घर के पास है?",
        "Dukaan ghar mein hai?",  # a cue, no approval word
    ],
)
def test_a_chat_answer_without_both_an_approval_word_and_a_cue_is_read(ppob, answer) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider([unclear])
    agent = IntakeAgent(journey, messages, llm)
    turn = agent.answer(agent.start(), answer)
    assert rejection_reason(turn) == "status_unclear"  # sent to the LLM as usual
    assert llm.requests[0].user_message.endswith(f"<<<ANSWER\n{answer}\nANSWER>>>")


def test_an_outcome_question_is_shown_with_the_question_in_run(ppob) -> None:
    journey, messages = ppob
    user = Script("Manzoor ho jaayega?", RAMESH_PREMISES, RAMESH_SEZ)
    result = IntakeAgent(journey, messages, ramesh_llm()).run(user)
    question = messages.questions["premises_type"].text.hi
    assert user.asked[1] == f"{messages.system['outcome_question'].hi}\n{question}"
    assert isinstance(result, Finished)


def test_service_unavailable_carries_the_provider_error_for_debugging(ppob) -> None:
    journey, messages = ppob
    llm = FakeProvider([LLMError("Gemini call failed: TimeoutError: slow")])
    result = IntakeAgent(journey, messages, llm).run(Script("wife"))
    assert isinstance(result, ServiceUnavailable)
    assert result.error == "LLMError: Gemini call failed: TimeoutError: slow"


def test_resume_keeps_the_count_one_earlier_failure_plus_one_more_escalates(ppob) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    agent = IntakeAgent(journey, messages, FakeProvider([unclear, LLMError("timeout")]))
    paused = agent.run(Script("hmm", "wife ke naam"))
    assert isinstance(paused, ServiceUnavailable)
    assert (paused.fact, paused.failed_tries) == ("premises_type", 1)

    agent.llm = FakeProvider([unclear])
    user = Script("pata nahi")
    result = agent.run(user, facts=paused.facts, failed_tries=paused.failed_tries)
    assert isinstance(result, Escalation)
    assert (result.fact, result.answers) == ("premises_type", ("pata nahi",))
    assert len(user.asked) == 1 and len(agent.llm.requests) == 1


def test_earlier_failures_apply_to_the_first_fact_only(ppob) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider(
        [clear(SPOUSE, "wife"), unclear, clear(False, "nahi")]
    )  # in_sez gets its own 2 tries
    result = IntakeAgent(journey, messages, llm).run(Script("wife", "hmm", "nahi"), failed_tries=1)
    assert isinstance(result, Finished)


def test_service_unavailable_again_reports_the_total_count(ppob) -> None:
    journey, messages = ppob
    llm = FakeProvider([LLMError("still down")])
    result = IntakeAgent(journey, messages, llm).run(Script("wife"), failed_tries=1)
    assert isinstance(result, ServiceUnavailable) and result.failed_tries == 1


@pytest.mark.parametrize("bad", [-1, MAX_TRIES])
def test_failed_tries_out_of_range_is_refused(ppob, bad: int) -> None:
    journey, messages = ppob
    with pytest.raises(ValueError, match="failed_tries must be from 0 to 1"):
        IntakeAgent(journey, messages, FakeProvider([])).run(Script(), failed_tries=bad)


def test_conversation_resumes_from_the_same_facts_after_service_unavailable(ppob) -> None:
    journey, messages = ppob
    agent = IntakeAgent(journey, messages, FakeProvider([clear(SPOUSE, "wife"), LLMError("x")]))
    paused = agent.run(Script("wife", RAMESH_SEZ))
    assert isinstance(paused, ServiceUnavailable)

    agent.llm = FakeProvider([clear(False, "SEZ mein nahi")])
    user = Script(RAMESH_SEZ)
    result = agent.run(user, facts=paused.facts)
    assert user.asked == [messages.questions["in_sez"].text.hi]  # fresh count, no re-ask prefix
    assert isinstance(result, Finished)
    assert dict(result.facts) == {"premises_type": SPOUSE, "in_sez": False}


def test_escalation_keeps_facts_already_given(ppob) -> None:
    journey, messages = ppob
    llm = FakeProvider(
        [clear(SPOUSE, "wife ke naam"), {"value": None, "evidence": "", "status": "unclear"},
         {"value": None, "evidence": "", "status": "unclear"}]
    )  # fmt: skip
    result = IntakeAgent(journey, messages, llm).run(Script("wife ke naam", "hmm", "shayad"))
    assert isinstance(result, Escalation)
    assert (result.fact, dict(result.facts)) == ("in_sez", {"premises_type": SPOUSE})


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(clear("palace", "palace"), id="value outside the allowed set"),
        pytest.param({"value": SPOUSE, "evidence": "wife", "status": "unclear"}, id="unclear"),
        pytest.param(clear(None, "wife"), id="clear but null value"),
        pytest.param(clear(SPOUSE, ""), id="empty evidence"),
        pytest.param(clear(SPOUSE, "   "), id="blank evidence"),
        pytest.param({"value": SPOUSE, "status": "clear"}, id="no evidence"),
        pytest.param(clear(True, "wife"), id="bool for an enum fact"),
        pytest.param({"status": "maybe"}, id="malformed"),
    ],
)
def test_rejected_answer_is_asked_again(ppob, bad) -> None:
    journey, messages = ppob
    user = Script("wife ke naam pe", "wife ke naam pe", RAMESH_SEZ)
    llm = FakeProvider([bad, clear(SPOUSE, "wife ke naam pe"), clear(False, "SEZ mein nahi")])
    result = IntakeAgent(journey, messages, llm).run(user)
    question = messages.questions["premises_type"].text.hi
    assert user.asked[:2] == [question, f"{messages.system['reask'].hi}\n{question}"]
    assert isinstance(result, Finished)
    assert result.facts["premises_type"] == SPOUSE


def test_string_for_a_bool_fact_is_rejected(ppob) -> None:
    journey, messages = ppob
    user = Script("wife", "nahi", "nahi")
    llm = FakeProvider([clear(SPOUSE, "wife"), clear("no", "nahi"), clear(False, "nahi")])
    result = IntakeAgent(journey, messages, llm).run(user)
    question = messages.questions["in_sez"].text.hi
    assert user.asked[1:] == [question, f"{messages.system['reask'].hi}\n{question}"]
    assert result.facts["in_sez"] is False


@pytest.mark.parametrize(
    ("evidence", "answer", "found"),
    [
        ("Wife  ke   NAAM", "ghar meri wife ke naam pe hai", True),
        ("नहीं है", "जी, नहीं   है", True),
        ("wife ka", "ghar meri wife ke naam pe hai", False),
        ("", "anything", False),
    ],
)
def test_evidence_match_ignores_case_and_spacing_only(evidence, answer, found) -> None:
    assert evidence_found(evidence, answer) is found


VOICE = "Papa ka ghar hai, wahi dukan hai."


@pytest.mark.parametrize(
    ("evidence", "answer", "found"),
    [
        ("papa ka ghar hai", VOICE, True),
        ("wahi dukaan hai", VOICE, True),  # dukaan / dukan: one edit, 4+ letters
        ("Papa ka ghar hai wahi dukan hai", VOICE, True),  # commas dropped by the LLM
        ("nahi", "Nahi.", True),
        ("kiraya pe", "Kiraye pe hai", True),
        ("नहीं, ज़मीन मेरी है", "जी नहीं। जमीन मेरी है॥", True),  # nukta and danda
        ("जमीन मेरी", "ज़मीन मेरी है", True),
        ("mera apna ghar", VOICE, False),  # words never said
        ("a", "a ghar", False),  # one letter
        ("ka ha", "ka ha hai", False),  # no token of 3+ letters
        ("No", "No.", True),  # the whole answer: any length
        ("ना", "ना", True),
        ("no", "no idea yaar", False),  # short, and only part of the answer
        ("...", "...", False),  # nothing left after cleaning
        ("ghar ka papa", VOICE, False),  # same words, other order
        ("papa ghar", VOICE, False),  # a word in between: not one run
        ("dukaaan", VOICE, False),  # two edits
        ("ghr", VOICE, False),  # 3 letters: exact only
        ("wahi dukan hai aur", VOICE, False),  # runs past the answer
        ("...", VOICE, False),  # punctuation only
    ],
)
def test_evidence_match_is_tolerant_but_grounded(evidence, answer, found) -> None:
    assert evidence_found(evidence, answer) is found


def _rejected(ppob, response, answer="Papa ka ghar hai", facts=None):
    journey, messages = ppob
    agent = IntakeAgent(journey, messages, FakeProvider([response]))
    asked = Asked("premises_type", "q", None, facts or {})
    return agent.answer(asked, answer)


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        ({"value": None, "evidence": "", "status": "unclear"}, "status_unclear"),
        (clear(None, "papa ka ghar"), "value_not_allowed"),
        (clear("palace", "papa ka ghar"), "value_not_allowed"),
        (clear(True, "papa ka ghar"), "value_not_allowed"),  # a bool for an enum fact
        (clear(SPOUSE, "mera apna ghar"), "evidence_not_found"),
        ({"value": SPOUSE, "evidence": 7, "status": "clear"}, "evidence_not_found"),
    ],
)
def test_each_rejection_carries_its_reason_code(ppob, response, reason) -> None:
    turn = _rejected(ppob, response)
    assert isinstance(turn, Asked) and turn.reask is not None
    assert turn.rejected == reason == rejection_reason(turn) and reason in REJECTIONS


def test_a_bool_value_must_be_a_real_bool(ppob) -> None:
    journey, messages = ppob
    agent = IntakeAgent(journey, messages, FakeProvider([clear(0, "nahi")]))
    turn = agent.answer(Asked("in_sez", "q", None, {"premises_type": SPOUSE}), "nahi")
    assert turn.rejected == "value_not_allowed"  # 0 == False, but it is not a bool


def test_validate_failed_when_the_facts_cannot_be_validated(ppob) -> None:
    turn = _rejected(ppob, clear(SPOUSE, "papa ka ghar"), facts={"no_such_fact": True})
    assert turn.rejected == "validate_failed"


def test_empty_provider_error_escalation_and_accepted_reasons(ppob) -> None:
    journey, messages = ppob
    asked = Asked("premises_type", "q", None, {})
    agent = IntakeAgent(journey, messages, FakeProvider([LLMError("down")]))
    assert agent.answer(asked, "   ").rejected == "empty"
    assert rejection_reason(agent.answer(asked, "x")) == "provider_error"
    last = Asked("premises_type", "q", "reask", {}, failed_tries=MAX_TRIES - 1)
    agent = IntakeAgent(journey, messages, FakeProvider([clear(SPOUSE, "palace")]))
    escalated = agent.answer(last, "papa ka ghar")
    assert isinstance(escalated, Escalation) and rejection_reason(escalated) == "evidence_not_found"
    agent = IntakeAgent(journey, messages, FakeProvider([clear(SPOUSE, "papa ka ghar")]))
    accepted = agent.answer(asked, VOICE)
    assert isinstance(accepted, Asked) and accepted.fact == "in_sez"
    assert rejection_reason(accepted) is None and rejection_reason(object()) is None


# ---- what the LLM sees --------------------------------------------------------------------


def _forbidden_texts(journey, messages) -> set[str]:
    texts = {"CBIC", "Para 6A", "should_not_be_sought"}
    for rule in journey.rules:
        texts |= {rule.id, rule.description, rule.requirement_id, rule.explanation_key}
        texts |= set(re.findall(r'"([^"]+)"', rule.description))  # verbatim quotes
    for explanation in messages.explanations.values():
        texts |= {explanation.cite, explanation.text.hi, explanation.text.hi_deva,
                  explanation.text.en}  # fmt: skip
    return texts


def test_llm_sees_no_rules_and_no_explanations(ppob) -> None:
    journey, messages = ppob
    llm = ramesh_llm()
    IntakeAgent(journey, messages, llm).run(Script(RAMESH_PREMISES, RAMESH_SEZ))
    forbidden = _forbidden_texts(journey, messages)
    assert {r.system_prompt for r in llm.requests} == {SYSTEM_PROMPT}
    for request in llm.requests:
        for text in forbidden:
            assert text not in request.system_prompt, text
            assert text not in request.user_message, text


def test_llm_gets_only_the_one_fact_and_its_allowed_values(ppob) -> None:
    journey, messages = ppob
    llm = ramesh_llm()
    IntakeAgent(journey, messages, llm).run(Script(RAMESH_PREMISES, RAMESH_SEZ))
    first, second = llm.requests
    assert first.schema == extraction_schema(journey.facts["premises_type"])
    assert first.schema["properties"]["value"]["anyOf"][0]["enum"] == list(
        journey.facts["premises_type"].allowed
    )
    assert second.schema["properties"]["value"]["anyOf"][0] == {"type": "boolean"}
    assert first.user_message.endswith(f"<<<ANSWER\n{RAMESH_PREMISES}\nANSWER>>>")
    assert "in_sez" not in first.user_message
    assert '- "shared": Shared with someone | Kisi ke saath share ki hui' in first.user_message
    assert "- false: No | Nahi | नहीं" in second.user_message


# ---- Conflict, no_rule_matched, unsupported journeys ---------------------------------------

FACTS_YAML = """
facts:
  - {name: a, type: bool, question_hint: "a?", blocking_weight: 2}
  - {name: b, type: bool, question_hint: "b?", blocking_weight: 1}
"""
SOURCE = (
    '{title: t, clause: "TOY - not real law", url: "https://example.com",'
    ' retrieved_on: "2026-12-27"}'
)
RULES_YAML = f"""
rules:
  - {{id: r1, description: d, requirement_id: q, when: {{eq: {{fact: a, value: true}}}},
      then: {{status: CONFIRMED, explanation_key: r1.why}}, source: {SOURCE}}}
  - {{id: r2, description: d, requirement_id: q, when: {{eq: {{fact: b, value: true}}}},
      then: {{status: INAPPLICABLE, explanation_key: r2.why}}, source: {SOURCE}}}
  - {{id: r3, description: d, requirement_id: z, when: {{eq: {{fact: a, value: false}}}},
      then: {{status: CONFIRMED, explanation_key: r3.why}}, source: {SOURCE}}}
"""
TEXT = '{hi: "x", hi_deva: "x", en: "x"}'
_NOTICE = json.dumps(notice_section(["q", "z"]))  # JSON is valid YAML
_REPLY = json.dumps(reply_section())
_SPEECH = json.dumps(speech_section())
_DOCUMENTS = json.dumps(documents_section())
_PREFLIGHT = json.dumps(preflight_section())
_WHATIF = json.dumps(whatif_section(facts=("a", "b")))
_HANDOFF = json.dumps(handoff_section())
MESSAGES_YAML = f"""
documents: {_DOCUMENTS}
notice: {_NOTICE}
reply: {_REPLY}
speech: {_SPEECH}
preflight: {_PREFLIGHT}
whatif: {_WHATIF}
handoff: {_HANDOFF}
system: {{reask: {TEXT}, name_reask: {TEXT}, escalation: {TEXT}, notice_escalation: {TEXT},
  service_unavailable: {TEXT}, outcome_question: {TEXT}}}
questions:
  a: {{hi: "A hi?", hi_deva: "A deva?", en: "A en?", answers: {{"true": {TEXT}, "false": {TEXT}}}}}
  b: {{hi: "B hi?", hi_deva: "B deva?", en: "B en?", answers: {{"true": {TEXT}, "false": {TEXT}}}}}
explanations:
  r1.why: {{cite: "TOY, TOY - not real law", hi: "r1 hi", hi_deva: "r1 deva", en: "r1 en"}}
  r2.why: {{cite: "TOY, TOY - not real law", hi: "r2 hi", hi_deva: "r2 deva", en: "r2 en"}}
  r3.why: {{cite: "TOY, TOY - not real law", hi: "r3 hi", hi_deva: "r3 deva", en: "r3 en"}}
"""


@pytest.fixture
def small(tmp_path: Path):
    for name, text in (("facts", FACTS_YAML), ("rules", RULES_YAML), ("messages", MESSAGES_YAML)):
        (tmp_path / f"{name}.yaml").write_text(text, encoding="utf-8")
    journey = load_journey(tmp_path)
    return journey, load_messages(tmp_path, journey)


def test_conflict_is_returned_with_each_conflicting_rules_explanation(small) -> None:
    journey, messages = small
    llm = FakeProvider([clear(True, "haan"), clear(True, "haan")])
    result = IntakeAgent(journey, messages, llm, lang="en").run(Script("haan", "haan"))
    assert isinstance(result, Finished)
    assert isinstance(result.result, Conflict)
    assert [(e.rule_id, e.status, e.explanation) for e in result.explanations] == [
        ("r1", Status.CONFIRMED, "r1 en"),
        ("r2", Status.INAPPLICABLE, "r2 en"),
    ]


def test_no_rule_matched_has_no_explanation_text(small) -> None:
    journey, messages = small
    llm = FakeProvider([clear(True, "haan"), clear(False, "nahi")])
    result = IntakeAgent(journey, messages, llm, lang="hi_deva").run(Script("haan", "nahi"))
    rows = {e.requirement_id: e for e in result.explanations}
    assert (rows["q"].rule_id, rows["q"].explanation) == ("r1", "r1 deva")
    z = rows["z"]
    assert (z.status, z.reason, z.explanation, z.cite) == (
        Status.UNRESOLVED,
        "no_rule_matched",
        None,
        None,
    )


def test_unknown_language_is_refused(ppob) -> None:
    journey, messages = ppob
    with pytest.raises(ValueError, match="lang must be one of hi, hi_deva, en"):
        IntakeAgent(journey, messages, FakeProvider([]), lang="fr")


def test_journeys_with_number_or_str_facts_are_refused() -> None:
    toy = load_journey(JOURNEYS_DIR / "example_toy")
    with pytest.raises(ValueError, match="bool and enum facts only"):
        IntakeAgent(toy, messages=None, llm=FakeProvider([]))  # type: ignore[arg-type]


def test_his_words_for_accepted_answers_are_carried_hidden_from_repr(ppob) -> None:
    journey, messages = ppob
    unclear = {"value": None, "evidence": "", "status": "unclear"}
    llm = FakeProvider([clear(SPOUSE, "wife ke naam"), unclear, unclear])
    agent = IntakeAgent(journey, messages, llm)
    first = agent.start()
    assert dict(first.evidence) == {}
    second = agent.answer(first, RAMESH_PREMISES)
    assert dict(second.evidence) == {"premises_type": "wife ke naam"}
    retried = agent.answer(second, "hmm")  # a rejected answer keeps the words so far
    assert dict(retried.evidence) == {"premises_type": "wife ke naam"}
    escalated = agent.answer(retried, "pata nahi")
    assert isinstance(escalated, Escalation)
    assert dict(escalated.evidence) == {"premises_type": "wife ke naam"}
    for turn in (second, retried, escalated):
        assert "wife ke naam" not in repr(turn)


def test_finished_carries_every_accepted_answers_words(ppob) -> None:
    journey, messages = ppob
    result = IntakeAgent(journey, messages, ramesh_llm()).run(Script(RAMESH_PREMISES, RAMESH_SEZ))
    assert isinstance(result, Finished)
    assert dict(result.evidence) == {
        "premises_type": "ghar meri wife ke naam pe hai",
        "in_sez": "SEZ mein nahi hai",
    }
    assert "wife" not in repr(result)
