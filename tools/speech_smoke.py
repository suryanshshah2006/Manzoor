"""LIVE smoke test of Sarvam speech. Makes real, billed API calls: run it by hand only.

    python tools/speech_smoke.py                 # writes smoke.wav in the current folder
    python tools/speech_smoke.py --out other.wav

Speaks the journey's first question (hi_deva, a synthetic messages.yaml text, no personal
data) with text-to-speech, saves the WAV, then sends that WAV back to speech-to-text once in
each mode (translit, transcribe, codemix; language hi-IN) and prints each transcript and the
latency of every call. Reads SARVAM_API_KEY, SARVAM_STT_MODEL, SARVAM_TTS_MODEL and
SARVAM_TTS_SPEAKER from .env via Settings. The key is never printed.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from manzoor_api.settings import Settings
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages
from manzoor_speech import (
    SarvamSTT,
    SarvamTTS,
    SpeechError,
    SpeechToText,
    TextToSpeech,
    wav_seconds,
)

PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
MODES = ("translit", "transcribe", "codemix")
LANGUAGE_CODE = "hi-IN"


def first_question() -> str:
    journey = load_journey(PACK)
    messages = load_messages(PACK, journey)
    return messages.questions[next(iter(journey.facts))].text.hi_deva


def run(
    tts: TextToSpeech,
    stt: SpeechToText,
    text: str,
    out: Path,
    say: Callable[[str], None] = print,
    clock: Callable[[], float] = time.perf_counter,
) -> int:
    """0 if every call worked, 1 if any failed (the rest still run once the WAV exists)."""
    say(f"TTS text ({len(text)} chars): {text}")
    start = clock()
    try:
        audio = tts.speak(text, LANGUAGE_CODE)
    except SpeechError as exc:
        say(f"TTS failed after {(clock() - start) * 1000:.0f} ms: {exc}")
        return 1
    out.write_bytes(audio)
    seconds = wav_seconds(audio)
    took = (clock() - start) * 1000
    say(f"TTS ok in {took:.0f} ms: {out} ({len(audio):,} bytes, {seconds:.1f} s)")
    failed = 0
    for mode in MODES:
        start = clock()
        try:
            transcript = stt.transcribe(audio, "audio/wav", LANGUAGE_CODE, mode, seconds)
        except SpeechError as exc:
            say(f"STT {mode}: failed after {(clock() - start) * 1000:.0f} ms: {exc}")
            failed = 1
            continue
        say(f"STT {mode} ({(clock() - start) * 1000:.0f} ms): {transcript}")
    return failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("smoke.wav"))
    args = parser.parse_args(argv)
    try:
        settings = Settings()
        tts = SarvamTTS(
            settings.sarvam_api_key, settings.sarvam_tts_model, settings.sarvam_tts_speaker
        )
        stt = SarvamSTT(settings.sarvam_api_key, settings.sarvam_stt_model)
    except (ValidationError, SpeechError) as exc:
        print(f"Cannot start: {exc}", file=sys.stderr)
        return 2
    print(f"Models: TTS {tts.model}, STT {stt.model}; speaker {tts.speaker or '(API default)'}")
    return run(tts, stt, first_question(), args.out)


if __name__ == "__main__":
    sys.exit(main())
