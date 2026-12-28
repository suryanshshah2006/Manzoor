"""Settings: LLM options; the key never shows in repr or errors. Never reads the real .env."""

import pytest
from pydantic import ValidationError

from manzoor_api.settings import Settings

KEY = "AIza-TEST-not-a-real-key-456"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "LLM_API_KEY",
        "LLM_PROVIDER",
        "LLM_MODEL",
        "LLM_THINKING_LEVEL",
        "SARVAM_API_KEY",
        "SARVAM_STT_MODEL",
        "SARVAM_TTS_MODEL",
        "SARVAM_TTS_SPEAKER",
        "SARVAM_STREAM_PARAMS",
        "USD_INR",
    ):
        monkeypatch.delenv(name, raising=False)


def test_defaults_are_fake_provider_and_gemini_model() -> None:
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "fake"
    assert settings.llm_model == "gemini-3.5-flash-lite"
    assert settings.llm_thinking_level == "LOW"
    assert settings.llm_api_key.get_secret_value() == ""


def test_empty_values_fall_back_to_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "")
    monkeypatch.setenv("LLM_MODEL", "")
    monkeypatch.setenv("LLM_THINKING_LEVEL", "")
    settings = Settings(_env_file=None)
    assert (settings.llm_provider, settings.llm_model) == ("fake", "gemini-3.5-flash-lite")
    assert settings.llm_thinking_level == "LOW"


@pytest.mark.parametrize(
    ("value", "stored"),
    [("low", "LOW"), ("Medium", "MEDIUM"), (" high ", "HIGH"), ("MINIMAL", "MINIMAL")],
)
def test_thinking_level_is_case_insensitive(monkeypatch, value: str, stored: str) -> None:
    monkeypatch.setenv("LLM_THINKING_LEVEL", value)
    assert Settings(_env_file=None).llm_thinking_level == stored


def test_invalid_thinking_level_fails_at_startup_with_a_clear_message(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", KEY)
    monkeypatch.setenv("LLM_THINKING_LEVEL", "turbo")
    with pytest.raises(ValidationError) as info:
        Settings(_env_file=None)
    (error,) = info.value.errors()
    assert error["loc"] == ("llm_thinking_level",)
    assert (
        "LLM_THINKING_LEVEL must be one of "
        "THINKING_LEVEL_UNSPECIFIED, MINIMAL, LOW, MEDIUM, HIGH, XHIGH (any case)"
    ) in error["msg"]
    assert "not 'turbo'" in error["msg"]
    assert KEY not in str(info.value)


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


def test_sarvam_defaults_and_empty_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SARVAM_STT_MODEL", "SARVAM_TTS_MODEL", "SARVAM_TTS_SPEAKER"):
        monkeypatch.setenv(name, "")
    settings = Settings(_env_file=None)
    assert settings.sarvam_stt_model == "saaras:v4"
    assert settings.sarvam_tts_model == "bulbul:v4-flash"
    assert settings.sarvam_tts_speaker == ""  # the API's default voice


def test_sarvam_settings_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SARVAM_STT_MODEL", "saaras:test")
    monkeypatch.setenv("SARVAM_TTS_SPEAKER", "test-voice")
    settings = Settings(_env_file=None)
    assert (settings.sarvam_stt_model, settings.sarvam_tts_speaker) == ("saaras:test", "test-voice")


def test_env_example_lists_every_setting() -> None:
    from pathlib import Path

    example = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")
    names = {line.split("=")[0] for line in example.splitlines() if "=" in line and line[0] != "#"}
    assert names == {name.upper() for name in Settings.model_fields}


def test_stream_params_are_parsed_url_style(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings(_env_file=None).stream_params() == {}
    monkeypatch.setenv("SARVAM_STREAM_PARAMS", "stream_type=test&vad=1")
    assert Settings(_env_file=None).stream_params() == {"stream_type": "test", "vad": "1"}


def test_usd_inr_is_optional_and_must_be_positive(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings(_env_file=None).usd_inr is None
    monkeypatch.setenv("USD_INR", "")
    assert Settings(_env_file=None).usd_inr is None
    monkeypatch.setenv("USD_INR", "85.5")
    assert Settings(_env_file=None).usd_inr == 85.5
    for bad in ("0", "-1", "lots"):
        monkeypatch.setenv("USD_INR", bad)
        with pytest.raises(ValidationError) as info:
            Settings(_env_file=None)
        assert info.value.errors()[0]["loc"] == ("usd_inr",)


def test_env_example_lists_usd_inr() -> None:
    from pathlib import Path

    example = Path(__file__).resolve().parents[1] / ".env.example"
    assert "\nUSD_INR=\n" in example.read_text(encoding="utf-8")
