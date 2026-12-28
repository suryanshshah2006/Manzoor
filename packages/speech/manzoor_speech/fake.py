"""Scripted speech providers for tests: no network. Audio itself is never kept, only sizes."""

from __future__ import annotations

import asyncio
import io
import wave
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from manzoor_speech.base import SpeechCall, SpeechError, check_tts_text
from manzoor_speech.realtime import StreamEvent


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


END = "END"  # in a FakeRealtimeSTT script: the server closes the stream normally here


class FakeRealtimeSTT:
    """A scripted realtime stream. Each script entry is a StreamEvent, an Exception (raised
    from events()) or END. on_open is queued when the stream opens, on_frame[i] after the
    i-th audio frame (0-based) arrives, on_finish when the audio ends. open_error: raised by
    open(). Audio is never kept, only counted."""

    name = "fake"

    def __init__(
        self,
        on_open: list[Any] | None = None,
        on_frame: dict[int, list[Any]] | None = None,
        on_finish: list[Any] | None = None,
        open_error: Exception | None = None,
    ) -> None:
        self.on_open = list(on_open or [])
        self.on_frame = dict(on_frame or {})
        self.on_finish = list(on_finish or [])
        self.open_error = open_error
        self.opened: list[tuple[str, str]] = []
        self.streams: list[FakeStream] = []
        self.calls: list[SpeechCall] = []

    async def open(self, language_code: str, mode: str) -> FakeStream:
        self.opened.append((language_code, mode))
        if self.open_error is not None:
            raise self.open_error
        stream = FakeStream(self)
        self.streams.append(stream)
        for item in self.on_open:
            stream.queue.put_nowait(item)
        return stream


class FakeStream:
    def __init__(self, owner: FakeRealtimeSTT) -> None:
        self.owner = owner
        self.queue: asyncio.Queue[Any] = asyncio.Queue()
        self.frames = 0
        self.sent_bytes = 0
        self.finished = False
        self.flushed = False
        self.closed = False
        self.billed_seconds: float | None = None

    async def send_audio(self, pcm: bytes) -> None:
        for item in self.owner.on_frame.get(self.frames, []):
            self.queue.put_nowait(item)
        self.frames += 1
        self.sent_bytes += len(pcm)

    async def finish(self, flush: bool = False) -> None:
        self.finished = True
        self.flushed = flush
        for item in self.owner.on_finish:
            self.queue.put_nowait(item)

    async def events(self) -> AsyncIterator[StreamEvent]:
        while True:
            item = await self.queue.get()
            if item == END:
                return
            if isinstance(item, Exception):
                raise item
            if item.type == "session.end":
                self.billed_seconds = item.audio_duration_s
            yield item

    async def close(self) -> None:
        self.closed = True
        self.owner.calls.append(
            SpeechCall("fake", "fake", "stt_stream", 0.0, audio_seconds=self.billed_seconds)
        )
