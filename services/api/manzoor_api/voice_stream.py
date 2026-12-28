"""Relay between the browser's microphone WebSocket and a realtime speech-to-text stream.

Browser -> server: binary frames of mono PCM16 at 16 kHz (~100 ms each), then the text
message {"type": "stop"} (the user pressed stop, or the page's auto-stop after speech ended).
Server -> browser: {"type": "partial", "text"}, {"type": "speech_start"}, {"type":
"speech_end"}, {"type": "limit"} (25 s reached: treated as stop).

On stop the stream sends Sarvam {"event": "end"}; the relay then reads on until session.end
(which also gives the billed seconds), for at most FINAL_WAIT_S. The caller closes the
stream (code 1000) afterwards: Sarvam does not close it.

relay() returns the final transcript (finals joined by spaces; "" if nothing was said) or
raises SpeechError, after which the caller tells the browser to fall back to uploading its
own copy of the audio. Audio and text pass through memory only: nothing here logs them.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from manzoor_speech import BYTES_PER_SECOND, RealtimeStream, SpeechError

MAX_STREAM_SECONDS = 25
MAX_STREAM_BYTES = MAX_STREAM_SECONDS * BYTES_PER_SECOND  # 800,000 bytes
MAX_FRAME_BYTES = BYTES_PER_SECOND  # one frame is ~100 ms; refuse anything over 1 s
FINAL_WAIT_S = 5.0  # after {"event": "end"}: how long to wait for the final and session.end


class BadFrame(Exception):
    """The browser sent something that is not a PCM16 frame or a stop message."""


@dataclass
class Relay:
    browser: WebSocket
    stream: RealtimeStream
    final_wait_s: float = field(default_factory=lambda: FINAL_WAIT_S)
    finals: list[str] = field(default_factory=list)
    pending: bool = False  # speech heard (speech_start or a partial) but not finalised yet
    stopped: bool = False  # the browser's audio has ended and {"event": "end"} was sent
    sent_bytes: int = 0
    warnings: list[str] = field(default_factory=list)  # codes of non-fatal stream errors

    async def run(self) -> str:
        upstream = asyncio.create_task(self._upstream())
        downstream = asyncio.create_task(self._downstream())
        try:
            done, _ = await asyncio.wait(
                {upstream, downstream}, return_when=asyncio.FIRST_COMPLETED
            )
            if upstream not in done:  # the stream ended or failed while the user was speaking
                upstream.cancel()
                downstream.result()  # re-raises a SpeechError
                raise SpeechError("Sarvam realtime ended the stream before the audio did")
            upstream.result()  # WebSocketDisconnect or BadFrame from the browser
            try:  # until session.end: the last final comes before it
                await asyncio.wait_for(downstream, self.final_wait_s)
            except TimeoutError:  # no session.end: use what came, billed seconds unknown
                if self.pending and not self.finals:  # speech was heard, never finalised
                    raise SpeechError("No final transcript from Sarvam realtime") from None
            return self._transcript()
        finally:
            for task in (upstream, downstream):
                task.cancel()
            await asyncio.gather(upstream, downstream, return_exceptions=True)

    def _transcript(self) -> str:
        return " ".join(text.strip() for text in self.finals if text.strip())

    async def _upstream(self) -> None:
        while True:
            message = await self.browser.receive()
            if message["type"] == "websocket.disconnect":
                raise WebSocketDisconnect(message.get("code", 1000))
            data = message.get("bytes")
            if data is None:
                if _is_stop(message.get("text")):
                    break
                raise BadFrame("only PCM frames and a stop message are accepted")
            if not data or len(data) > MAX_FRAME_BYTES or len(data) % 2:
                raise BadFrame("a frame must be 16-bit PCM of at most 1 s")
            if self.sent_bytes + len(data) > max_stream_bytes():
                await self.browser.send_json({"type": "limit"})
                break
            await self.stream.send_audio(data)
            self.sent_bytes += len(data)
        await self.stream.finish()
        self.stopped = True

    async def _downstream(self) -> None:
        async for event in self.stream.events():
            if event.type == "transcript.partial":
                self.pending = True
                await self.browser.send_json({"type": "partial", "text": event.text or ""})
            elif event.type == "vad.speech_start":
                self.pending = True
                await self.browser.send_json({"type": "speech_start"})
            elif event.type == "vad.speech_end":
                await self.browser.send_json({"type": "speech_end"})
            elif event.type == "transcript.final":
                self.finals.append(event.text or "")
                self.pending = False
            elif event.type == "error":
                if event.is_fatal:
                    raise SpeechError(f"Sarvam realtime error {event.code}")
                self.warnings.append(str(event.code))
            elif event.type == "session.end":
                return
            # session.begin, anything new: nothing to relay


def max_stream_bytes() -> int:
    return MAX_STREAM_BYTES  # read at run time, so tests can lower it


def _is_stop(text: Any) -> bool:
    try:
        return json.loads(text) == {"type": "stop"}
    except (TypeError, ValueError):
        return False
