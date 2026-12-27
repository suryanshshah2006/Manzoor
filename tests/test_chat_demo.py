"""tools/chat_demo.py debug output: shows why the provider failed, never the key.

Loads the module without running main(), so the real .env is never read and nothing is sent.
"""

import _thread
import importlib.util
import socket
import threading
import time
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import pytest
from google.genai import errors
from pydantic import SecretStr

from manzoor_agents import IntakeAgent, ServiceUnavailable
from manzoor_agents.llm import FakeProvider, GeminiProvider, LLMError
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages

KEY = "AIza-TEST-not-a-real-key-789"
DEMO = Path(__file__).resolve().parents[1] / "tools" / "chat_demo.py"


@pytest.fixture(scope="module")
def demo():
    spec = importlib.util.spec_from_file_location("chat_demo", DEMO)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


class FailingModels:
    def generate_content(self, **kwargs):
        raise PermissionError(f"403 API key {KEY} was rejected")


def test_debug_line_shows_error_type_and_scrubbed_message_not_the_key(demo) -> None:
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    llm = GeminiProvider(SecretStr(KEY), "gemini-test", SimpleNamespace(models=FailingModels()))
    result = IntakeAgent(journey, load_messages(pack, journey), llm).run(lambda q: "wife")
    assert isinstance(result, ServiceUnavailable)

    line = demo.service_debug_line(result, SecretStr(KEY))
    assert "LLMError" in line and "PermissionError" in line
    assert "403 API key ********** was rejected" in line
    assert "premises_type" in line
    assert KEY not in line


def test_debug_line_masks_the_key_even_if_a_provider_did_not(demo) -> None:
    result = ServiceUnavailable(
        "in_sez", MappingProxyType({}), 0, "text", f"LLMError: leaked {KEY}"
    )
    line = demo.service_debug_line(result, SecretStr(KEY))
    assert KEY not in line and "leaked **********" in line


def test_debug_line_says_rate_limited_clearly(demo) -> None:
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}}
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)

    class RateLimited:
        def generate_content(self, **kwargs):
            raise errors.ClientError(429, body)

    llm = GeminiProvider(
        SecretStr(KEY), "gemini-test", SimpleNamespace(models=RateLimited()), sleep=lambda s: None
    )
    result = IntakeAgent(journey, load_messages(pack, journey), llm).run(lambda q: "wife")
    line = demo.service_debug_line(result, SecretStr(KEY))
    assert line.startswith("[RATE LIMITED - wait and retry. ")
    assert "rate limited (429 RESOURCE_EXHAUSTED): ClientError" in line


def test_debug_line_without_rate_limit_has_no_hint(demo) -> None:
    result = ServiceUnavailable("in_sez", MappingProxyType({}), 0, "t", "LLMError: timed out")
    assert "RATE LIMITED" not in demo.service_debug_line(result, SecretStr(KEY))


# ---- waiting indicator and Ctrl+C -----------------------------------------------------------


def test_waiting_provider_prints_dots_and_returns_the_answer(demo) -> None:
    printed: list[str] = []
    inner = FakeProvider([{"status": "clear"}])
    waiting = demo.WaitingProvider(inner, out=printed.append)
    assert waiting.generate_json("s", "u", {}) == {"status": "clear"}
    assert printed == ["..."]
    assert waiting.calls is inner.calls and len(inner.requests) == 1


def test_waiting_provider_prints_dots_again_on_each_provider_retry(demo) -> None:
    body = {"error": {"code": 503, "status": "UNAVAILABLE", "message": "high demand"}}

    class Overloaded:
        def __init__(self) -> None:
            self.left = 2

        def generate_content(self, **kwargs):
            if self.left:
                self.left -= 1
                raise errors.ServerError(503, body)
            return SimpleNamespace(text="{}", usage_metadata=None)

    llm = GeminiProvider(
        SecretStr(KEY), "gemini-test", SimpleNamespace(models=Overloaded()), sleep=lambda s: None
    )
    printed: list[str] = []
    waiting = demo.WaitingProvider(llm, out=printed.append)
    assert waiting.generate_json("s", "u", {}) == {}
    assert printed == ["...", "...", "..."]  # the call, then one per retry
    assert [c.attempt for c in waiting.calls] == [1, 2, 3]


def test_waiting_provider_hands_back_the_providers_error(demo) -> None:
    waiting = demo.WaitingProvider(FakeProvider([LLMError("boom")]), out=lambda t: None)
    with pytest.raises(LLMError, match="boom"):
        waiting.generate_json("s", "u", {})


def test_waiting_provider_without_calls_attribute(demo) -> None:
    assert demo.WaitingProvider(object(), out=lambda t: None).calls == []


def test_ctrl_c_interrupts_a_hung_provider_call(demo) -> None:
    """The real thing: a provider blocked forever, and Ctrl+C delivered to the main thread."""
    release = threading.Event()

    class Hung:
        def generate_json(self, *args):
            release.wait()  # like an SDK stuck in a network read
            return {}

    waiting = demo.WaitingProvider(Hung(), out=lambda t: None, poll_s=0.05)
    timer = threading.Timer(0.2, _thread.interrupt_main)
    timer.start()
    started = time.monotonic()
    try:
        with pytest.raises(KeyboardInterrupt):
            waiting.generate_json("s", "u", {})
    finally:
        release.set()
        timer.cancel()
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("stop", [KeyboardInterrupt, EOFError])
def test_converse_exits_cleanly_on_ctrl_c_or_end_of_input(demo, capsys, stop) -> None:
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    agent = IntakeAgent(journey, load_messages(pack, journey), FakeProvider([]))

    def ask(question: str) -> str:
        raise stop

    assert demo.converse(agent, ask, SecretStr(KEY), agent.llm) == 130
    assert "Stopped." in capsys.readouterr().out


def test_converse_prints_service_unavailable_with_debug_line(demo, capsys) -> None:
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    llm = FakeProvider([LLMError(f"oops {KEY}")])
    agent = IntakeAgent(journey, load_messages(pack, journey), llm, lang="en")
    assert demo.converse(agent, lambda q: "wife", SecretStr(KEY), llm) == 3
    out = capsys.readouterr().out
    assert "The system has a problem right now." in out
    assert "LLMError: oops **********" in out and KEY not in out


def test_startup_error_names_the_setting_and_hides_the_values(demo, monkeypatch) -> None:
    from pydantic import ValidationError

    from manzoor_api.settings import Settings

    monkeypatch.setenv("LLM_API_KEY", KEY)
    monkeypatch.setenv("LLM_THINKING_LEVEL", "turbo")
    with pytest.raises(ValidationError) as info:
        Settings(_env_file=None)  # never the real .env
    message = demo.startup_error(info.value)
    assert message.startswith("Cannot start: fix these settings in .env\n- LLM_THINKING_LEVEL: ")
    assert "LLM_THINKING_LEVEL must be one of THINKING_LEVEL_UNSPECIFIED, MINIMAL, LOW" in message
    assert "not 'turbo'" in message
    assert "Value error" not in message and KEY not in message


def test_debug_line_with_no_key_configured(demo) -> None:
    result = ServiceUnavailable("in_sez", MappingProxyType({}), 0, "text", "LLMError: boom")
    assert "LLMError: boom" in demo.service_debug_line(result, SecretStr(""))


# ---- --notice ---------------------------------------------------------------------------------

NOTICES = Path(__file__).resolve().parent / "fixtures" / "notices"
RENT = "Please upload a copy of the rent agreement for the principal place of business."
RAMESH_ANSWERS = [
    {"value": "owned_by_spouse_or_relative_or_other", "evidence": "wife", "status": "clear"},
    {"value": False, "evidence": "nahi", "status": "clear"},
]


def _ramesh_agent(notice_answer, lang: str = "hi"):
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    llm = FakeProvider([*RAMESH_ANSWERS, notice_answer])
    return IntakeAgent(journey, load_messages(pack, journey), llm, lang=lang), llm


def _answers():
    replies = iter(["ghar wife ke naam pe hai", "nahi"])
    return lambda question: next(replies)


def test_converse_reads_the_notice_after_a_decision_and_prints_the_report(demo, capsys) -> None:
    good = {
        "demands": [{"quote": RENT, "kind": "document", "requirement": "rent_or_lease_agreement"}]
    }
    agent, llm = _ramesh_agent(good)
    notice = NOTICES / "01_ramesh_rent_agreement.txt"
    assert demo.converse(agent, _answers(), SecretStr(KEY), llm, notice=notice) == 0
    out = capsys.readouterr().out
    assert "[SHOULD_NOT_BE_SOUGHT]\nOfficer ne maanga hai:\n“1. " + RENT + "”\n" in out
    assert "cites: CBIC Instruction 03/2025, para 6A(iii)" in out
    assert "[reply_in_reg04]" in out and "[no_reply_may_reject]" in out
    assert "LLM calls: 3" in out
    # then the reply draft, draft notice first
    draft_at = out.index("DRAFT: GST portal par submit karne se pehle har line jaanch lein.")
    assert out.index("[no_reply_may_reject]") < draft_at
    assert (
        "Reply in FORM GST REG-04 to the notice in FORM GST REG-03, "
        "Reference No. [Reference No. of the notice]" in out
    )
    assert "Item 1: It is respectfully submitted that, as per para 6A(iii)" in out
    assert "[checklist]\n- Item 1: apni list ka yeh document lagaayein:" in out
    assert "[open items]\n- Letter ke upar notice ka Reference No. likhein." in out
    assert "[no CA items]" in out


def test_print_draft_marks_ca_items(demo, capsys) -> None:
    from manzoor_agents import Demand, DemandKind, check_notice, draft_reply
    from manzoor_rules import evaluate

    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    decision = evaluate(
        {"premises_type": "owned_by_spouse_or_relative_or_other", "in_sez": False}, journey
    )
    report = check_notice([Demand("1. Upload your photograph.", DemandKind.UNCLEAR)], decision)
    demo.print_draft(draft_reply(report, decision, load_messages(pack, journey), "en"))
    out = capsys.readouterr().out
    assert "- Item 1: write the reply to this item with a CA.  [CA]" in out
    assert "[has CA items: go through them with a CA]" in out and "[checklist]" not in out


def test_converse_prints_a_notice_escalation(demo, capsys) -> None:
    agent, llm = _ramesh_agent({"demands": []}, lang="en")
    notice = NOTICES / "01_ramesh_rent_agreement.txt"
    assert demo.converse(agent, _answers(), SecretStr(KEY), llm, notice=notice) == 1
    out = capsys.readouterr().out
    assert "It is better to go through this notice with a CA." in out
    assert "[CA should review: no demands found in a non-empty notice]" in out


def test_converse_prints_notice_service_unavailable_without_the_key(demo, capsys) -> None:
    agent, llm = _ramesh_agent(LLMError(f"rate limited (429 RESOURCE_EXHAUSTED): {KEY}"))
    notice = NOTICES / "01_ramesh_rent_agreement.txt"
    assert demo.converse(agent, _answers(), SecretStr(KEY), llm, notice=notice) == 3
    out = capsys.readouterr().out
    assert "[RATE LIMITED - wait and retry. LLM provider failed while reading the notice" in out
    assert KEY not in out and "**********" in out


def test_show_notice_refuses_an_undecided_pathway(demo, capsys) -> None:
    agent, _ = _ramesh_agent({})
    undecided = SimpleNamespace(kind="CONFLICT")
    assert demo.show_notice(agent, undecided, NOTICES / "07_own_photograph.txt", SecretStr("")) == 1
    assert "pathway is not decided (CONFLICT)" in capsys.readouterr().out


def test_main_refuses_a_missing_notice_file_before_reading_settings(demo, capsys) -> None:
    assert demo.main(["--notice", str(NOTICES / "no_such_notice.txt")]) == 2
    assert "Cannot start: notice file not found" in capsys.readouterr().out
