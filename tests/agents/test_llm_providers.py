"""FakeProvider and GeminiProvider (with a stub client: no network)."""

from types import SimpleNamespace

import httpx
import pytest
from google import genai
from google.genai import errors, types
from pydantic import SecretStr

from manzoor_agents import IntakeAgent, ServiceUnavailable
from manzoor_agents.llm import FakeProvider, GeminiProvider, LLMError
from manzoor_agents.llm.gemini import THINKING_LEVELS, TIMEOUT_MS, thinking_level_from_name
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


def gemini(models: StubModels) -> GeminiProvider:
    return GeminiProvider(SecretStr(KEY), "gemini-test", client=SimpleNamespace(models=models))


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
