"""LIVE smoke test of Sarvam realtime (streaming) speech-to-text. Real, billed calls: by hand.

    python tools/stream_smoke.py                          # mode translit, hi-IN
    python tools/stream_smoke.py --mode transcribe
    python tools/stream_smoke.py --param stream_type=...  # try other query parameters
    python tools/stream_smoke.py --flush                  # also send {"event": "flush"}

Makes smoke audio with text-to-speech (the journey's first hi_deva question: synthetic text),
converts it to mono 16 kHz PCM16, streams it to the realtime WebSocket in ~100 ms chunks at
real-time pace, then sends {"event": "end"} (after {"event": "flush"} with --flush), waits
up to 5 s for transcript.final and session.end and closes the socket (code 1000). Prints
every event with its time since the first chunk (raw JSON too, to check where the
transcript sits), the final transcript and the billed seconds. Extra query parameters also
come from SARVAM_STREAM_PARAMS in .env; --param adds to or overrides them. The key is never
printed.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from pydantic import ValidationError

from manzoor_api.settings import Settings
from manzoor_speech import (
    CHUNK_BYTES,
    STREAM_RATE,
    SarvamRealtimeSTT,
    SarvamTTS,
    SpeechError,
    TextToSpeech,
    chunks,
    wav_to_stream_pcm,
)
from manzoor_speech.realtime import RealtimeSTT

sys.path.insert(0, str(Path(__file__).resolve().parent))
from speech_smoke import first_question  # noqa: E402

LANGUAGE_CODE = "hi-IN"
CHUNK_S = CHUNK_BYTES / (STREAM_RATE * 2)
END_WAIT_S = 5.0  # after {"event": "end"}: time allowed for the final and session.end


async def stream(
    realtime: RealtimeSTT,
    pcm: bytes,
    mode: str,
    say: Callable[[str], None] = print,
    pause: Callable[[float], Awaitable[None]] = asyncio.sleep,
    clock: Callable[[], float] = time.perf_counter,
    timeout_s: float | None = None,
    flush: bool = False,
) -> int:
    """0 if a final transcript came back, 1 otherwise."""
    try:
        session = await realtime.open(LANGUAGE_CODE, mode)
    except SpeechError as exc:
        say(f"open failed: {exc}")
        return 1
    start = clock()
    finals: list[str] = []

    def stamp() -> str:
        return f"{(clock() - start) * 1000:7.0f} ms"

    async def send() -> None:
        for chunk in chunks(pcm):
            await session.send_audio(chunk)
            await pause(CHUNK_S)
        sending = '{"event": "flush"} then {"event": "end"}' if flush else '{"event": "end"}'
        say(f"{stamp()}  audio sent ({len(pcm):,} bytes); sending {sending}")
        await session.finish(flush)

    async def listen() -> None:
        async for event in session.events():
            say(f"{stamp()}  {event.type}: {event.text or ''}")
            if event.type == "transcript.final":
                finals.append(event.text or "")
            if event.type == "session.end":
                return

    sender = asyncio.create_task(send())
    try:
        if timeout_s is None:  # the audio at real-time pace, then time for the last events
            timeout_s = len(pcm) / (STREAM_RATE * 2) + END_WAIT_S
        await asyncio.wait_for(listen(), timeout_s)
    except TimeoutError:
        say(f"{stamp()}  stopped listening (timeout)")
    except SpeechError as exc:
        say(f"{stamp()}  stream failed: {exc}")
    finally:
        sender.cancel()
        await asyncio.gather(sender, return_exceptions=True)
        await session.close()  # code 1000: Sarvam does not close the socket itself
    billed = session.billed_seconds
    say(f"final transcript: {' '.join(finals) or '(none)'}")
    say(f"billed audio: {'unknown (no session.end)' if billed is None else f'{billed:.1f} s'}")
    return 0 if finals else 1


def print_raw(raw: str | bytes) -> None:
    shown = raw if isinstance(raw, str) else f"<{len(raw)} binary bytes>"
    print(f"           raw: {shown}")


def speak_pcm(tts: TextToSpeech, text: str, out: Path) -> bytes:
    audio = tts.speak(text, LANGUAGE_CODE)
    out.write_bytes(audio)
    return wav_to_stream_pcm(audio)


def parse_params(values: list[str]) -> dict[str, str]:
    params = {}
    for value in values:
        name, sep, setting = value.partition("=")
        if not sep or not name:
            raise ValueError(f"--param needs name=value, not {value!r}")
        params[name] = setting
    return params


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", default="translit")
    parser.add_argument("--param", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--out", type=Path, default=Path("stream_smoke.wav"))
    parser.add_argument(
        "--flush", action="store_true", help='send {"event": "flush"} before {"event": "end"}'
    )
    args = parser.parse_args(argv)
    try:
        settings = Settings()
        params = {**settings.stream_params(), **parse_params(args.param)}
        tts = SarvamTTS(
            settings.sarvam_api_key, settings.sarvam_tts_model, settings.sarvam_tts_speaker
        )
        realtime = SarvamRealtimeSTT(
            settings.sarvam_api_key, settings.sarvam_stt_model, params, on_raw=print_raw
        )
    except (ValidationError, SpeechError, ValueError) as exc:
        print(f"Cannot start: {exc}", file=sys.stderr)
        return 2
    print(f"URL (key in a header, not shown): {realtime.url(LANGUAGE_CODE, args.mode)}")
    try:
        pcm = speak_pcm(tts, first_question(), args.out)
    except (SpeechError, ValueError) as exc:
        print(f"TTS failed: {exc}", file=sys.stderr)
        return 1
    print(f"smoke audio: {args.out} -> {len(pcm) / (STREAM_RATE * 2):.1f} s at 16 kHz")
    return asyncio.run(stream(realtime, pcm, args.mode, flush=args.flush))


if __name__ == "__main__":
    sys.exit(main())
