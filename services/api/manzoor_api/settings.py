"""App settings read from environment variables and .env.

Keys are SecretStr so they are masked if the settings object is printed or logged.
Empty values in .env (e.g. "LLM_PROVIDER=") fall back to the defaults below.
"""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    sarvam_api_key: SecretStr = SecretStr("")
    llm_api_key: SecretStr = SecretStr("")
    llm_provider: Literal["gemini", "fake"] = "fake"
    llm_model: str = "gemini-3.8-flash"


def get_settings() -> Settings:
    return Settings()
