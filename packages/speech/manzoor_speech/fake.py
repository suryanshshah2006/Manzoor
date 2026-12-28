"""Scripted speech providers for tests: no network. Audio itself is never kept, only sizes."""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass

from manzoor_speech.base import SpeechCall, SpeechError, check_tts_text


def silent_wav(seconds: float = 0.1, rate: int = 8_000) -> bytes:
    """A short, valid, silent mono 16-bit WAV."""
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(b"\0\0" * int(seconds * rate))
    return out.getvalue()


@dataclass(frozen=True)
class FakeSTTRequest:
    audio_bytes: int  # the length only: tests never keep audio
    content_type: str
    language_code: str
    mode: str
    audio_seconds: float | None


class FakeSTT:
    """Returns the scripted transcripts in order. An Exception in the script is raised instead."""

    name = "fake"

    def __init__(self, transcripts: list[str | Exception]) -> None:
        self._transcripts = list(transcripts)
        self.requests: list[FakeSTTRequest] = []
        self.calls: list[SpeechCall] = []

    def transcribe(
        self,
        audio: bytes,
        content_type: str,
        language_code: str,
        mode: str,
        audio_seconds: float | None = None,
    ) -> str:
        self.requests.append(
            FakeSTTRequest(len(audio), content_type, language_code, mode, audio_seconds)
        )
        self.calls.append(SpeechCall(self.name, "fake", "stt", 0.0, audio_seconds=audio_seconds))
        if not self._transcripts:
            raise SpeechError("FakeSTT has no scripted transcript left")
        transcript = self._transcripts.pop(0)
        if isinstance(transcript, Exception):
            raise transcript
        return transcript


@dataclass(frozen=True)
class FakeTTSRequest:
    text: str
    language_code: str


class FakeTTS:
    """Returns a silent WAV for every text, or raises `error` if one is given."""

    name = "fake"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.requests: list[FakeTTSRequest] = []
        self.calls: list[SpeechCall] = []

    def speak(self, text: str, language_code: str) -> bytes:
        check_tts_text(text)
        self.requests.append(FakeTTSRequest(text, language_code))
        self.calls.append(SpeechCall(self.name, "fake", "tts", 0.0, characters=len(text)))
        if self.error is not None:
            raise self.error
        return silent_wav()
