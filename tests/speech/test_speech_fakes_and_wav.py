"""Fake speech providers and the WAV helpers."""

import io
import wave

import pytest

from manzoor_speech import (
    FakeSTT,
    FakeTTS,
    SpeechError,
    join_wavs,
    silent_wav,
    wav_seconds,
)


def test_fake_stt_returns_scripted_transcripts_and_keeps_only_sizes() -> None:
    stt = FakeSTT(["pehla", SpeechError("down")])
    assert stt.transcribe(b"1234", "audio/webm", "hi-IN", "translit", 2.0) == "pehla"
    with pytest.raises(SpeechError, match="down"):
        stt.transcribe(b"12", "audio/webm", "hi-IN", "translit")
    with pytest.raises(SpeechError, match="no scripted transcript left"):
        stt.transcribe(b"1", "audio/webm", "hi-IN", "translit")
    assert stt.requests[0].audio_bytes == 4 and stt.requests[0].audio_seconds == 2.0
    assert not hasattr(stt.requests[0], "audio")
    assert [c.kind for c in stt.calls] == ["stt"] * 3 and stt.calls[0].audio_seconds == 2.0


def test_fake_tts_returns_a_wav_and_records_the_text() -> None:
    tts = FakeTTS()
    audio = tts.speak("नमस्ते", "hi-IN")
    assert wav_seconds(audio) > 0
    assert [(r.text, r.language_code) for r in tts.requests] == [("नमस्ते", "hi-IN")]
    assert tts.calls[0].characters == len("नमस्ते")


def test_fake_tts_error_and_empty_text() -> None:
    with pytest.raises(SpeechError, match="boom"):
        FakeTTS(SpeechError("boom")).speak("x", "en-IN")
    with pytest.raises(SpeechError, match="empty"):
        FakeTTS().speak("", "en-IN")


def test_wav_seconds() -> None:
    assert wav_seconds(silent_wav(1.5)) == pytest.approx(1.5)
    with pytest.raises(ValueError, match="not a readable WAV"):
        wav_seconds(b"OggS not a wav")
    with pytest.raises(ValueError, match="not a readable WAV"):
        wav_seconds(silent_wav()[:30])  # header cut short


def _wav(rate: int, channels: int = 1) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(b"\0\0" * channels * 10)
    return out.getvalue()


def test_wav_with_no_frame_rate_is_refused() -> None:
    audio = bytearray(_wav(8000))
    audio[24:28] = (0).to_bytes(4, "little")  # the fmt chunk's sample rate
    with pytest.raises(ValueError, match="no frame rate"):
        wav_seconds(bytes(audio))


def test_join_wavs() -> None:
    one = silent_wav(0.2)
    assert join_wavs([one]) is one
    assert wav_seconds(join_wavs([one, silent_wav(0.3)])) == pytest.approx(0.5)
    with pytest.raises(ValueError, match="different formats"):
        join_wavs([_wav(8000), _wav(16000)])
    with pytest.raises(ValueError, match="not a readable WAV"):
        join_wavs([one, b"junk"])
