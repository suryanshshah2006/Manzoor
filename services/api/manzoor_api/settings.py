"""App settings read from environment variables and .env.

Keys are SecretStr so they are masked if the settings object is printed or logged.
"""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    sarvam_api_key: SecretStr = SecretStr("")
    llm_api_key: SecretStr = SecretStr("")


def get_settings() -> Settings:
    return Settings()
