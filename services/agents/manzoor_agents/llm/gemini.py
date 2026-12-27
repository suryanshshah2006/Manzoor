"""Gemini via the official google-genai SDK, structured JSON output."""

from __future__ import annotations

import json
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import SecretStr

from manzoor_agents.llm.base import LLMCall, LLMError


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: SecretStr, model: str, client: Any | None = None) -> None:
        if not api_key.get_secret_value():
            raise LLMError("LLM_API_KEY is not set")
        self._api_key = api_key
        self.model = model
        self._client = (
            client if client is not None else genai.Client(api_key=api_key.get_secret_value())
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
        )
        start = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=user_message, config=config
            )
            data = json.loads(response.text)
        except Exception as exc:  # anything from the SDK or the JSON: report without the key
            self._record(start, None)
            message = f"Gemini call failed: {type(exc).__name__}: {exc}"
            raise LLMError(self._scrub(message)) from None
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
