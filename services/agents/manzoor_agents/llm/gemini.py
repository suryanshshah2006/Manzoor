"""Gemini via the official google-genai SDK, structured JSON output.

Checked against google-genai 3.12.0 (google/genai/types.py):
- HttpOptions.timeout: "Timeout for the request in milliseconds."
- ThinkingConfig.thinking_level: ThinkingLevel (MINIMAL, LOW, MEDIUM, HIGH, XHIGH); which
  levels a model accepts is model dependent.
- errors.APIError carries .code (HTTP status, 429 for rate limits) and .status
  ("RESOURCE_EXHAUSTED").
"""

from __future__ import annotations

import json
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import SecretStr

from manzoor_agents.llm.base import LLMCall, LLMError

TIMEOUT_MS = 20_000  # never wait forever: 20 seconds per request
# Extraction is simple: little thinking. MINIMAL is the SDK's lowest level, but the live API
# refused it for our model (400 "Thinking level MINIMAL is not supported for this model").
DEFAULT_THINKING_LEVEL = "LOW"
THINKING_LEVELS = tuple(level.name for level in types.ThinkingLevel)
RATE_LIMITED = "rate limited (429 RESOURCE_EXHAUSTED)"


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


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        client: Any | None = None,
        thinking_level: str = DEFAULT_THINKING_LEVEL,
    ) -> None:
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

    def __repr__(self) -> str:
        return f"GeminiProvider(model={self.model!r})"

    def generate_json(
        self, system_prompt: str, user_message: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_json_schema=schema,
            temperature=0,
            thinking_config=types.ThinkingConfig(thinking_level=self.thinking_level),
            http_options=types.HttpOptions(timeout=TIMEOUT_MS),  # also per request
        )
        start = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=user_message, config=config
            )
            data = json.loads(response.text)
        except Exception as exc:  # anything from the SDK or the JSON: report without the key
            self._record(start, None)
            kind = type(exc).__name__
            if is_rate_limit(exc):
                kind = f"{RATE_LIMITED}: {kind}"
            raise LLMError(self._scrub(f"Gemini call failed: {kind}: {exc}")) from None
        self._record(start, response)
        if not isinstance(data, dict):
            raise LLMError("Gemini returned JSON that is not an object")
        return data

    def _record(self, start: float, response: Any) -> None:
        usage = getattr(response, "usage_metadata", None)
        self.calls.append(
            LLMCall(
                provider=self.name,
                model=self.model,
                latency_ms=(time.perf_counter() - start) * 1000,
                input_tokens=getattr(usage, "prompt_token_count", None),
                output_tokens=getattr(usage, "candidates_token_count", None),
            )
        )

    def _scrub(self, text: str) -> str:
        return text.replace(self._api_key.get_secret_value(), "**********")
