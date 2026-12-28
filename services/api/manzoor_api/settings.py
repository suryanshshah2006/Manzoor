"""App settings read from environment variables and .env.

Keys are SecretStr so they are masked if the settings object is printed or logged.
Empty values in .env (e.g. "LLM_PROVIDER=") fall back to the defaults below.
"""

from typing import Literal
from urllib.parse import parse_qsl

from pydantic import PositiveFloat, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from manzoor_agents.llm.gemini import DEFAULT_THINKING_LEVEL, thinking_level_from_name
from manzoor_speech import DEFAULT_STT_MODEL, DEFAULT_TTS_MODEL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_stt_model: str = DEFAULT_STT_MODEL  # saaras:v4
    sarvam_tts_model: str = DEFAULT_TTS_MODEL  # bulbul:v4-flash
    sarvam_tts_speaker: str = ""  # empty: the API's default voice
    # Extra query parameters for the realtime WebSocket, as in a URL: "stream_type=x&a=b".
    sarvam_stream_params: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_provider: Literal["gemini", "fake"] = "fake"
    # 27 Dec 2026 live run (thinking LOW): gemini-3.5-flash-lite gave the correct 6A(iii)
    # decision in 2 calls, ~2.9 s total; gemini-3.8-flash timed out (504 at the 20 s limit).
    llm_model: str = "gemini-3.5-flash-lite"
    # One of the google-genai SDK's ThinkingLevel names, any case; stored upper-case.
    llm_thinking_level: str = DEFAULT_THINKING_LEVEL
    # Rupees per US dollar, for LLM costs in rupees (manzoor_api.pricing). Unset: USD only.
    usd_inr: PositiveFloat | None = None

    @field_validator("llm_thinking_level")
    @classmethod
    def _known_thinking_level(cls, value: str) -> str:
        return thinking_level_from_name(value).name  # ValueError -> clear ValidationError

    def stream_params(self) -> dict[str, str]:
        return dict(parse_qsl(self.sarvam_stream_params, strict_parsing=False))


def get_settings() -> Settings:
    return Settings()
