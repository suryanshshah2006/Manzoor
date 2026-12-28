"""Streaming speech-to-text: Sarvam's realtime WebSocket.

From docs.sarvam.ai (realtime streaming guide), 28 Dec 2026, verified against the live API
only by tools/stream_smoke.py:
- wss://api.sarvam.ai/speech-to-text-realtime/ws, key in the api-subscription-key header,
  query parameters language_code, model, mode (mode applies to the final transcript only;
  partials are plain transcription). Extra parameters (e.g. stream_type) come from
  SARVAM_STREAM_PARAMS, so a difference found by the smoke test needs no code change.
- Audio: mono PCM16 at 16 kHz, ~100 ms (3200-byte) binary frames.
- Server events (JSON): session.begin, vad.speech_start, vad.speech_end, transcript.partial,
  transcript.final, session.end (audio_duration_s = billed seconds), error {code, is_fatal,
  message}.

- Client events (JSON text frames): {"event": "end"} ends the audio; the server then sends
  its last transcript.final and session.end but does not close the socket: close() does,
  with code 1000. {"event": "flush"} force-finalises buffered audio; the guide lists it for
  manual mode only, so finish() sends it only when asked (stream_smoke.py --flush).
  (The live smoke run showed that 1 s of trailing silence brings neither a final nor
  session.end, so no silence is sent.)

NOT verified (the smoke test prints raw events to settle this): where the transcript text
sits in an event (read here from "transcript" or "text", at the top level or under "data").
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode

from pydantic import SecretStr
from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosedOK, InvalidStatus, WebSocketException

from manzoor_speech.base import SpeechCall, SpeechError
from manzoor_speech.sarvam import DEFAULT_STT_MODEL

REALTIME_URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
OPEN_TIMEOUT_S = 10.0
END_MESSAGE = json.dumps({"event": "end"})
FLUSH_MESSAGE = json.dumps({"event": "flush"})


@dataclass(frozen=True)
class StreamEvent:
    """One server event. text: partial or final transcript. Never logged: may hold speech."""

    type: str
    text: str | None = None
    audio_duration_s: float | None = None
    code: str | None = None
    is_fatal: bool = False
    message: str | None = None


def parse_event(raw: str) -> StreamEvent:
    """A server event from its JSON text. Raises SpeechError if it is not a typed object."""
    try:
        data = json.loads(raw)
    except ValueError:
        raise SpeechError("Sarvam realtime sent a message that is not JSON") from None
    if not isinstance(data, dict):
        raise SpeechError("Sarvam realtime sent JSON that is not an object")
    payload = data.get("data") if isinstance(data.get("data"), dict) else {}

    def field(name: str) -> Any:
        return data[name] if name in data else payload.get(name)

    kind = field("type") or field("event")
    if not isinstance(kind, str):
        raise SpeechError("Sarvam realtime sent an event without a type")
    text = field("transcript")
    if text is None:
        text = field("text")
    duration = field("audio_duration_s")
    code = field("code")
    message = field("message")
    return StreamEvent(
        type=kind,
        text=text if isinstance(text, str) else None,
        audio_duration_s=float(duration) if isinstance(duration, int | float) else None,
        code=None if code is None else str(code),
        is_fatal=field("is_fatal") is True,
        message=message if isinstance(message, str) else None,
    )


class RealtimeStream(Protocol):
    billed_seconds: float | None

    async def send_audio(self, pcm: bytes) -> None: ...  # pragma: no cover - protocol

    async def finish(self, flush: bool = False) -> None:
        """No more audio from the user. flush: force-finalise buffered audio first."""
        ...  # pragma: no cover - protocol

    def events(self) -> AsyncIterator[StreamEvent]: ...  # pragma: no cover - protocol

    async def close(self) -> None: ...  # pragma: no cover - protocol


class RealtimeSTT(Protocol):
    async def open(self, language_code: str, mode: str) -> RealtimeStream:
        """Raises SpeechError if the stream cannot be opened."""
        ...  # pragma: no cover - protocol


Connect = Callable[..., Awaitable[Any]]


class SarvamRealtimeSTT:
    name = "sarvam"

    def __init__(
        self,
        api_key: SecretStr,
        model: str = DEFAULT_STT_MODEL,
        params: Mapping[str, str] | None = None,
        connect: Connect | None = None,
        on_raw: Callable[[str | bytes], None] | None = None,
        price: Callable[[SpeechCall], SpeechCall] | None = None,
    ) -> None:
        """params: extra query parameters. connect: tests pass a fake websockets connect.
        on_raw: sees every server message as received; for the smoke test only (the server
        never sets it, so raw text cannot reach a log). price: returns a finished session's
        call with its cost filled in (manzoor_api.pricing), from the billed seconds."""
        if not api_key.get_secret_value():
            raise SpeechError("SARVAM_API_KEY is not set")
        self._api_key = api_key
        self.model = model
        self.params = dict(params or {})
        self._connect = connect or ws_connect
        self.on_raw = on_raw
        self.price = price
        self.calls: list[SpeechCall] = []

    def __repr__(self) -> str:
        return f"SarvamRealtimeSTT(model={self.model!r})"

    def url(self, language_code: str, mode: str) -> str:
        query = {"language_code": language_code, "model": self.model, "mode": mode, **self.params}
        return f"{REALTIME_URL}?{urlencode(query)}"

    async def open(self, language_code: str, mode: str) -> SarvamStream:
        try:
            socket = await self._connect(
                self.url(language_code, mode),
                additional_headers={"api-subscription-key": self._api_key.get_secret_value()},
                open_timeout=OPEN_TIMEOUT_S,
                max_size=2**20,
            )
        except InvalidStatus as exc:
            raise SpeechError(
                f"Sarvam realtime refused the connection: HTTP {exc.response.status_code}"
            ) from None
        except (OSError, TimeoutError, WebSocketException) as exc:
            raise SpeechError(f"Sarvam realtime connection failed: {type(exc).__name__}") from None
        return SarvamStream(socket, self)


class SarvamStream:
    """One open realtime session. Records one SpeechCall on close: latency from the end of
    the audio to the final transcript, and the billed seconds from session.end."""

    def __init__(self, socket: Any, owner: SarvamRealtimeSTT) -> None:
        self._socket = socket
        self._owner = owner
        self._opened = time.perf_counter()
        self._finished: float | None = None
        self._final_latency_ms: float | None = None
        self.sent_bytes = 0
        self.billed_seconds: float | None = None

    async def send_audio(self, pcm: bytes) -> None:
        await self._send(pcm)
        self.sent_bytes += len(pcm)

    async def finish(self, flush: bool = False) -> None:
        """Sends {"event": "end"} (after {"event": "flush"} if flush) as text frames."""
        self._finished = time.perf_counter()
        if flush:
            await self._send(FLUSH_MESSAGE)
        await self._send(END_MESSAGE)

    async def _send(self, data: bytes | str) -> None:
        try:
            await self._socket.send(data)
        except WebSocketException as exc:
            raise SpeechError(f"Sarvam realtime send failed: {type(exc).__name__}") from None

    async def events(self) -> AsyncIterator[StreamEvent]:
        while True:
            try:
                raw = await self._socket.recv()
            except ConnectionClosedOK:
                return
            except WebSocketException as exc:
                raise SpeechError(f"Sarvam realtime closed: {type(exc).__name__}") from None
            if self._owner.on_raw is not None:
                self._owner.on_raw(raw)
            if isinstance(raw, bytes):
                continue  # no binary messages are documented from the server
            event = parse_event(raw)
            if event.type == "session.end":
                self.billed_seconds = event.audio_duration_s
            elif event.type == "transcript.final" and self._finished and not self._final_latency_ms:
                self._final_latency_ms = (time.perf_counter() - self._finished) * 1000
            yield event

    async def close(self) -> None:
        try:
            await self._socket.close(code=1000)  # Sarvam leaves closing to the client
        except WebSocketException:
            pass  # already gone: nothing to release
        latency = self._final_latency_ms
        if latency is None:
            latency = (time.perf_counter() - self._opened) * 1000
        call = SpeechCall(
            provider=self._owner.name,
            model=self._owner.model,
            kind="stt_stream",
            latency_ms=latency,
            audio_seconds=self.billed_seconds,
        )
        price = self._owner.price
        self._owner.calls.append(call if price is None else price(call))
