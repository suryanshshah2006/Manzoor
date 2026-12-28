"""manzoor_api.pricing: the arithmetic, which calls are priced, and which are not."""

import pytest

from manzoor_agents.llm import LLMCall
from manzoor_api.pricing import (
    GEMINI_INPUT,
    GEMINI_OUTPUT,
    PRICES,
    SARVAM_STT,
    SARVAM_STT_REALTIME,
    SARVAM_TTS,
    Pricing,
    gemini_usd,
    stt_inr,
    stt_realtime_inr,
    tts_inr,
)
from manzoor_speech import SpeechCall

FLASH_LITE = "gemini-3.5-flash-lite"


def test_the_checked_prices_with_their_sources() -> None:
    assert (GEMINI_INPUT.amount, GEMINI_INPUT.currency) == (0.30, "USD")
    assert (GEMINI_OUTPUT.amount, GEMINI_OUTPUT.currency) == (2.50, "USD")
    assert (SARVAM_STT.amount, SARVAM_STT.currency) == (0.49, "INR")
    assert (SARVAM_TTS.amount, SARVAM_TTS.currency) == (2.00, "INR")
    assert GEMINI_INPUT.model == GEMINI_OUTPUT.model == FLASH_LITE
    assert (SARVAM_STT.model, SARVAM_TTS.model) == ("saaras:v4", "bulbul:v4-flash")
    assert (SARVAM_STT_REALTIME.amount, SARVAM_STT_REALTIME.model) == (0.49, "saaras:v4")
    assert SARVAM_STT_REALTIME.checked == "28 Dec 2026"
    for price in PRICES:
        assert price.source.startswith("https://")
        assert price.checked == ("28 Dec 2026" if price is SARVAM_STT_REALTIME else "29 Dec 2026")
    assert GEMINI_INPUT.describe() == (
        "gemini-3.5-flash-lite: $0.30 per 1M input tokens"
        " (https://aistudio.google.com/docs/pricing, checked 29 Dec 2026)"
    )
    assert SARVAM_TTS.describe().startswith("bulbul:v4-flash: Rs 2.00 per 1,000 characters (")


def test_gemini_thinking_is_billed_as_output() -> None:
    assert gemini_usd(1_000_000, 0, 0) == pytest.approx(0.30)
    assert gemini_usd(0, 1_000_000, 0) == pytest.approx(2.50)
    assert gemini_usd(0, 0, 1_000_000) == pytest.approx(2.50)
    assert gemini_usd(1_200, 40, 160) == pytest.approx((1_200 * 0.30 + 200 * 2.50) / 1e6)


def test_sarvam_arithmetic() -> None:
    assert stt_inr(60) == pytest.approx(0.49)
    assert stt_inr(5) == pytest.approx(0.49 / 12)
    assert stt_realtime_inr(60) == pytest.approx(0.49)
    assert tts_inr(1_000) == pytest.approx(2.00)
    assert tts_inr(85) == pytest.approx(0.17)


def llm_call(model=FLASH_LITE, **usage) -> LLMCall:
    return LLMCall("gemini", model, 10.0, **usage)


def test_an_llm_call_is_priced_in_usd_and_in_rupees_with_a_rate() -> None:
    call = llm_call(input_tokens=1_000, output_tokens=50, thinking_tokens=150)
    usd = (1_000 * 0.30 + 200 * 2.50) / 1e6
    priced = Pricing(85.0).llm(call)
    assert priced.cost_usd == pytest.approx(usd) and priced.cost_inr == pytest.approx(usd * 85)
    assert priced.latency_ms == 10.0 and priced.thinking_tokens == 150  # the rest unchanged
    no_rate = Pricing().llm(call)
    assert no_rate.cost_usd == pytest.approx(usd) and no_rate.cost_inr is None


def test_missing_output_or_thinking_counts_are_zero() -> None:
    priced = Pricing(80.0).llm(llm_call(input_tokens=1_000))
    assert priced.cost_usd == pytest.approx(0.0003)


@pytest.mark.parametrize(
    "call",
    [
        llm_call(),  # a failed attempt: no usage counts
        llm_call(model="gemini-3.8-flash", input_tokens=1_000, output_tokens=10),  # no price
    ],
)
def test_unpriced_llm_calls_stay_none(call) -> None:
    assert Pricing(85.0).llm(call) == call


def test_speech_calls_are_priced_in_rupees() -> None:
    pricing = Pricing()  # no exchange rate needed
    stt = pricing.speech(SpeechCall("sarvam", "saaras:v4", "stt", 1.0, audio_seconds=30.0))
    assert stt.cost_inr == pytest.approx(0.245)
    stream = pricing.speech(
        SpeechCall("sarvam", "saaras:v4", "stt_stream", 1.0, audio_seconds=12.0)
    )
    assert stream.cost_inr == pytest.approx(0.098)  # 12 s billed by session.end
    tts = pricing.speech(SpeechCall("sarvam", "bulbul:v4-flash", "tts", 1.0, characters=500))
    assert tts.cost_inr == pytest.approx(1.00)


@pytest.mark.parametrize(
    "call",
    [
        SpeechCall("sarvam", "saaras:v4", "stt", 1.0),  # length unknown
        SpeechCall("sarvam", "saaras:v3", "stt", 1.0, audio_seconds=5.0),  # no price
        SpeechCall("sarvam", "saaras:v4", "stt_stream", 1.0),  # no session.end seconds
        SpeechCall("sarvam", "saaras:v3", "stt_stream", 1.0, audio_seconds=5.0),  # no price
        SpeechCall("sarvam", "bulbul:v4-flash", "tts", 1.0),  # characters unknown
        SpeechCall("sarvam", "bulbul:v3", "tts", 1.0, characters=10),  # no price
    ],
)
def test_unpriced_speech_calls_stay_none(call) -> None:
    assert Pricing(85.0).speech(call) == call
