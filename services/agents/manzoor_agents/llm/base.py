"""The one interface every LLM call goes through."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class LLMError(RuntimeError):
    """An LLM call failed. Its message never contains an API key."""


@dataclass(frozen=True)
class LLMCall:
    """One call, for latency and cost reporting. Prompts and answers are not stored here."""

    provider: str
    model: str
    latency_ms: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_inr: float | None = None  # None until per-token prices are configured
    attempt: int = 1  # 1 for the first try; a provider's retries of the same request count up


class LLMProvider(Protocol):
    def generate_json(
        self, system_prompt: str, user_message: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        """Return the model's structured output, parsed into a dict that should match schema."""
        ...  # pragma: no cover - protocol
