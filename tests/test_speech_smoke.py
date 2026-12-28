"""tools/speech_smoke.py logic with fake providers: no network, no real .env."""

import importlib.util
from pathlib import Path

import pytest
from pydantic import SecretStr

from manzoor_speech import FakeSTT, FakeTTS, SpeechError, wav_seconds

SMOKE = Path(__file__).resolve().parents[1] / "tools" / "speech_smoke.py"
KEY = "sk-TEST-not-a-real-sarvam-key-smoke"


@pytest.fixture
def smoke():
    spec = importlib.util.spec_from_file_location("speech_smoke", SMOKE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_first_question_is_the_hi_deva_premises_question(smoke) -> None:
    assert smoke.first_question().startswith("आपकी दुकान या काम की जगह किसकी है")


def test_run_speaks_saves_and_transcribes_in_three_modes(smoke, tmp_path) -> None:
    lines: list[str] = []
    stt = FakeSTT(["aapki dukaan", "आपकी दुकान", "aapki दुकान"])
    out = tmp_path / "smoke.wav"
    assert smoke.run(FakeTTS(), stt, "आपकी दुकान?", out, lines.append) == 0
    assert wav_seconds(out.read_bytes()) > 0
    assert [(r.language_code, r.mode, r.content_type) for r in stt.requests] == [
        ("hi-IN", "translit", "audio/wav"),
        ("hi-IN", "transcribe", "audio/wav"),
        ("hi-IN", "codemix", "audio/wav"),
    ]
    assert lines[0] == f"TTS text ({len('आपकी दुकान?')} chars): आपकी दुकान?"
    assert lines[1].startswith("TTS ok in ") and "smoke.wav" in lines[1]
    assert lines[2].startswith("STT translit (") and lines[2].endswith("): aapki dukaan")
    assert len(lines) == 5


def test_run_reports_failures(smoke, tmp_path) -> None:
    lines: list[str] = []
    out = tmp_path / "smoke.wav"
    assert smoke.run(FakeTTS(SpeechError("HTTP 403")), FakeSTT([]), "x", out, lines.append) == 1
    assert lines[-1].startswith("TTS failed after") and not out.exists()
    lines.clear()
    stt = FakeSTT(["ok", SpeechError("HTTP 503"), "ok"])
    assert smoke.run(FakeTTS(), stt, "x", out, lines.append) == 1
    assert lines[3].startswith("STT transcribe: failed after") and lines[3].endswith("HTTP 503")


def test_main_without_a_key_stops_with_a_clear_message(smoke, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)  # no .env here: never the real one
    monkeypatch.setenv("SARVAM_API_KEY", "")
    assert smoke.main([]) == 2
    assert "Cannot start: SARVAM_API_KEY is not set" in capsys.readouterr().err


def test_main_runs_with_the_providers_it_builds(smoke, monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SARVAM_API_KEY", KEY)
    seen = {}

    def fake_run(tts, stt, text, out):
        seen.update(tts=tts, stt=stt, text=text, out=out)
        return 0

    monkeypatch.setattr(smoke, "run", fake_run)
    assert smoke.main(["--out", "x.wav"]) == 0
    assert seen["tts"]._api_key == SecretStr(KEY) and seen["out"] == Path("x.wav")
    printed = capsys.readouterr().out
    assert "TTS bulbul:v4-flash, STT saaras:v4; speaker (API default)" in printed
    assert KEY not in printed
