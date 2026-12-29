"""Pacing for a requests-per-minute quota (the Gemini free tier: 15 requests a minute).

Used by the live tools (tools/eval_speech.py, tools/cost_case.py), not by the web app.
Every request starts at least gap_s after the previous one: generate_json pauses before the
first attempt, and the provider gets pause() as its sleep, so its own retries are paced too.
If the provider gives up on a 429, the API's retryDelay (DEFAULT_RETRY_DELAY_S if it names
none) is waited once and the call made once more. Waits are never part of a call's
latency_ms: providers time each attempt themselves.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import Any

from manzoor_agents.llm.base import Attachment, LLMCall, LLMError, LLMProvider
from manzoor_agents.llm.gemini import RATE_LIMITED

LLM_GAP_S = 4.5  # Gemini free tier: 15 requests a minute; one per 4.5 s is 13.3 a minute
DEFAULT_RETRY_DELAY_S = 60.0  # a 429 that names no retryDelay: wait out a whole minute
_RETRY_DELAY = re.compile(
    r"retryDelay['\"]?\s*:\s*['\"]?(\d+(?:\.\d+)?)s|retry in (\d+(?:\.\d+)?)\s*s"
)


def retry_delay(message: str) -> float | None:
    """The API's suggested wait in seconds, from a rate-limit error's text, or None."""
    found = _RETRY_DELAY.search(message)
    if found is None:
        return None
    return float(found.group(1) or found.group(2))


class PacedLLM:
    """An LLMProvider that paces the provider make() builds (see the module docstring)."""

    def __init__(
        self,
        make: Callable[[Callable[[float], None]], LLMProvider],
        gap_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        say: Callable[[str], None] = print,
    ) -> None:
        """make(pause): builds the provider, giving it pause as its sleep between retries.
        gap_s: seconds between requests, LLM_GAP_S if None."""
        self._gap_s = LLM_GAP_S if gap_s is None else gap_s
        self._clock, self._sleep, self._say = clock, sleep, say
        self._last: float | None = None
        self.inner = make(self.pause)

    @property
    def calls(self) -> list[LLMCall]:
        return self.inner.calls  # type: ignore[attr-defined]

    def pause(self, wait_s: float = 0.0) -> None:
        """Before a request: wait at least wait_s, and until gap_s after the last request."""
        if self._last is not None:
            wait_s = max(wait_s, self._last + self._gap_s - self._clock())
        if wait_s > 0:
            self._sleep(wait_s)
        self._last = self._clock()

    def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema: dict[str, Any],
        attachment: Attachment | None = None,
    ) -> dict[str, Any]:
        # The attachment is passed on only when there is one: providers without it still work.
        extra = {} if attachment is None else {"attachment": attachment}
        self.pause()
        try:
            return self.inner.generate_json(system_prompt, user_message, schema, **extra)
        except LLMError as exc:
            if RATE_LIMITED not in str(exc):
                raise
            delay = retry_delay(str(exc))
        wait = DEFAULT_RETRY_DELAY_S if delay is None else delay
        self._say(f"      rate limited: waiting {wait:.0f} s as the API asks, then one more try")
        self.pause(wait)
        return self.inner.generate_json(system_prompt, user_message, schema, **extra)
