"""IntakeAgent.start()/answer(): the turn-based steps the web API uses (run() loops over them)."""

import pytest

from manzoor_agents import MAX_TRIES, Asked, Escalation, Finished, IntakeAgent, ServiceUnavailable
from manzoor_agents.llm import FakeProvider, LLMError
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages

PPOB = JOURNEYS_DIR / "gst_registration_proprietorship"
SPOUSE = "owned_by_spouse_or_relative_or_other"
UNCLEAR = {"value": None, "evidence": "", "status": "unclear"}


@pytest.fixture(scope="module")
def ppob():
    journey = load_journey(PPOB)
    return journey, load_messages(PPOB, journey)


def agent(ppob, *responses, lang="en") -> IntakeAgent:
    journey, messages = ppob
    return IntakeAgent(journey, messages, FakeProvider(list(responses)), lang)


def test_start_asks_the_first_fact(ppob) -> None:
    _, messages = ppob
    asked = agent(ppob).start()
    assert isinstance(asked, Asked)
    assert (asked.fact, asked.reask, asked.failed_tries, asked.answers) == (
        "premises_type",
        None,
        0,
        (),
    )
    assert asked.text == asked.question == messages.questions["premises_type"].text.en


def test_start_with_every_fact_known_is_finished(ppob) -> None:
    done = agent(ppob).start({"premises_type": SPOUSE, "in_sez": False})
    assert isinstance(done, Finished) and done.result.kind == "DECISION"


def test_start_refuses_a_bad_failed_tries(ppob) -> None:
    with pytest.raises(ValueError, match="failed_tries must be from 0 to 1"):
        agent(ppob).start(failed_tries=MAX_TRIES)


def test_answer_steps_through_reask_service_failure_and_escalation(ppob) -> None:
    _, messages = ppob
    steps = agent(ppob, UNCLEAR, LLMError("down"), UNCLEAR)
    asked = steps.start()
    blank = steps.answer(asked, "  ")
    assert blank.reask == messages.system["reask"].en and blank.failed_tries == 0
    assert blank.text == f"{blank.reask}\n{blank.question}"
    once = steps.answer(blank, "not sure")
    assert isinstance(once, Asked) and once.failed_tries == 1 and once.answers == ("not sure",)
    down = steps.answer(once, "wife")
    assert isinstance(down, ServiceUnavailable) and down.failed_tries == 1
    final = steps.answer(once, "hmm")  # the caller keeps `once` and tries again
    assert isinstance(final, Escalation) and final.answers == ("not sure", "hmm")


def test_accepted_answer_moves_to_the_next_fact(ppob) -> None:
    steps = agent(ppob, {"value": SPOUSE, "evidence": "wife", "status": "clear"})
    nxt = steps.answer(steps.start(), "my wife's house")
    assert (
        isinstance(nxt, Asked) and nxt.fact == "in_sez" and nxt.facts == {"premises_type": SPOUSE}
    )
