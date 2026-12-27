"""Settings: LLM options; the key never shows in repr or errors. Never reads the real .env."""

import pytest
from pydantic import ValidationError

from manzoor_api.settings import Settings

KEY = "AIza-TEST-not-a-real-key-456"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LLM_API_KEY", "LLM_PROVIDER", "LLM_MODEL", "SARVAM_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_defaults_are_fake_provider_and_gemini_model() -> None:
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "fake"
    assert settings.llm_model == "gemini-3.8-flash"
    assert settings.llm_api_key.get_secret_value() == ""


def test_empty_values_fall_back_to_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "")
    monkeypatch.setenv("LLM_MODEL", "")
    settings = Settings(_env_file=None)
    assert (settings.llm_provider, settings.llm_model) == ("fake", "gemini-3.8-flash")


def test_key_not_in_repr_str_or_dump(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", KEY)
    settings = Settings(_env_file=None, llm_provider="gemini")
    assert settings.llm_api_key.get_secret_value() == KEY
    dumps = (settings.model_dump_json(), str(settings.model_dump()))
    for text in (repr(settings), str(settings), *dumps):
        assert KEY not in text


def test_key_not_in_validation_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", KEY)
    with pytest.raises(ValidationError) as info:
        Settings(_env_file=None, llm_provider="openai")
    assert KEY not in str(info.value)
    assert KEY not in repr(info.value)
