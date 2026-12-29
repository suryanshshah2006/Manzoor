"""PacedLLM: requests spaced for a per-minute quota, and one wait after a 429. Fake clock."""

import pytest

from manzoor_agents.llm import Attachment, FakeProvider, LLMError, PacedLLM
from manzoor_agents.llm.gemini import RATE_LIMITED
from manzoor_agents.llm.paced import LLM_GAP_S, retry_delay

RATE_LIMIT_TEXT = (
    "Gemini call failed: rate limited (429 RESOURCE_EXHAUSTED): ClientError: 429"
    " RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota"
    " ... limit: 15, model: gemini-3.5-flash-lite ... Please retry in 37.135689188s.',"
    " 'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '37s'}]}}"
    " (after 3 attempts)"
)


class Clock:
    """A fake monotonic clock: sleeping moves it on."""

    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def paced(responses, clock, said=None):
    return PacedLLM(
        lambda pause: FakeProvider(responses),
        clock=clock,
        sleep=clock.sleep,
        say=(said.append if said is not None else lambda _: None),
    )


def test_llm_calls_are_at_least_the_gap_apart() -> None:
    clock = Clock()
    llm = paced([{"n": 1}, {"n": 2}, {"n": 3}], clock)
    assert llm.generate_json("s", "u", {}) == {"n": 1}  # the first: no wait
    clock.now += 1.0  # the extraction took 1 s
    assert llm.generate_json("s", "u", {}) == {"n": 2}
    clock.now += 10.0  # long enough already
    assert llm.generate_json("s", "u", {}) == {"n": 3}
    assert clock.slept == [pytest.approx(3.5)]
    assert LLM_GAP_S == 4.5 and len(llm.calls) == 3 and llm.calls is llm.inner.calls


def test_the_providers_own_retries_are_paced_too() -> None:
    class Retrying:
        calls: list = []

        def __init__(self, pause) -> None:
            self.pause = pause

        def generate_json(self, system_prompt, user_message, schema):
            self.pause(2.0)  # the provider's 2 s retry wait, before its second attempt
            return {"ok": True}

    clock = Clock()
    llm = PacedLLM(Retrying, clock=clock, sleep=clock.sleep)
    assert llm.generate_json("s", "u", {}) == {"ok": True}
    assert clock.slept == [4.5]  # not 2 s: the gap wins


def test_a_429_waits_the_apis_retry_delay_once() -> None:
    clock, said = Clock(), []
    llm = paced([LLMError(RATE_LIMIT_TEXT), {"ok": True}], clock, said)
    assert llm.generate_json("s", "u", {}) == {"ok": True}
    assert clock.slept == [pytest.approx(37.135689188)]
    assert said == ["      rate limited: waiting 37 s as the API asks, then one more try"]


def test_a_429_without_a_delay_waits_a_minute_then_gives_up() -> None:
    clock = Clock()
    gave_up = LLMError("Gemini call failed: rate limited (429 RESOURCE_EXHAUSTED): again")
    llm = paced([LLMError(f"{RATE_LIMITED}: no delay"), gave_up, {"unused": 1}], clock)
    with pytest.raises(LLMError, match="again"):
        llm.generate_json("s", "u", {})
    assert clock.slept == [60.0]  # one wait, one more try, then the error


def test_other_llm_errors_are_not_retried() -> None:
    clock = Clock()
    llm = paced([LLMError("Gemini call failed: ServerError: 503"), {"unused": 1}], clock)
    with pytest.raises(LLMError, match="503"):
        llm.generate_json("s", "u", {})
    assert clock.slept == []


@pytest.mark.parametrize(
    ("message", "delay"),
    [
        (RATE_LIMIT_TEXT, 37.135689188),  # the first one named
        ("{'retryDelay': '29s'}", 29.0),
        ('{"retryDelay": "12.5s"}', 12.5),
        ("rate limited, no hint", None),
    ],
)
def test_retry_delay(message, delay) -> None:
    assert retry_delay(message) == delay


def test_an_attachment_is_passed_on_including_on_the_retry_after_a_429() -> None:
    clock = Clock()
    llm = paced([LLMError(RATE_LIMIT_TEXT), {"ok": True}], clock)
    doc = Attachment(b"%PDF-", "application/pdf")
    assert llm.generate_json("s", "u", {}, doc) == {"ok": True}
    assert [r.attachment for r in llm.inner.requests] == ["application/pdf, 5 bytes"] * 2


def test_no_attachment_keeps_providers_that_take_none_working() -> None:
    class Old:
        calls: list = []

        def __init__(self, pause) -> None:
            pass

        def generate_json(self, system_prompt, user_message, schema):  # no attachment
            return {"ok": True}

    assert PacedLLM(Old, gap_s=0).generate_json("s", "u", {}) == {"ok": True}
