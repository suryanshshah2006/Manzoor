"""Prices for every billed call, each with its source and the date it was checked.

Only the models priced here are priced: a call to any other model keeps cost None rather
than a guess. Gemini is priced in US dollars; its rupee cost needs USD_INR from .env, and
stays None without it. A realtime STT session is priced from the audio_duration_s that
Sarvam's session.end reports; a session that ended without it stays unpriced.

Per-second STT billing (no rounding up to the minute) is assumed, not verified.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from manzoor_agents.llm import LLMCall
from manzoor_speech import SpeechCall

GEMINI_PRICING_URL = "https://aistudio.google.com/docs/pricing"
SARVAM_PRICING_URL = "https://sarvam.ai/api-pricing"
CHECKED = "29 Dec 2026"


@dataclass(frozen=True)
class Price:
    amount: float
    currency: Literal["USD", "INR"]
    per: str  # what one amount buys
    model: str  # the one model this price is for
    source: str
    checked: str

    def describe(self) -> str:
        symbol = "$" if self.currency == "USD" else "Rs "
        amount = f"{symbol}{self.amount:.2f}"
        return f"{self.model}: {amount} per {self.per} ({self.source}, checked {self.checked})"


# Standard paid tier. Output includes thinking tokens.
GEMINI_INPUT = Price(
    0.30, "USD", "1M input tokens", "gemini-3.5-flash-lite", GEMINI_PRICING_URL, CHECKED
)
GEMINI_OUTPUT = Price(
    2.50,
    "USD",
    "1M output tokens (thinking included)",
    "gemini-3.5-flash-lite",
    GEMINI_PRICING_URL,
    CHECKED,
)
# Pay as you go.
SARVAM_STT = Price(0.49, "INR", "minute of audio", "saaras:v4", SARVAM_PRICING_URL, CHECKED)
# Listed as speech-to-text "Real-time", the same rate as REST.
SARVAM_STT_REALTIME = Price(
    0.49, "INR", "minute of real-time audio", "saaras:v4", SARVAM_PRICING_URL, "28 Dec 2026"
)
SARVAM_TTS = Price(2.00, "INR", "1,000 characters", "bulbul:v4-flash", SARVAM_PRICING_URL, CHECKED)
PRICES = (GEMINI_INPUT, GEMINI_OUTPUT, SARVAM_STT, SARVAM_STT_REALTIME, SARVAM_TTS)
TOKENS_PER_PRICE = 1_000_000
CHARACTERS_PER_PRICE = 1_000


def gemini_usd(input_tokens: int, output_tokens: int, thinking_tokens: int) -> float:
    """Thinking tokens are billed as output tokens."""
    billed_output = output_tokens + thinking_tokens
    return (
        input_tokens * GEMINI_INPUT.amount + billed_output * GEMINI_OUTPUT.amount
    ) / TOKENS_PER_PRICE


def stt_inr(seconds: float) -> float:
    return seconds / 60 * SARVAM_STT.amount


def stt_realtime_inr(seconds: float) -> float:
    return seconds / 60 * SARVAM_STT_REALTIME.amount


def tts_inr(characters: int) -> float:
    return characters / CHARACTERS_PER_PRICE * SARVAM_TTS.amount


@dataclass(frozen=True)
class Pricing:
    """Fills in the cost of a call record; give its llm / speech methods to the providers."""

    usd_inr: float | None = None  # rupees per US dollar; None: LLM costs in USD only

    def llm(self, call: LLMCall) -> LLMCall:
        """cost_usd (and cost_inr, with usd_inr) for a priced model's call that has usage
        counts. A failed attempt has none and stays unpriced."""
        if call.model != GEMINI_INPUT.model or call.input_tokens is None:
            return call
        usd = gemini_usd(call.input_tokens, call.output_tokens or 0, call.thinking_tokens or 0)
        inr = None if self.usd_inr is None else usd * self.usd_inr
        return replace(call, cost_usd=usd, cost_inr=inr)

    def speech(self, call: SpeechCall) -> SpeechCall:
        """cost_inr from the seconds sent (STT), the seconds session.end billed (realtime
        STT), or the characters spoken (TTS)."""
        seconds = call.audio_seconds
        if call.kind == "stt" and call.model == SARVAM_STT.model and seconds is not None:
            return replace(call, cost_inr=stt_inr(seconds))
        if (
            call.kind == "stt_stream"
            and call.model == SARVAM_STT_REALTIME.model
            and seconds is not None
        ):
            return replace(call, cost_inr=stt_realtime_inr(seconds))
        if call.kind == "tts" and call.model == SARVAM_TTS.model and call.characters is not None:
            return replace(call, cost_inr=tts_inr(call.characters))
        return call
