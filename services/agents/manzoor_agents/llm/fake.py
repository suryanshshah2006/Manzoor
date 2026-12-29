"""Scripted provider for tests: no network, records every request."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from manzoor_agents.llm.base import Attachment, LLMCall, LLMError


@dataclass(frozen=True)
class FakeRequest:
    system_prompt: str
    user_message: str
    schema: dict[str, Any]
    attachment: str | None = None  # "<mime type>, <n> bytes": never the file itself


class FakeProvider:
    """Returns the scripted responses in order. An Exception in the script is raised instead."""

    name = "fake"

    def __init__(self, responses: list[dict[str, Any] | Exception]) -> None:
        self._responses = list(responses)
        self.requests: list[FakeRequest] = []
        self.calls: list[LLMCall] = []

    def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema: dict[str, Any],
        attachment: Attachment | None = None,
    ) -> dict[str, Any]:
        sent = None
        if attachment is not None:
            sent = f"{attachment.mime_type}, {len(attachment.data)} bytes"
        self.requests.append(FakeRequest(system_prompt, user_message, schema, sent))
        self.calls.append(LLMCall(provider=self.name, model="fake", latency_ms=0.0))
        if not self._responses:
            raise LLMError("FakeProvider has no scripted response left")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response
