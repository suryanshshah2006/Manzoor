"""tools/stream_smoke.py logic with fake providers: no network, no real .env."""

import asyncio
import importlib.util
from pathlib import Path

import pytest

from manzoor_speech import END, FakeRealtimeSTT, FakeTTS, SpeechError, StreamEvent, silent_wav

SMOKE = Path(__file__).resolve().parents[1] / "tools" / "stream_smoke.py"
KEY = "sk-TEST-not-a-real-sarvam-key-stream-smoke"
PCM = b"\0\0" * 8000  # 0.5 s


@pytest.fixture
def smoke():
    spec = importlib.util.spec_from_file_location("stream_smoke", SMOKE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def no_pause(seconds: float) -> None:
    await asyncio.sleep(0)


def run(smoke, realtime, **kwargs) -> tuple[int, list[str]]:
    lines: list[str] = []
    code = asyncio.run(smoke.stream(realtime, PCM, "translit", lines.append, no_pause, **kwargs))
    return code, lines


def test_stream_prints_partials_final_and_billing(smoke) -> None:
    realtime = FakeRealtimeSTT(
        on_frame={0: [StreamEvent("transcript.partial", "aapki")]},
        on_finish=[
            StreamEvent("transcript.final", "aapki dukaan"),
            StreamEvent("session.end", audio_duration_s=1.5),
        ],
    )
    code, lines = run(smoke, realtime)
    assert code == 0
    assert any(line.endswith("transcript.partial: aapki") for line in lines)
    assert 'audio sent (16,000 bytes); sending {"event": "end"}' in "\n".join(lines)
    assert lines[-2:] == ["final transcript: aapki dukaan", "billed audio: 1.5 s"]
    assert realtime.streams[0].frames == 5 and realtime.streams[0].closed
    assert not realtime.streams[0].flushed


def test_stream_with_flush_sends_flush_before_end(smoke) -> None:
    realtime = FakeRealtimeSTT(on_finish=[StreamEvent("session.end")])
    code, lines = run(smoke, realtime, flush=True)
    assert code == 1 and realtime.streams[0].flushed
    assert 'sending {"event": "flush"} then {"event": "end"}' in "\n".join(lines)


@pytest.mark.parametrize(
    ("realtime", "says"),
    [
        (FakeRealtimeSTT(open_error=SpeechError("HTTP 403")), "open failed: HTTP 403"),
        (FakeRealtimeSTT(on_finish=[SpeechError("closed: X")]), "stream failed: closed: X"),
        (FakeRealtimeSTT(on_finish=[END]), "billed audio: unknown (no session.end)"),
    ],
)
def test_stream_failures_return_1(smoke, realtime, says) -> None:
    code, lines = run(smoke, realtime)
    assert code == 1 and says in lines[-1] + "\n".join(lines)


def test_stream_stops_listening_after_its_timeout(smoke) -> None:
    code, lines = run(smoke, FakeRealtimeSTT(), timeout_s=0.05)
    assert code == 1 and any("stopped listening (timeout)" in line for line in lines)


def test_speak_pcm_saves_the_wav_and_returns_16_khz_pcm(smoke, tmp_path) -> None:
    out = tmp_path / "s.wav"
    pcm = smoke.speak_pcm(FakeTTS(), "नमस्ते", out)
    assert out.read_bytes() == silent_wav() and abs(len(pcm) - 2 * 1600) <= 2  # 0.1 s at 16 kHz


def test_parse_params(smoke) -> None:
    assert smoke.parse_params(["stream_type=x", "a=b=c"]) == {"stream_type": "x", "a": "b=c"}
    with pytest.raises(ValueError, match="name=value"):
        smoke.parse_params(["oops"])


def test_print_raw(smoke, capsys) -> None:
    smoke.print_raw('{"type": "x"}')
    smoke.print_raw(b"\0\0\0")
    assert capsys.readouterr().out.splitlines()[-1].endswith("raw: <3 binary bytes>")


def test_main_without_a_key_or_with_bad_params(smoke, monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.chdir(tmp_path)  # no .env here: never the real one
    monkeypatch.setenv("SARVAM_API_KEY", "")
    assert smoke.main([]) == 2
    assert "SARVAM_API_KEY is not set" in capsys.readouterr().err
    monkeypatch.setenv("SARVAM_API_KEY", KEY)
    assert smoke.main(["--param", "bad"]) == 2


def test_main_runs_and_never_prints_the_key(smoke, monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SARVAM_API_KEY", KEY)
    monkeypatch.setenv("SARVAM_STREAM_PARAMS", "stream_type=a")
    seen = {}

    async def fake_stream(realtime, pcm, mode, flush):
        seen.update(realtime=realtime, mode=mode, flush=flush)
        return 0

    monkeypatch.setattr(smoke, "speak_pcm", lambda tts, text, out: PCM)
    monkeypatch.setattr(smoke, "stream", fake_stream)
    assert smoke.main(["--mode", "codemix", "--param", "stream_type=b"]) == 0
    assert seen["mode"] == "codemix" and seen["realtime"].params == {"stream_type": "b"}
    assert seen["flush"] is False
    assert smoke.main(["--flush"]) == 0 and seen["flush"] is True
    printed = capsys.readouterr().out
    assert "mode=codemix&stream_type=b" in printed and "0.5 s at 16 kHz" in printed
    assert KEY not in printed


def test_main_reports_a_tts_failure(smoke, monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SARVAM_API_KEY", KEY)

    def fail(tts, text, out):
        raise SpeechError("HTTP 429")

    monkeypatch.setattr(smoke, "speak_pcm", fail)
    assert smoke.main([]) == 1 and "TTS failed: HTTP 429" in capsys.readouterr().err
