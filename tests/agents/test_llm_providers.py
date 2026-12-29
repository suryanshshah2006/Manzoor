"""FakeProvider and GeminiProvider (with a stub client: no network)."""

import time
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from google import genai
from google.genai import errors, types
from pydantic import SecretStr

from manzoor_agents import IntakeAgent, ServiceUnavailable
from manzoor_agents.llm import Attachment, FakeProvider, GeminiProvider, LLMError
from manzoor_agents.llm.gemini import (
    MAX_ATTEMPTS,
    RETRY_WAITS_S,
    THINKING_LEVELS,
    TIMEOUT_MS,
    thinking_level_from_name,
)
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages

KEY = "AIza-TEST-not-a-real-key-123"
SCHEMA = {"type": "object"}


class StubModels:
    def __init__(self, response=None, error: Exception | None = None) -> None:
        self.response, self.error, self.kwargs = response, error, None

    def generate_content(self, **kwargs):
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return self.response


def no_sleep(seconds: float) -> None:
    """Tests never really wait between retries."""


def gemini(models, sleep=no_sleep, on_retry=None) -> GeminiProvider:
    return GeminiProvider(
        SecretStr(KEY),
        "gemini-test",
        client=SimpleNamespace(models=models),
        sleep=sleep,
        on_retry=on_retry,
    )


def reply(text: str, usage=None):
    return SimpleNamespace(text=text, usage_metadata=usage)


# ---- FakeProvider ------------------------------------------------------------------------


def test_fake_returns_script_in_order_and_records_requests() -> None:
    fake = FakeProvider([{"a": 1}, {"b": 2}])
    assert fake.generate_json("sys", "u1", SCHEMA) == {"a": 1}
    assert fake.generate_json("sys", "u2", SCHEMA) == {"b": 2}
    assert [r.user_message for r in fake.requests] == ["u1", "u2"]
    assert [c.provider for c in fake.calls] == ["fake", "fake"]


def test_fake_raises_scripted_errors_and_runs_out() -> None:
    fake = FakeProvider([LLMError("boom")])
    with pytest.raises(LLMError, match="boom"):
        fake.generate_json("s", "u", SCHEMA)
    with pytest.raises(LLMError, match="no scripted response left"):
        fake.generate_json("s", "u", SCHEMA)


# ---- GeminiProvider ----------------------------------------------------------------------


def test_gemini_sends_system_prompt_and_schema_as_structured_output() -> None:
    usage = SimpleNamespace(prompt_token_count=120, candidates_token_count=15)
    models = StubModels(reply('{"value": true, "evidence": "haan", "status": "clear"}', usage))
    provider = gemini(models)
    data = provider.generate_json("SYSTEM", "USER", SCHEMA)
    assert data == {"value": True, "evidence": "haan", "status": "clear"}
    assert models.kwargs["model"] == "gemini-test"
    assert models.kwargs["contents"] == "USER"
    config = models.kwargs["config"]
    assert config.system_instruction == "SYSTEM"
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == SCHEMA
    assert config.temperature == 0
    assert config.thinking_config.thinking_level is types.ThinkingLevel.LOW  # the default
    assert config.http_options.timeout == 20_000  # milliseconds
    (call,) = provider.calls
    assert (call.provider, call.model, call.input_tokens, call.output_tokens) == (
        "gemini",
        "gemini-test",
        120,
        15,
    )
    assert call.latency_ms >= 0 and call.cost_inr is None


def test_gemini_records_thinking_tokens_and_prices_each_call() -> None:
    usage = SimpleNamespace(
        prompt_token_count=900, candidates_token_count=30, thoughts_token_count=210
    )
    priced = []

    def price(call):
        priced.append(call)
        return replace(call, cost_usd=0.5, cost_inr=42.0)

    provider = GeminiProvider(
        SecretStr(KEY),
        "gemini-test",
        client=SimpleNamespace(models=StubModels(reply("{}", usage))),
        price=price,
    )
    provider.generate_json("s", "u", SCHEMA)
    (call,) = provider.calls
    assert (call.input_tokens, call.output_tokens, call.thinking_tokens) == (900, 30, 210)
    assert (call.cost_usd, call.cost_inr) == (0.5, 42.0) and priced[0].cost_usd is None


def test_gemini_without_price_or_thinking_leaves_them_none() -> None:
    usage = SimpleNamespace(prompt_token_count=9, candidates_token_count=3)
    provider = gemini(StubModels(reply("{}", usage)))
    provider.generate_json("s", "u", SCHEMA)
    (call,) = provider.calls
    assert call.thinking_tokens is None and call.cost_usd is None and call.cost_inr is None


def test_gemini_without_usage_metadata_records_no_tokens() -> None:
    provider = gemini(StubModels(reply("{}")))
    assert provider.generate_json("s", "u", SCHEMA) == {}
    assert provider.calls[0].input_tokens is None


@pytest.mark.parametrize(
    ("models", "message"),
    [
        (StubModels(reply("[1, 2]")), "JSON that is not an object"),
        (StubModels(reply("not json")), "Gemini call failed: JSONDecodeError"),
        (StubModels(error=TimeoutError("slow")), "Gemini call failed: TimeoutError: slow"),
    ],
)
def test_gemini_failures_become_llm_errors(models: StubModels, message: str) -> None:
    provider = gemini(models)
    with pytest.raises(LLMError, match=message):
        provider.generate_json("s", "u", SCHEMA)
    assert len(provider.calls) == 1  # latency recorded even when the call fails


@pytest.mark.parametrize(
    ("name", "level"),
    [("low", "LOW"), ("HIGH", "HIGH"), (" Medium ", "MEDIUM"), ("minimal", "MINIMAL")],
)
def test_gemini_sends_the_configured_thinking_level(name: str, level: str) -> None:
    models = StubModels(reply("{}"))
    provider = GeminiProvider(
        SecretStr(KEY), "gemini-test", SimpleNamespace(models=models), thinking_level=name
    )
    provider.generate_json("s", "u", SCHEMA)
    assert models.kwargs["config"].thinking_config.thinking_level is types.ThinkingLevel[level]


def test_thinking_level_names_are_the_sdks() -> None:
    assert THINKING_LEVELS == tuple(level.name for level in types.ThinkingLevel)
    assert {"MINIMAL", "LOW", "MEDIUM", "HIGH"} <= set(THINKING_LEVELS)
    assert thinking_level_from_name("xHiGh") is types.ThinkingLevel.XHIGH


def test_unknown_thinking_level_is_refused_with_the_allowed_names() -> None:
    with pytest.raises(LLMError) as info:
        GeminiProvider(SecretStr(KEY), "gemini-test", object(), thinking_level="turbo")
    message = str(info.value)
    assert "LLM_THINKING_LEVEL must be one of" in message and "'turbo'" in message
    assert all(name in message for name in THINKING_LEVELS)
    assert KEY not in message


def test_gemini_needs_a_key() -> None:
    with pytest.raises(LLMError, match="LLM_API_KEY is not set"):
        GeminiProvider(SecretStr(""), "gemini-test")


def test_gemini_builds_the_real_client_without_network() -> None:
    provider = GeminiProvider(SecretStr(KEY), "gemini-test")
    assert isinstance(provider._client, genai.Client)
    assert provider._client._api_client._http_options.timeout == TIMEOUT_MS == 20_000


def rate_limit_error() -> errors.ClientError:
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}}
    return errors.ClientError(429, body)


class CodeOnly(Exception):
    code = 429


class StatusOnly(Exception):
    status = "RESOURCE_EXHAUSTED"


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(rate_limit_error(), id="SDK ClientError 429"),
        pytest.param(CodeOnly("too many"), id="code 429 only"),
        pytest.param(StatusOnly("quota"), id="status only"),
    ],
)
def test_rate_limit_is_named_plainly(error: Exception) -> None:
    provider = gemini(StubModels(error=error))
    with pytest.raises(LLMError, match=r"rate limited \(429 RESOURCE_EXHAUSTED\)"):
        provider.generate_json("s", "u", SCHEMA)


def test_other_api_errors_are_not_called_rate_limits() -> None:
    error = errors.ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT"}})
    provider = gemini(StubModels(error=error))
    with pytest.raises(LLMError) as info:
        provider.generate_json("s", "u", SCHEMA)
    assert "rate limited" not in str(info.value)
    assert "ClientError: 400 INVALID_ARGUMENT" in str(info.value)


def test_http_timeout_becomes_service_unavailable() -> None:
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    provider = gemini(StubModels(error=httpx.ReadTimeout("timed out")))
    result = IntakeAgent(journey, load_messages(pack, journey), provider).run(lambda q: "haan")
    assert isinstance(result, ServiceUnavailable)
    assert result.error == "LLMError: Gemini call failed: ReadTimeout: timed out"
    assert result.failed_tries == 0


# ---- the key never leaks -------------------------------------------------------------------


def test_key_is_scrubbed_from_errors_and_not_chained() -> None:
    provider = gemini(StubModels(error=RuntimeError(f"401: API key {KEY} not valid")))
    with pytest.raises(LLMError) as info:
        provider.generate_json("s", "u", SCHEMA)
    assert KEY not in str(info.value)
    assert "**********" in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_key_not_in_provider_repr() -> None:
    provider = gemini(StubModels(reply("{}")))
    assert KEY not in repr(provider) and KEY not in str(provider)
    assert repr(provider) == "GeminiProvider(model='gemini-test')"


def test_key_leak_in_a_provider_error_never_reaches_the_intake_result() -> None:
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    provider = gemini(StubModels(error=RuntimeError(f"bad key {KEY}")))
    result = IntakeAgent(journey, load_messages(pack, journey), provider).run(lambda q: "haan")
    assert isinstance(result, ServiceUnavailable)
    assert KEY not in repr(result)


def test_fake_provider_never_needs_a_key() -> None:
    assert not hasattr(FakeProvider([]), "_api_key")


# ---- retries on 503 / 429 ------------------------------------------------------------------


class ScriptedModels:
    """Each generate_content call takes the next item: an Exception is raised, else returned.
    Records every call's kwargs."""

    def __init__(self, *script) -> None:
        self.script = list(script)
        self.calls: list[dict] = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def overloaded() -> errors.ServerError:
    body = {"error": {"code": 503, "status": "UNAVAILABLE", "message": "high demand"}}
    return errors.ServerError(503, body)


class StatusUnavailableOnly(Exception):
    status = "UNAVAILABLE"


class Waits:
    def __init__(self) -> None:
        self.seconds: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.seconds.append(seconds)


def test_503_is_retried_after_2_s_and_the_answer_returned() -> None:
    waits = Waits()
    models = ScriptedModels(overloaded(), reply('{"ok": true}'))
    provider = gemini(models, sleep=waits)
    assert provider.generate_json("s", "u", SCHEMA) == {"ok": True}
    assert waits.seconds == [2.0]
    assert [c.attempt for c in provider.calls] == [1, 2]
    assert provider.calls[0].input_tokens is None  # the failed attempt has no usage


def test_429_then_503_then_success_waits_2_then_5_s() -> None:
    waits = Waits()
    models = ScriptedModels(rate_limit_error(), StatusUnavailableOnly("busy"), reply("{}"))
    provider = gemini(models, sleep=waits)
    assert provider.generate_json("s", "u", SCHEMA) == {}
    assert waits.seconds == [2.0, 5.0] and list(RETRY_WAITS_S) == [2.0, 5.0]
    assert [c.attempt for c in provider.calls] == [1, 2, 3]


def test_every_attempt_sends_the_same_request_with_the_20_s_timeout() -> None:
    models = ScriptedModels(overloaded(), overloaded(), reply("{}"))
    gemini(models).generate_json("SYSTEM", "USER", SCHEMA)
    assert len(models.calls) == 3
    for kwargs in models.calls:
        assert kwargs["contents"] == "USER" and kwargs["model"] == "gemini-test"
        assert kwargs["config"].http_options.timeout == TIMEOUT_MS == 20_000


def test_503_three_times_raises_after_3_attempts() -> None:
    waits = Waits()
    provider = gemini(ScriptedModels(overloaded(), overloaded(), overloaded()), sleep=waits)
    with pytest.raises(LLMError) as info:
        provider.generate_json("s", "u", SCHEMA)
    message = str(info.value)
    assert message.startswith("Gemini call failed: ServerError: 503 UNAVAILABLE")
    assert message.endswith("(after 3 attempts)") and "rate limited" not in message
    assert waits.seconds == [2.0, 5.0] and len(provider.calls) == MAX_ATTEMPTS == 3


def test_429_three_times_is_named_plainly_after_3_attempts() -> None:
    provider = gemini(ScriptedModels(*(rate_limit_error() for _ in range(3))))
    with pytest.raises(LLMError) as info:
        provider.generate_json("s", "u", SCHEMA)
    assert "rate limited (429 RESOURCE_EXHAUSTED): ClientError" in str(info.value)
    assert str(info.value).endswith("(after 3 attempts)")


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_400_class_errors_other_than_429_are_never_retried(code: int) -> None:
    waits = Waits()
    error = errors.ClientError(code, {"error": {"code": code, "status": "INVALID_ARGUMENT"}})
    provider = gemini(ScriptedModels(error, reply("{}")), sleep=waits)
    with pytest.raises(LLMError) as info:
        provider.generate_json("s", "u", SCHEMA)
    assert waits.seconds == [] and len(provider.calls) == 1
    assert "attempts" not in str(info.value)


@pytest.mark.parametrize(
    "first",
    [httpx.ReadTimeout("timed out"), TimeoutError("slow"), reply("not json")],
    ids=["http-timeout", "timeout", "bad-json"],
)
def test_timeouts_and_bad_json_are_not_retried(first) -> None:
    waits = Waits()
    provider = gemini(ScriptedModels(first, reply("{}")), sleep=waits)
    with pytest.raises(LLMError):
        provider.generate_json("s", "u", SCHEMA)
    assert waits.seconds == [] and len(provider.calls) == 1


def test_on_retry_is_told_before_each_wait() -> None:
    told: list[tuple[int, float]] = []
    provider = gemini(
        ScriptedModels(overloaded(), overloaded(), reply("{}")),
        on_retry=lambda attempt, wait_s: told.append((attempt, wait_s)),
    )
    provider.generate_json("s", "u", SCHEMA)
    assert told == [(1, 2.0), (2, 5.0)]


def test_key_is_scrubbed_after_retries_too() -> None:
    errors_with_key = [errors.ServerError(503, {"error": {"code": 503, "message": KEY}})] * 3
    provider = gemini(ScriptedModels(*errors_with_key))
    with pytest.raises(LLMError) as info:
        provider.generate_json("s", "u", SCHEMA)
    assert KEY not in str(info.value) and "**********" in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_total_time_is_bounded() -> None:
    worst_s = MAX_ATTEMPTS * TIMEOUT_MS / 1000 + sum(RETRY_WAITS_S)
    assert worst_s == 67.0


def test_real_sleep_is_the_default_but_never_called_here() -> None:
    provider = GeminiProvider(SecretStr(KEY), "gemini-test", SimpleNamespace(models=None))
    assert provider._sleep is time.sleep and provider.on_retry is None


def test_retries_reach_service_unavailable_only_at_the_end() -> None:
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    provider = gemini(ScriptedModels(overloaded(), overloaded(), overloaded()))
    result = IntakeAgent(journey, load_messages(pack, journey), provider).run(lambda q: "haan")
    assert isinstance(result, ServiceUnavailable)
    assert "503 UNAVAILABLE" in result.error and result.error.endswith("(after 3 attempts)")
    assert len(provider.calls) == 3


# ---- attachments (a document to read) ------------------------------------------------------


def test_an_attachment_is_sent_inline_before_the_message() -> None:
    models = StubModels(reply('{"ok": true}'))
    doc = Attachment(b"%PDF-1.4 sample", "application/pdf")
    assert gemini(models).generate_json("sys", "Read it.", SCHEMA, doc) == {"ok": True}
    part, message = models.kwargs["contents"]
    assert message == "Read it."
    assert part.inline_data.data == b"%PDF-1.4 sample"
    assert part.inline_data.mime_type == "application/pdf"


def test_without_an_attachment_only_the_message_is_sent() -> None:
    models = StubModels(reply('{"ok": true}'))
    gemini(models).generate_json("sys", "u", SCHEMA)
    assert models.kwargs["contents"] == "u"


def test_an_attachment_never_shows_its_bytes() -> None:
    doc = Attachment(b"\x89PNG secret pixels", "image/png")
    assert repr(doc) == "Attachment(image/png, 18 bytes)" and "secret" not in repr(doc)
    fake = FakeProvider([{"a": 1}, {"b": 2}])
    fake.generate_json("s", "u", SCHEMA, doc)
    fake.generate_json("s", "u", SCHEMA)
    assert [r.attachment for r in fake.requests] == ["image/png, 18 bytes", None]


def test_a_failed_call_with_an_attachment_names_neither_key_nor_file() -> None:
    models = StubModels(error=RuntimeError(f"bad request for key {KEY}"))
    doc = Attachment(b"%PDF- the document text", "application/pdf")
    with pytest.raises(LLMError) as caught:
        gemini(models).generate_json("s", "u", SCHEMA, doc)
    assert KEY not in str(caught.value) and "document text" not in str(caught.value)
