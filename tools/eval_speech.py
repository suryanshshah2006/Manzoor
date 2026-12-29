"""LIVE speech evaluation: recorded answers -> Sarvam STT -> the intake extraction. By hand.

    python tools/eval_speech.py
    python tools/eval_speech.py --manifest eval/speech/manifest.csv --out eval/speech/results.md

Real, billed calls: Sarvam REST speech-to-text (SARVAM_STT_MODEL, default saaras:v4) and the
LLM (LLM_PROVIDER=gemini, LLM_API_KEY), all read from .env via Settings.

eval/speech/manifest.csv has one row per recording: file (in eval/speech/audio/, which is
git-ignored, at most 30 s), fact (a journey fact), expected (one of that
fact's allowed values, true/false for a yes/no fact, or "unclear"), note (free text).
eval/speech/folders.csv says where those recordings are, one line per folder: folder (in
eval/speech/audio/, "." for that folder itself), speaker (a code, S1 to S4: never a name),
noise (quiet or noisy), note. Every manifest file is evaluated in every folder that exists. A
folder that does not exist is skipped and listed in the report; a manifest file missing from
a folder that exists is a problem. A numbered file (01.m4a) is found by its number in each
folder, whatever the padding and extension (1.mpeg, 01.wav: .m4a, .mp3, .mpeg, .wav, .ogg),
and sent with the content type of its real format, read from its first bytes: WAV, MP3,
MP4/M4A or OGG. Any other format stops the eval before any call. An MP3 is sent as its
complete frames only (clean_mp3: junk and data a phone app appended are left out, in memory,
never on disk), and its length for the cost is read from those same bytes; an MP3 with no
valid frame stops the eval before any call.

Each recording is transcribed in both hi-IN modes, translit and transcribe, and each
transcript goes through the same extraction the app uses (IntakeAgent.answer for that one
fact, with the question in hi for translit and hi_deva for transcribe). Scores:

- PASS   the expected value was accepted.
- SAFE   the answer was rejected (asked again): expected "unclear", or a value the extraction
         could not read safely. Costs the user a re-ask, never a wrong fact.
- WRONG  a value was accepted that is not the expected one, including any value for an
         "unclear" row: the dangerous case.
- ERROR  the STT or LLM call failed: not scored.

LLM requests are paced for the Gemini free tier (manzoor_agents.llm.PacedLLM: at least
4.5 s apart, the provider's own retries included; after a 429 the provider gave up on, the
API's retryDelay is waited once, then one more try).

Prints each row (transcript, value, outcome, STT ms, LLM ms; the full error text for an
ERROR), a summary per mode (counts, median latencies, audio seconds, STT cost at
STT_RS_PER_MINUTE) and the counts by speaker and by noise, and writes the same to
eval/speech/results.md (WRONG first, as the headline; plus S1 quiet vs S1 noisy), where an
ERROR shows only the error class and HTTP status. Transcripts are written there (synthetic
content); audio and names are not. Exit code 0 if nothing is WRONG, 1 otherwise, 2 if it
cannot start.
"""

from __future__ import annotations

import argparse
import csv
import re
import statistics
import struct
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from manzoor_agents import Asked, IntakeAgent, ServiceUnavailable, rejection_reason
from manzoor_agents.llm import GeminiProvider, LLMError, LLMProvider, PacedLLM
from manzoor_api.pricing import SARVAM_STT
from manzoor_api.settings import Settings
from manzoor_rules import JOURNEYS_DIR, FactType, Journey, Messages, load_journey, load_messages
from manzoor_rules.conditions import FactValue
from manzoor_speech import SarvamSTT, SpeechError, SpeechToText
from manzoor_speech.mp4 import m4a_seconds
from manzoor_speech.wav import wav_seconds

ROOT = Path(__file__).resolve().parents[1]
PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
EVAL_DIR = ROOT / "eval" / "speech"
LANGUAGE_CODE = "hi-IN"
MODES = (("translit", "hi"), ("transcribe", "hi_deva"))  # STT mode, UI language of the agent
STT_RS_PER_MINUTE = SARVAM_STT.amount  # manzoor_api.pricing
MAX_AUDIO_S = 30.0  # Sarvam REST STT limit
UNCLEAR = "unclear"
OUTCOMES = ("PASS", "SAFE", "WRONG", "ERROR")
EXTENSIONS = (".m4a", ".mp3", ".mpeg", ".wav", ".ogg")  # found by these; the type is sniffed
FORMATS = {  # sniffed content type -> name; all in Sarvam REST STT's list (docs.sarvam.ai)
    "audio/wav": "WAV",
    "audio/mpeg": "MP3",
    "audio/mp4": "MP4/M4A",
    "audio/ogg": "OGG",
}
COLUMNS = ["file", "fact", "expected", "note"]
FOLDER_COLUMNS = ["folder", "speaker", "noise", "note"]
SPEAKERS = ("S1", "S2", "S3", "S4")  # codes only: no names in the folders, rows or report
NOISE = ("quiet", "noisy")
_FOLDER_NAME = re.compile(r"\.|[A-Za-z0-9_-]+")  # "." is the audio folder itself
STATUS_LABELS = {429: "rate limited", 503: "unavailable"}


class ManifestError(ValueError):
    """The manifest, folders.csv or a recording cannot be used."""


@dataclass(frozen=True)
class Folder:
    """One folder of recordings (the manifest's files), all one speaker and noise level."""

    name: str  # in the audio folder; "." is the audio folder itself
    speaker: str  # S1..S4
    noise: str  # quiet or noisy
    note: str


AUDIO_ROOT = Folder(".", "S1", "quiet", "")  # without folders.csv: the files in audio/ only


@dataclass(frozen=True)
class Row:
    file: str  # relative to the audio folder, e.g. 01.m4a or s2/01.m4a
    fact: str
    expected: FactValue | None  # None: "unclear", the answer should be rejected
    note: str
    speaker: str  # S1..S4
    noise: str  # quiet or noisy
    content_type: str  # sniffed from the file's first bytes, see sniff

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


def _read_csv(path: Path, columns: list[str]) -> list[dict[str, str | None]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != columns:
                raise ManifestError(f"{path.name}: the columns must be {','.join(columns)}")
            return list(reader)
    except OSError as exc:
        raise ManifestError(f"cannot read {path}: {type(exc).__name__}") from None


def load_folders(path: Path) -> list[Folder]:
    """folders.csv: which recording folder is which speaker code and noise level."""
    folders, problems, seen = [], [], set()
    for number, line in enumerate(_read_csv(path, FOLDER_COLUMNS), start=2):
        try:
            name = (line["folder"] or "").strip()
            if not _FOLDER_NAME.fullmatch(name):
                raise ManifestError(f"folder {name!r}: use . or a plain folder name like s2")
            if name in seen:
                raise ManifestError(f"folder {name} is listed twice")
            speaker = (line["speaker"] or "").strip()
            if speaker not in SPEAKERS:
                raise ManifestError(f"speaker {speaker!r}: use a code, {', '.join(SPEAKERS)}")
            noise = (line["noise"] or "").strip().lower()
            if noise not in NOISE:
                raise ManifestError(f"noise {noise!r}: use {' or '.join(NOISE)}")
            seen.add(name)
            folders.append(Folder(name, speaker, noise, (line["note"] or "").strip()))
        except ManifestError as exc:
            problems.append(f"{path.name} line {number}: {exc}")
    if problems:
        raise ManifestError("\n".join(problems))
    if not folders:
        raise ManifestError(f"{path.name} has no folders")
    return folders


def sniff(head: bytes) -> str | None:
    """The content type from a file's first 12 bytes (whatever its extension), or None if it
    is none of WAV, MP3, MP4/M4A or OGG. Nothing else of the audio is read."""
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    if head[:3] == b"ID3":
        return "audio/mpeg"
    if len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE6 == 0xE2:  # sync + Layer III
        return "audio/mpeg"  # (Layer bits 00 is AAC ADTS: not MP3)
    if head[4:8] == b"ftyp":
        return "audio/mp4"
    if head[:4] == b"OggS":
        return "audio/ogg"
    return None


def find_clip(folder: Path, file: str) -> Path | None:
    """The recording for manifest file `file` in `folder`. A numbered name (01.m4a) matches
    that number with any padding and any of EXTENSIONS (1.mpeg, 01.wav, 001.mp3); any other
    name must be there as written. None if there is none; ManifestError if there are two."""
    stem = Path(file).stem
    if not stem.isdigit():
        path = folder / file
        return path if path.is_file() else None
    found = sorted(
        p
        for p in folder.iterdir()
        if p.stem.isdigit()
        and int(p.stem) == int(stem)
        and p.suffix.lower() in EXTENSIONS
        and p.is_file()
    )
    if len(found) > 1:
        names = ", ".join(p.name for p in found)
        raise ManifestError(f"{folder.name}: more than one recording numbered {int(stem)}: {names}")
    return found[0] if found else None


def load_manifest(
    path: Path,
    journey: Journey,
    audio_dir: Path,
    folders: Sequence[Folder] = (AUDIO_ROOT,),
    skipped: list[str] | None = None,
) -> list[Row]:
    """Every manifest row in every folder that exists, checked: known fact, allowed expected
    value, its recording in that folder (see find_clip) in a format Sarvam accepts (see sniff).
    A folder that does not exist is skipped (its name goes into `skipped`); a missing
    recording in a folder that exists, or one in another format, is a problem."""
    lines = _read_csv(path, COLUMNS)
    base, problems = [], []
    for number, line in enumerate(lines, start=2):
        try:
            file = (line["file"] or "").strip()
            if Path(file).suffix.lower() not in EXTENSIONS:
                raise ManifestError(f"{file!r}: use {', '.join(EXTENSIONS)}")
            fact = (line["fact"] or "").strip()
            expected = parse_expected(journey, fact, line["expected"] or "")
            base.append((file, fact, expected, (line["note"] or "").strip()))
        except ManifestError as exc:
            problems.append(f"line {number}: {exc}")
    rows = []
    for folder in folders:
        if not (audio_dir / folder.name).is_dir():
            if skipped is not None:
                skipped.append(folder.name)
            continue
        for file, fact, expected, note in base:
            try:
                clip = find_clip(audio_dir / folder.name, file)
            except ManifestError as exc:
                problems.append(str(exc))
                continue
            where = file if folder.name == "." else f"{folder.name}/{file}"
            if clip is None:
                problems.append(f"{where} is not in {audio_dir}")
                continue
            where = clip.relative_to(audio_dir).as_posix()
            with clip.open("rb") as handle:
                content_type = sniff(handle.read(12))
            if content_type is None:
                problems.append(
                    f"{where}: not a format Sarvam's REST STT accepts"
                    f" ({', '.join(FORMATS.values())}); convert it first"
                )
                continue
            if content_type == "audio/mpeg":
                try:
                    clean_mp3(clip.read_bytes())
                except ValueError as exc:
                    problems.append(f"{where}: {exc}")
                    continue
            rows.append(
                Row(where, fact, expected, note, folder.speaker, folder.noise, content_type)
            )
    if problems:
        raise ManifestError("\n".join(problems))
    if not rows:
        raise ManifestError(f"{path.name} has no rows")
    return rows


# ---- audio length (for the cost and the 30 s limit) ----------------------------------------


def audio_seconds(audio: bytes, content_type: str) -> float | None:
    """Length in seconds, or None if it cannot be read from the file (or for OGG, which has no
    reader here: its cost is shown as unknown length)."""
    if content_type == "audio/wav":
        try:
            return wav_seconds(audio)
        except ValueError:
            return None
    if content_type == "audio/mp4":
        return m4a_seconds(audio)
    if content_type == "audio/mpeg":
        return mp3_seconds(audio)
    return None


_MP3_BITRATES = {  # kbit/s by bitrate index, Layer III
    1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),  # MPEG-1
    2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),  # MPEG-2 and 2.5
}
_MP3_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _id3_end(audio: bytes) -> int:
    if audio[:3] == b"ID3" and len(audio) >= 10:
        size = audio[6:10]
        return 10 + ((size[0] << 21) | (size[1] << 14) | (size[2] << 7) | size[3])
    return 0


def _mp3_frame(audio: bytes, i: int) -> tuple[int, tuple[int, int]] | None:
    """(length, (MPEG version, sample rate)) of the Layer III frame that starts at i, or None
    if there is no valid header there or the frame is cut off."""
    header = audio[i : i + 4]
    if len(header) < 4 or header[0] != 0xFF or header[1] & 0xE6 != 0xE2:
        return None  # no frame sync, or not Layer III
    version, rate_index, bitrate_index = (header[1] >> 3) & 3, (header[2] >> 2) & 3, header[2] >> 4
    if version == 1 or rate_index == 3 or bitrate_index in (0, 15):
        return None
    rate = _MP3_RATES[version][rate_index]
    kbps = _MP3_BITRATES[1 if version == 3 else 2][bitrate_index]
    length = (144 if version == 3 else 72) * kbps * 1000 // rate + ((header[2] >> 1) & 1)
    if i + length > len(audio):
        return None
    return length, (version, rate)


def clean_mp3(audio: bytes) -> tuple[bytes, int]:
    """The complete MP3 frames of `audio` only, joined, and how many bytes were left out.

    Walks the frame headers from the start (after an ID3 tag). Where the bytes are not a
    valid frame (junk in the middle, a cut-off frame, data a phone app appended), it skips to
    the next real frame sync. A frame is of the stream's MPEG version and sample rate; one
    found after a skip (or the first) must also be followed by another such frame or end the
    data, so a stray 0xFF in a tag or in junk is not taken for audio. In memory only: files on
    disk are never changed. Raises ValueError if there is no valid frame at all."""
    kept: list[bytes] = []
    stream = None
    synced = False  # i is where the last kept frame ended
    i = _id3_end(audio)
    while i < len(audio):
        frame = _mp3_frame(audio, i)
        if frame is not None and stream is not None and frame[1] != stream:
            frame = None  # another stream's header: junk
        if frame is not None and not synced:
            after = i + frame[0]
            follow = _mp3_frame(audio, after)
            if after != len(audio) and (follow is None or follow[1] != frame[1]):
                frame = None  # a lone sync: not a frame
        if frame is None:
            synced = False
            found = audio.find(b"\xff", i + 1)
            i = len(audio) if found < 0 else found
            continue
        stream, synced = frame[1], True
        kept.append(audio[i : i + frame[0]])
        i += frame[0]
    if not kept:
        raise ValueError("no valid MP3 frames: re-export or convert the recording")
    data = b"".join(kept)
    return data, len(audio) - len(data)


def mp3_seconds(audio: bytes) -> float | None:
    """Layer III only. The Xing/Info frame count when present (VBR and LAME CBR), else the
    first frame's bitrate over the file size (CBR)."""
    start = _id3_end(audio)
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

_STATUS = re.compile(r"(?<![\d.])([45]\d\d)(?![\d.])")


def short_error(exc: Exception) -> str:
    """The error class and HTTP status, e.g. "LLMError 429 rate limited", for results.md.
    The full text (which can be long) is printed to the terminal only."""
    found = _STATUS.search(str(exc))
    if found is None:
        return type(exc).__name__
    status = int(found.group(1))
    label = STATUS_LABELS.get(status)
    return f"{type(exc).__name__} {status}" + (f" {label}" if label else "")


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
    content_type = row.content_type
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


@dataclass(frozen=True)
class Group:
    """The outcomes of one speaker or noise level in one mode."""

    name: str
    mode: str
    counts: Counter


def group_counts(results: Sequence[Result], by: str) -> list[Group]:
    """Counts per (speaker or noise, mode), in SPEAKERS / NOISE then MODES order; a group with
    no results is left out. `by` is "speaker" or "noise"."""
    order = SPEAKERS if by == "speaker" else NOISE
    groups = []
    for name in order:
        for mode, _ in MODES:
            these = [r for r in results if getattr(r.row, by) == name and r.mode == mode]
            if these:
                groups.append(Group(name, mode, Counter(r.outcome for r in these)))
    return groups


def quiet_vs_noisy(
    results: Sequence[Result], speaker: str = "S1"
) -> list[tuple[str, Counter | None, Counter | None]]:
    """(mode, quiet counts, noisy counts) for one speaker; None where there are no rows.
    Empty if the speaker has no results at all."""
    mine = [r for r in results if r.row.speaker == speaker]
    if not mine:
        return []
    table = []
    for mode, _ in MODES:
        sides = []
        for noise in NOISE:
            these = [r for r in mine if r.mode == mode and r.row.noise == noise]
            sides.append(Counter(r.outcome for r in these) if these else None)
        table.append((mode, *sides))
    return table


def wrong_headline(results: Sequence[Result]) -> str:
    """The headline number: WRONG answers, of the scored ones (ERROR is not scored)."""
    wrong = sum(1 for r in results if r.outcome == "WRONG")
    scored = sum(1 for r in results if r.outcome != "ERROR")
    per_mode = ", ".join(
        f"{mode} {sum(1 for r in results if r.mode == mode and r.outcome == 'WRONG')}"
        for mode, _ in MODES
    )
    return f"WRONG: {wrong} of {scored} scored answers ({per_mode})."


def _counts(counts: Counter | None) -> str:
    return "-" if counts is None else " / ".join(str(counts[o]) for o in OUTCOMES)


def group_line(g: Group) -> str:
    return f"{g.name} {g.mode}: " + " / ".join(f"{g.counts[o]} {o.lower()}" for o in OUTCOMES)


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
        f"**{wrong_headline(results)}**",
        "",
        "PASS: the expected value was accepted. SAFE: the answer was rejected (asked again).",
        "WRONG: a different value was accepted (the dangerous case). ERROR: a call failed.",
        f"STT cost at Rs {STT_RS_PER_MINUTE} per minute of audio (Sarvam pricing page,"
        f" {SARVAM_STT.checked}).",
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
    for by, title in (("speaker", "Speaker"), ("noise", "Noise")):
        lines += [
            "",
            f"## By {by}",
            "",
            f"| {title} | Mode | Pass | Safe | Wrong | Error |",
            "|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {g.name} | {g.mode} | {g.counts['PASS']} | {g.counts['SAFE']} |"
            f" {g.counts['WRONG']} | {g.counts['ERROR']} |"
            for g in group_counts(results, by)
        ]
    side_by_side = quiet_vs_noisy(results)
    if side_by_side:
        sizes = [
            len({r.row.file for r in results if r.row.speaker == "S1" and r.row.noise == n})
            for n in NOISE
        ]
        lines += [
            "",
            "## S1 quiet vs S1 noisy",
            "",
            f"Pass / safe / wrong / error, over {sizes[0]} quiet and {sizes[1]} noisy recordings.",
            "",
            "| Mode | S1 quiet | S1 noisy |",
            "|---|---|---|",
        ]
        lines += [
            f"| {mode} | {_counts(quiet)} | {_counts(noisy)} |"
            for mode, quiet, noisy in side_by_side
        ]
    lines += [
        "",
        "## Rows",
        "",
        "| File | Speaker | Noise | Mode | Fact | Expected | Transcript | Got | Outcome | STT ms"
        " | LLM ms |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        got = show(r.value) if r.value is not None else f"rejected: {r.reason}"
        if r.outcome == "ERROR":
            got = f"error: {r.error or r.reason}"  # short: the full text went to the terminal
        lines.append(
            f"| {_cell(r.row.file)} | {r.row.speaker} | {r.row.noise} | {r.mode} | {r.row.fact} |"
            f" {r.row.expected_text} |"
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
        if row.content_type == "audio/mpeg":  # frames only: sent, and measured for the cost
            audio, dropped = clean_mp3(audio)
            if dropped:
                say(f"      {row.file}: {dropped} bytes that are not MP3 frames left out")
        seconds = audio_seconds(audio, row.content_type)
        for result in evaluate_row(row, audio, seconds, stt, llm, journey, messages):
            results.append(result)
            say(result_line(result))
        del audio  # nothing of the recording is kept
    summaries = [summarise(results, mode) for mode, _ in MODES]
    say("")
    for s in summaries:
        say(summary_line(s))
    for by in ("speaker", "noise"):
        for g in group_counts(results, by):
            say(group_line(g))
    say(wrong_headline(results))
    return results, summaries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, default=EVAL_DIR / "manifest.csv")
    parser.add_argument("--folders", type=Path, default=EVAL_DIR / "folders.csv")
    parser.add_argument("--audio", type=Path, default=EVAL_DIR / "audio")
    parser.add_argument("--out", type=Path, default=EVAL_DIR / "results.md")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    journey = load_journey(PACK)
    messages = load_messages(PACK, journey)
    skipped: list[str] = []
    try:
        folders = load_folders(args.folders)
        rows = load_manifest(args.manifest, journey, args.audio, folders, skipped)
    except ManifestError as exc:
        print(f"Cannot start: the manifest or folders have problems:\n{exc}", file=sys.stderr)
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
    used = [f for f in folders if f.name not in skipped]
    header += " Folders: " + "; ".join(
        f"{f.name} = {f.speaker} {f.noise}" + (f" ({f.note})" if f.note else "") for f in used
    )
    header += "." + (f" Skipped (no such folder): {', '.join(skipped)}." if skipped else "")
    print(f"Speech eval: {header}\n")
    results, summaries = run(rows, args.audio, stt, llm, journey, messages)
    args.out.write_text(markdown(results, summaries, header), encoding="utf-8")
    print(f"\nWrote {args.out}")
    return 1 if any(r.outcome == "WRONG" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
