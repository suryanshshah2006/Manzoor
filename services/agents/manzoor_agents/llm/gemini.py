"""Gemini via the official google-genai SDK, structured JSON output.

Checked against google-genai 3.12.0 (google/genai/types.py):
- HttpOptions.timeout: "Timeout for the request in milliseconds."
- ThinkingConfig.thinking_level: ThinkingLevel (MINIMAL, LOW, MEDIUM, HIGH, XHIGH); which
  levels a model accepts is model dependent.
- errors.APIError carries .code (HTTP status, 429 for rate limits) and .status
  ("RESOURCE_EXHAUSTED"; "UNAVAILABLE" for 503).

Retries: a 503 (model overloaded, common on the free tier) or 429 (rate limited) is retried
after 2 s, then once more after 5 s; only then is LLMError raised. Nothing else is retried
(no 400-class error but 429, no timeout, no bad JSON). Every attempt keeps the 20 s timeout,
so one generate_json() takes at most 3 x 20 s + 7 s = 67 s. Each attempt is one LLMCall,
with the response's usage_metadata token counts: prompt (input), candidates (output) and
thoughts (thinking, billed as output). price(call), if given, fills in its cost.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from google import genai
from google.genai import types
from pydantic import SecretStr

from manzoor_agents.llm.base import Attachment, LLMCall, LLMError

TIMEOUT_MS = 20_000  # never wait forever: 20 seconds per request
# Extraction is simple: little thinking. MINIMAL is the SDK's lowest level, but the live API
# refused it for our model (400 "Thinking level MINIMAL is not supported for this model").
DEFAULT_THINKING_LEVEL = "LOW"
THINKING_LEVELS = tuple(level.name for level in types.ThinkingLevel)
RATE_LIMITED = "rate limited (429 RESOURCE_EXHAUSTED)"
RETRY_WAITS_S = (2.0, 5.0)  # waits before the 2nd and 3rd attempt, on 503 or 429 only
MAX_ATTEMPTS = 1 + len(RETRY_WAITS_S)


def thinking_level_from_name(name: str) -> types.ThinkingLevel:
    """The SDK's ThinkingLevel for a name, case-insensitive. Raises ValueError if unknown."""
    try:
        return types.ThinkingLevel[name.strip().upper()]
    except KeyError:
        raise ValueError(
            f"LLM_THINKING_LEVEL must be one of {', '.join(THINKING_LEVELS)} "
            f"(any case), not {name!r}"
        ) from None


def is_rate_limit(exc: BaseException) -> bool:
    return getattr(exc, "code", None) == 429 or getattr(exc, "status", None) == "RESOURCE_EXHAUSTED"


def is_overloaded(exc: BaseException) -> bool:
    return getattr(exc, "code", None) == 503 or getattr(exc, "status", None) == "UNAVAILABLE"


def is_retryable(exc: BaseException) -> bool:
    """503 or 429 only: worth waiting for. Every other error is final at once."""
    return is_rate_limit(exc) or is_overloaded(exc)


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        client: Any | None = None,
        thinking_level: str = DEFAULT_THINKING_LEVEL,
        sleep: Callable[[float], None] = time.sleep,
        on_retry: Callable[[int, float], None] | None = None,
        price: Callable[[LLMCall], LLMCall] | None = None,
    ) -> None:
        """sleep: how to wait between attempts (tests inject one that does not sleep).
        on_retry(attempt_that_failed, wait_s): called before each wait, e.g. to show "...".
        price: returns the call with its cost filled in (manzoor_api.pricing)."""
        if not api_key.get_secret_value():
            raise LLMError("LLM_API_KEY is not set")
        try:
            self.thinking_level = thinking_level_from_name(thinking_level)
        except ValueError as exc:
            raise LLMError(str(exc)) from None
        self._api_key = api_key
        self.model = model
        self._client = (
            client
            if client is not None
            else genai.Client(
                api_key=api_key.get_secret_value(),
                http_options=types.HttpOptions(timeout=TIMEOUT_MS),
            )
        )
        self.calls: list[LLMCall] = []
        self._sleep = sleep
        self.on_retry = on_retry
        self._price = price

    def __repr__(self) -> str:
        return f"GeminiProvider(model={self.model!r})"

    def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema: dict[str, Any],
        attachment: Attachment | None = None,
    ) -> dict[str, Any]:
        """attachment: sent inline before the message (types.Part.from_bytes), e.g. a PNG,
        JPEG or PDF to read. Not kept after the call."""
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_json_schema=schema,
            temperature=0,
            thinking_config=types.ThinkingConfig(thinking_level=self.thinking_level),
            http_options=types.HttpOptions(timeout=TIMEOUT_MS),  # also per request
        )
        contents: Any = user_message
        if attachment is not None:
            part = types.Part.from_bytes(data=attachment.data, mime_type=attachment.mime_type)
            contents = [part, user_message]
        waits = iter(RETRY_WAITS_S)
        attempt = 1
        while True:
            start = time.perf_counter()
            try:
                response = self._client.models.generate_content(
                    model=self.model, contents=contents, config=config
                )
                break
            except Exception as exc:  # anything from the SDK: retried or reported, no key
                self._record(start, None, attempt)
                wait = next(waits, None) if is_retryable(exc) else None
                if wait is None:
                    raise self._failure(exc, attempt) from None
                if self.on_retry is not None:
                    self.on_retry(attempt, wait)
                self._sleep(wait)
                attempt += 1
        self._record(start, response, attempt)
        try:
            data = json.loads(response.text)
        except Exception as exc:  # bad JSON is not retried
            raise self._failure(exc, attempt) from None
        if not isinstance(data, dict):
            raise LLMError("Gemini returned JSON that is not an object")
        return data

    def _failure(self, exc: Exception, attempts: int) -> LLMError:
        kind = type(exc).__name__
        if is_rate_limit(exc):
            kind = f"{RATE_LIMITED}: {kind}"
        tries = f" (after {attempts} attempts)" if attempts > 1 else ""
        return LLMError(self._scrub(f"Gemini call failed: {kind}: {exc}{tries}"))

    def _record(self, start: float, response: Any, attempt: int) -> None:
        usage = getattr(response, "usage_metadata", None)
        call = LLMCall(
            provider=self.name,
            model=self.model,
            latency_ms=(time.perf_counter() - start) * 1000,
            input_tokens=getattr(usage, "prompt_token_count", None),
            output_tokens=getattr(usage, "candidates_token_count", None),
            attempt=attempt,
            thinking_tokens=getattr(usage, "thoughts_token_count", None),
        )
        self.calls.append(call if self._price is None else self._price(call))

    def _scrub(self, text: str) -> str:
        return text.replace(self._api_key.get_secret_value(), "**********")
