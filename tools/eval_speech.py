"""LIVE speech evaluation: recorded answers -> Sarvam STT -> the intake extraction. By hand.

    python tools/eval_speech.py
    python tools/eval_speech.py --manifest eval/speech/manifest.csv --out eval/speech/results.md

Real, billed calls: Sarvam REST speech-to-text (SARVAM_STT_MODEL, default saaras:v4) and the
LLM (LLM_PROVIDER=gemini, LLM_API_KEY), all read from .env via Settings.

eval/speech/manifest.csv has one row per recording: file (in eval/speech/audio/, which is
git-ignored: .wav, .m4a or .mp3, at most 30 s), fact (a journey fact), expected (one of that
fact's allowed values, true/false for a yes/no fact, or "unclear"), note (free text).

Each recording is transcribed in both hi-IN modes, translit and transcribe, and each
transcript goes through the same extraction the app uses (IntakeAgent.answer for that one
fact, with the question in hi for translit and hi_deva for transcribe). Scores:

- PASS   the expected value was accepted.
- SAFE   the answer was rejected (asked again): expected "unclear", or a value the extraction
         could not read safely. Costs the user a re-ask, never a wrong fact.
- WRONG  a value was accepted that is not the expected one, including any value for an
         "unclear" row: the dangerous case.
- ERROR  the STT or LLM call failed: not scored.

LLM requests are paced for the Gemini free tier (15 requests a minute): at least LLM_GAP_S
apart, the provider's own retries included. If the provider still gives up on a 429, the
API's retryDelay (or DEFAULT_RETRY_DELAY_S if it names none) is waited once, then one more try.

Prints each row (transcript, value, outcome, STT ms, LLM ms; the full error text for an
ERROR) and a summary per mode (counts, median latencies, audio seconds, STT cost at
STT_RS_PER_MINUTE), and writes the same to eval/speech/results.md, where an ERROR shows only
the error class and HTTP status. Transcripts are written there (the user's own voice,
synthetic content); audio is not. Exit code 0 if nothing is WRONG, 1 otherwise, 2 if it
cannot start.
"""

from __future__ import annotations

import argparse
import csv
import re
import statistics
import struct
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from manzoor_agents import Asked, IntakeAgent, ServiceUnavailable, rejection_reason
from manzoor_agents.llm import GeminiProvider, LLMError, LLMProvider
from manzoor_agents.llm.gemini import RATE_LIMITED
from manzoor_api.settings import Settings
from manzoor_rules import JOURNEYS_DIR, FactType, Journey, Messages, load_journey, load_messages
from manzoor_rules.conditions import FactValue
from manzoor_speech import SarvamSTT, SpeechError, SpeechToText
from manzoor_speech.wav import wav_seconds

ROOT = Path(__file__).resolve().parents[1]
PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
EVAL_DIR = ROOT / "eval" / "speech"
LANGUAGE_CODE = "hi-IN"
MODES = (("translit", "hi"), ("transcribe", "hi_deva"))  # STT mode, UI language of the agent
STT_RS_PER_MINUTE = 0.49  # Sarvam pricing page, speech-to-text, retrieved 28 Dec 2026
MAX_AUDIO_S = 30.0  # Sarvam REST STT limit
UNCLEAR = "unclear"
OUTCOMES = ("PASS", "SAFE", "WRONG", "ERROR")
CONTENT_TYPES = {".wav": "audio/wav", ".m4a": "audio/mp4", ".mp3": "audio/mpeg"}
COLUMNS = ["file", "fact", "expected", "note"]
LLM_GAP_S = 4.5  # Gemini free tier: 15 requests a minute; one per 4.5 s is 13.3 a minute
DEFAULT_RETRY_DELAY_S = 60.0  # a 429 that names no retryDelay: wait out a whole minute
STATUS_LABELS = {429: "rate limited", 503: "unavailable"}


class ManifestError(ValueError):
    """The manifest or a recording cannot be used."""


@dataclass(frozen=True)
class Row:
    file: str
    fact: str
    expected: FactValue | None  # None: "unclear", the answer should be rejected
    note: str

    @property
    def expected_text(self) -> str:
        return show(self.expected)


@dataclass(frozen=True)
class Result:
    row: Row
    mode: str
    outcome: str
    transcript: str | None = None
    value: FactValue | None = None  # the accepted value, None if rejected
    reason: str | None = None  # the rejection code (e.g. evidence_not_found), or error
    error: str | None = None  # short form of a failed call for the report, see short_error
    stt_ms: float | None = None
    llm_ms: float | None = None
    audio_seconds: float | None = None


def show(value: FactValue | None) -> str:
    if value is None:
        return UNCLEAR
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


# ---- manifest ------------------------------------------------------------------------------


def parse_expected(journey: Journey, fact_name: str, text: str) -> FactValue | None:
    fact = journey.facts.get(fact_name)
    if fact is None:
        raise ManifestError(f"unknown fact {fact_name!r}")
    text = text.strip()
    if text.lower() == UNCLEAR:
        return None
    if fact.type is FactType.BOOL:
        if text.lower() in ("true", "false"):
            return text.lower() == "true"
        raise ManifestError(f"{fact_name} is yes/no: expected true, false or unclear")
    if text in fact.allowed:
        return text
    raise ManifestError(f"{fact_name}: {text!r} is not one of {sorted(fact.allowed)} or unclear")


def load_manifest(path: Path, journey: Journey, audio_dir: Path) -> list[Row]:
    """Every row, checked: known fact, allowed expected value, an existing supported file."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != COLUMNS:
                raise ManifestError(f"{path.name}: the columns must be {','.join(COLUMNS)}")
            lines = list(reader)
    except OSError as exc:
        raise ManifestError(f"cannot read {path}: {type(exc).__name__}") from None
    rows, problems = [], []
    for number, line in enumerate(lines, start=2):
        try:
            file = (line["file"] or "").strip()
            if Path(file).suffix.lower() not in CONTENT_TYPES:
                raise ManifestError(f"{file!r}: use .wav, .m4a or .mp3")
            if not (audio_dir / file).is_file():
                raise ManifestError(f"{file} is not in {audio_dir}")
            fact = (line["fact"] or "").strip()
            expected = parse_expected(journey, fact, line["expected"] or "")
            rows.append(Row(file, fact, expected, (line["note"] or "").strip()))
        except ManifestError as exc:
            problems.append(f"line {number}: {exc}")
    if problems:
        raise ManifestError("\n".join(problems))
    if not rows:
        raise ManifestError(f"{path.name} has no rows")
    return rows


# ---- audio length (for the cost and the 30 s limit) ----------------------------------------


def audio_seconds(audio: bytes, suffix: str) -> float | None:
    """Length in seconds, or None if it cannot be read from the file."""
    if suffix == ".wav":
        try:
            return wav_seconds(audio)
        except ValueError:
            return None
    if suffix == ".m4a":
        return m4a_seconds(audio)
    return mp3_seconds(audio)


def _mp4_boxes(data: bytes, start: int, end: int) -> Iterator[tuple[bytes, int, int]]:
    """(type, body start, box end) for each box in data[start:end]. Handles 64-bit sizes and
    size 0 (to the end); stops at a box that does not fit."""
    at = start
    while at + 8 <= end:
        size, kind = struct.unpack(">I4s", data[at : at + 8])
        head = 8
        if size == 1:
            if at + 16 > end:
                return
            size, head = struct.unpack(">Q", data[at + 8 : at + 16])[0], 16
        elif size == 0:
            size = end - at
        if size < head or at + size > end:
            return
        yield kind, at + head, at + size
        at += size


def _mp4_find(data: bytes, path: tuple[bytes, ...], start: int, end: int) -> tuple[int, int]:
    """Body start and end of the first box along path (e.g. moov, mvhd), or (-1, -1)."""
    for kind, body, box_end in _mp4_boxes(data, start, end):
        if kind != path[0]:
            continue
        if len(path) == 1:
            return body, box_end
        found = _mp4_find(data, path[1:], body, box_end)
        if found[0] >= 0:
            return found
    return -1, -1


def _mp4_header_seconds(data: bytes, body: int, end: int) -> float | None:
    """duration / timescale from an mvhd or mdhd body (full box: version, flags, times).
    Version 0 has 32-bit times and duration, version 1 64-bit."""
    version = data[body] if body < end else None
    if version == 0 and body + 20 <= end:
        timescale, duration = struct.unpack(">II", data[body + 12 : body + 20])
        unknown = 0xFFFFFFFF
    elif version == 1 and body + 32 <= end:
        timescale, duration = struct.unpack(">IQ", data[body + 20 : body + 32])
        unknown = 0xFFFFFFFFFFFFFFFF
    else:
        return None
    if not timescale or not duration or duration == unknown:
        return None
    return duration / timescale


def m4a_seconds(audio: bytes) -> float | None:
    """The movie header (moov/mvhd) duration / timescale, else the first track's media header
    (moov/trak/mdia/mdhd). Found by walking the boxes: the bytes "mvhd" can also occur inside
    the audio data, which comes before moov in Windows Sound Recorder files."""
    for path in ((b"moov", b"mvhd"), (b"moov", b"trak", b"mdia", b"mdhd")):
        body, end = _mp4_find(audio, path, 0, len(audio))
        seconds = _mp4_header_seconds(audio, body, end) if body >= 0 else None
        if seconds is not None:
            return seconds
    return None


_MP3_BITRATES = {  # kbit/s by bitrate index, Layer III
    1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),  # MPEG-1
    2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),  # MPEG-2 and 2.5
}
_MP3_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def mp3_seconds(audio: bytes) -> float | None:
    """Layer III only. The Xing/Info frame count when present (VBR and LAME CBR), else the
    first frame's bitrate over the file size (CBR)."""
    start = 0
    if audio[:3] == b"ID3" and len(audio) >= 10:
        size = audio[6:10]
        start = 10 + ((size[0] << 21) | (size[1] << 14) | (size[2] << 7) | size[3])
    header = audio[start : start + 4]
    if len(header) < 4 or header[0] != 0xFF or header[1] & 0xE0 != 0xE0:
        return None
    version, layer = (header[1] >> 3) & 3, (header[1] >> 1) & 3
    rate_index, bitrate_index = (header[2] >> 2) & 3, header[2] >> 4
    if version == 1 or layer != 1 or rate_index == 3 or bitrate_index in (0, 15):
        return None  # reserved version, not Layer III, or a free/bad bitrate
    rate = _MP3_RATES[version][rate_index]
    samples = 1152 if version == 3 else 576
    tag = audio.find(b"Xing", start, start + 200)
    if tag < 0:
        tag = audio.find(b"Info", start, start + 200)
    if tag >= 0 and len(audio) >= tag + 12:
        flags, frames = struct.unpack(">II", audio[tag + 4 : tag + 12])
        if flags & 1:
            return frames * samples / rate
    kbps = _MP3_BITRATES[1 if version == 3 else 2][bitrate_index]
    return (len(audio) - start) * 8 / (kbps * 1000)


# ---- LLM pacing and error summaries --------------------------------------------------------

_RETRY_DELAY = re.compile(
    r"retryDelay['\"]?\s*:\s*['\"]?(\d+(?:\.\d+)?)s|retry in (\d+(?:\.\d+)?)\s*s"
)
_STATUS = re.compile(r"(?<![\d.])([45]\d\d)(?![\d.])")


def retry_delay(message: str) -> float | None:
    """The API's suggested wait in seconds, from a rate-limit error's text, or None."""
    found = _RETRY_DELAY.search(message)
    if found is None:
        return None
    return float(found.group(1) or found.group(2))


def short_error(exc: Exception) -> str:
    """The error class and HTTP status, e.g. "LLMError 429 rate limited", for results.md.
    The full text (which can be long) is printed to the terminal only."""
    found = _STATUS.search(str(exc))
    if found is None:
        return type(exc).__name__
    status = int(found.group(1))
    label = STATUS_LABELS.get(status)
    return f"{type(exc).__name__} {status}" + (f" {label}" if label else "")


class PacedLLM:
    """The LLM, paced for a requests-per-minute quota. Every request starts at least gap_s
    after the previous one: generate_json pauses before the first attempt, and the provider
    gets pause() as its sleep, so its own retries are paced too. If the provider gives up on
    a 429, the API's retryDelay is waited once and the call made once more."""

    def __init__(
        self,
        make: Callable[[Callable[[float], None]], LLMProvider],
        gap_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        say: Callable[[str], None] = print,
    ) -> None:
        """make(pause): builds the provider, giving it pause as its sleep between retries.
        gap_s: seconds between requests, LLM_GAP_S if None."""
        self._gap_s = LLM_GAP_S if gap_s is None else gap_s
        self._clock, self._sleep, self._say = clock, sleep, say
        self._last: float | None = None
        self.inner = make(self.pause)

    @property
    def calls(self) -> list:
        return self.inner.calls

    def pause(self, wait_s: float = 0.0) -> None:
        """Before a request: wait at least wait_s, and until gap_s after the last request."""
        if self._last is not None:
            wait_s = max(wait_s, self._last + self._gap_s - self._clock())
        if wait_s > 0:
            self._sleep(wait_s)
        self._last = self._clock()

    def generate_json(
        self, system_prompt: str, user_message: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        self.pause()
        try:
            return self.inner.generate_json(system_prompt, user_message, schema)
        except LLMError as exc:
            if RATE_LIMITED not in str(exc):
                raise
            delay = retry_delay(str(exc))
        wait = DEFAULT_RETRY_DELAY_S if delay is None else delay
        self._say(f"      rate limited: waiting {wait:.0f} s as the API asks, then one more try")
        self.pause(wait)
        return self.inner.generate_json(system_prompt, user_message, schema)


# ---- scoring -------------------------------------------------------------------------------


def outcome(expected: FactValue | None, accepted: bool, value: FactValue | None) -> str:
    """PASS, SAFE or WRONG (see the module docstring). bool and str never compare equal."""
    if not accepted:
        return "SAFE"
    if expected is not None and type(value) is type(expected) and value == expected:
        return "PASS"
    return "WRONG"


def extract(
    journey: Journey, messages: Messages, llm: LLMProvider, lang: str, fact: str, transcript: str
) -> tuple[bool, FactValue | None, str | None]:
    """The app's own extraction for one fact: (accepted, value, rejection code).
    Raises LLMError if the provider failed."""
    question = getattr(messages.questions[fact].text, lang)
    turn = IntakeAgent(journey, messages, llm, lang).answer(
        Asked(fact, question, None, {}), transcript
    )
    if isinstance(turn, ServiceUnavailable):
        raise LLMError(turn.error)
    if fact in turn.facts:
        return True, turn.facts[fact], None
    return False, None, rejection_reason(turn)


def _ms(calls: list, since: int) -> float:
    return sum(call.latency_ms for call in calls[since:])


def evaluate_row(
    row: Row,
    audio: bytes,
    seconds: float | None,
    stt: SpeechToText,
    llm: LLMProvider,
    journey: Journey,
    messages: Messages,
) -> list[Result]:
    """One Result per mode."""
    content_type = CONTENT_TYPES[Path(row.file).suffix.lower()]
    results = []
    for mode, lang in MODES:
        common = {"row": row, "mode": mode, "audio_seconds": seconds}
        if seconds is not None and seconds > MAX_AUDIO_S:
            results.append(
                Result(outcome="ERROR", reason=f"longer than {MAX_AUDIO_S:.0f} s", **common)
            )
            continue
        before = len(stt.calls)
        try:
            transcript = stt.transcribe(audio, content_type, LANGUAGE_CODE, mode, seconds)
        except SpeechError as exc:
            results.append(
                Result(
                    outcome="ERROR",
                    reason=str(exc),
                    error=short_error(exc),
                    stt_ms=_ms(stt.calls, before),
                    **common,
                )
            )
            continue
        stt_ms = _ms(stt.calls, before)
        before = len(llm.calls)
        try:
            accepted, value, reason = extract(journey, messages, llm, lang, row.fact, transcript)
        except LLMError as exc:
            results.append(
                Result(
                    outcome="ERROR",
                    transcript=transcript,
                    reason=str(exc),
                    error=short_error(exc),
                    stt_ms=stt_ms,
                    llm_ms=_ms(llm.calls, before),
                    **common,
                )
            )
            continue
        results.append(
            Result(
                outcome=outcome(row.expected, accepted, value),
                transcript=transcript,
                value=value,
                reason=reason,
                stt_ms=stt_ms,
                llm_ms=_ms(llm.calls, before),
                **common,
            )
        )
    return results


# ---- report --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Summary:
    mode: str
    counts: Counter
    median_stt_ms: float | None
    median_llm_ms: float | None
    audio_seconds: float
    unknown_length: int  # recordings whose length could not be read: not in the cost
    cost_rs: float


def summarise(results: Sequence[Result], mode: str) -> Summary:
    these = [r for r in results if r.mode == mode]
    stt = [r.stt_ms for r in these if r.stt_ms is not None and r.transcript is not None]
    llm = [r.llm_ms for r in these if r.llm_ms is not None and r.outcome != "ERROR"]
    sent = [r for r in these if r.stt_ms is not None]  # the audio went to Sarvam
    seconds = sum(r.audio_seconds for r in sent if r.audio_seconds is not None)
    return Summary(
        mode=mode,
        counts=Counter(r.outcome for r in these),
        median_stt_ms=statistics.median(stt) if stt else None,
        median_llm_ms=statistics.median(llm) if llm else None,
        audio_seconds=seconds,
        unknown_length=sum(1 for r in sent if r.audio_seconds is None),
        cost_rs=seconds / 60 * STT_RS_PER_MINUTE,
    )


def _num(ms: float | None) -> str:
    return "-" if ms is None else f"{ms:.0f}"


def result_line(r: Result) -> str:
    got = show(r.value) if r.value is not None else f"rejected ({r.reason})"
    if r.outcome == "ERROR":
        got = f"error: {r.reason}"
    return (
        f"{r.outcome:<5} {r.mode:<10} {r.row.file}  {r.row.fact}: expected {r.row.expected_text},"
        f" got {got}  | STT {_num(r.stt_ms)} ms, LLM {_num(r.llm_ms)} ms\n"
        f"      heard: {r.transcript if r.transcript is not None else '-'}"
    )


def summary_line(s: Summary) -> str:
    counts = " / ".join(f"{s.counts[o]} {o.lower()}" for o in OUTCOMES)
    unknown = f" (+{s.unknown_length} of unknown length)" if s.unknown_length else ""
    return (
        f"{s.mode}: {counts}; median STT {_num(s.median_stt_ms)} ms, median LLM"
        f" {_num(s.median_llm_ms)} ms; audio {s.audio_seconds:.1f} s{unknown};"
        f" STT cost Rs {s.cost_rs:.2f}"
    )


def _cell(text: str | None) -> str:
    return "-" if text is None or text == "" else text.replace("|", "\\|").replace("\n", " ")


def markdown(results: Sequence[Result], summaries: Sequence[Summary], header: str) -> str:
    lines = [
        "# Speech evaluation",
        "",
        header,
        "",
        "PASS: the expected value was accepted. SAFE: the answer was rejected (asked again).",
        "WRONG: a different value was accepted (the dangerous case). ERROR: a call failed.",
        f"STT cost at Rs {STT_RS_PER_MINUTE} per minute of audio (Sarvam pricing page,"
        " 28 Dec 2026).",
        "",
        "## Summary",
        "",
        "| Mode | Pass | Safe | Wrong | Error | Median STT ms | Median LLM ms | Audio s | STT Rs |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        unknown = f" (+{s.unknown_length} unknown)" if s.unknown_length else ""
        lines.append(
            f"| {s.mode} | {s.counts['PASS']} | {s.counts['SAFE']} | {s.counts['WRONG']} |"
            f" {s.counts['ERROR']} | {_num(s.median_stt_ms)} | {_num(s.median_llm_ms)} |"
            f" {s.audio_seconds:.1f}{unknown} | {s.cost_rs:.2f} |"
        )
    lines += [
        "",
        "## Rows",
        "",
        "| File | Mode | Fact | Expected | Transcript | Got | Outcome | STT ms | LLM ms |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        got = show(r.value) if r.value is not None else f"rejected: {r.reason}"
        if r.outcome == "ERROR":
            got = f"error: {r.error or r.reason}"  # short: the full text went to the terminal
        lines.append(
            f"| {_cell(r.row.file)} | {r.mode} | {r.row.fact} | {r.row.expected_text} |"
            f" {_cell(r.transcript)} | {_cell(got)} | **{r.outcome}** | {_num(r.stt_ms)} |"
            f" {_num(r.llm_ms)} |"
        )
    return "\n".join(lines) + "\n"


def run(
    rows: Sequence[Row],
    audio_dir: Path,
    stt: SpeechToText,
    llm: LLMProvider,
    journey: Journey,
    messages: Messages,
    say: Callable[[str], None] = print,
) -> tuple[list[Result], list[Summary]]:
    results: list[Result] = []
    for row in rows:
        audio = (audio_dir / row.file).read_bytes()
        seconds = audio_seconds(audio, Path(row.file).suffix.lower())
        for result in evaluate_row(row, audio, seconds, stt, llm, journey, messages):
            results.append(result)
            say(result_line(result))
        del audio  # nothing of the recording is kept
    summaries = [summarise(results, mode) for mode, _ in MODES]
    say("")
    for s in summaries:
        say(summary_line(s))
    return results, summaries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, default=EVAL_DIR / "manifest.csv")
    parser.add_argument("--audio", type=Path, default=EVAL_DIR / "audio")
    parser.add_argument("--out", type=Path, default=EVAL_DIR / "results.md")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    journey = load_journey(PACK)
    messages = load_messages(PACK, journey)
    try:
        rows = load_manifest(args.manifest, journey, args.audio)
    except ManifestError as exc:
        print(f"Cannot start: the manifest has problems:\n{exc}", file=sys.stderr)
        return 2
    try:
        settings = Settings()
    except ValidationError as exc:
        print(f"Cannot start: fix the settings in .env ({exc.error_count()} error(s))")
        return 2
    if settings.llm_provider != "gemini":
        print("LLM_PROVIDER is not 'gemini': this eval makes live calls. Set it in .env.")
        return 2
    try:
        stt = SarvamSTT(settings.sarvam_api_key, settings.sarvam_stt_model)
        llm = PacedLLM(
            lambda pause: GeminiProvider(
                settings.llm_api_key,
                settings.llm_model,
                thinking_level=settings.llm_thinking_level,
                sleep=pause,
            )
        )
    except (SpeechError, LLMError) as exc:
        print(f"Cannot start: {exc}")
        return 2
    header = (
        f"STT {settings.sarvam_stt_model} ({LANGUAGE_CODE}, translit and transcribe), LLM"
        f" {settings.llm_model}, {len(rows)} recording(s)."
    )
    print(f"Speech eval: {header}\n")
    results, summaries = run(rows, args.audio, stt, llm, journey, messages)
    args.out.write_text(markdown(results, summaries, header), encoding="utf-8")
    print(f"\nWrote {args.out}")
    return 1 if any(r.outcome == "WRONG" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
