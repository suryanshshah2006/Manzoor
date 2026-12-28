"""LIVE cost and latency of one full case. Real, billed calls: run it by hand only.

    python tools/cost_case.py
    python tools/cost_case.py --out eval/cost/results.md

One synthetic Ramesh case through the real app code: the FastAPI routes run in this process
(no server is started) with the real providers from .env (LLM_PROVIDER=gemini, LLM_API_KEY,
SARVAM_API_KEY, the models), every call priced by manzoor_api/pricing.py:

1. start                 a session in hi
2. speak first question  text-to-speech of the first question
3. typed answer 1        "papa ka ghar hai, wahi dukaan hai"
4. typed answer 2        "nahi" -> the decision
5. speak result summary  text-to-speech of the result summary
6. voice answer         eval/speech/audio/04.m4a (the user's own recording of "papa ka ghar
                         hai, wahi dukaan hai"; --voice for another .m4a) on a second
                         session's first question: speech-to-text (hi, translit, as the upload
                         route sends it), then the heard text through the answer route, the
                         code the upload route runs after STT. The upload route itself takes
                         WAV, WebM, OGG or MP3, not .m4a. If the file is missing: the step 2
                         audio (the spoken first question, as tools/speech_smoke.py makes it),
                         cut or padded with silence to 5 s, through the upload route; the
                         report says so. Either way it does not change the case.
7. notice 06             the synthetic REG-03 notice fixture 06, read and checked

Gemini calls are paced 4.5 s apart for the free tier (manzoor_agents.llm.PacedLLM); latency is
each call's own time, so the pacing waits are not in it. Prints a table (step, calls, tokens /
seconds / characters, cost, latency) and the totals per case with "cases per Rs 100", and
writes the same to eval/cost/results.md. Rupee totals need USD_INR in .env (Gemini is priced
in US dollars); without it the LLM cost is shown in USD only and the script says so.

Exit code 0 if the case ran to the end, 1 if a step failed (the table so far is still
printed and written), 2 if it cannot start.
"""

from __future__ import annotations

import argparse
import io
import sys
import wave
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from pydantic import ValidationError

from manzoor_agents.llm import GeminiProvider, LLMCall, LLMError, LLMProvider, PacedLLM
from manzoor_api import web
from manzoor_api.main import app
from manzoor_api.pricing import PRICES, Pricing
from manzoor_api.sessions import SessionStore
from manzoor_api.settings import Settings
from manzoor_api.speech_cache import AudioCache
from manzoor_speech import STT_OPTIONS, SarvamSTT, SarvamTTS, SpeechCall, SpeechError
from manzoor_speech.mp4 import m4a_seconds

ROOT = Path(__file__).resolve().parents[1]
NOTICE = ROOT / "tests" / "fixtures" / "notices" / "06_ramesh_three_demands.txt"
OUT = ROOT / "eval" / "cost" / "results.md"
LANG = "hi"
ANSWERS = ("papa ka ghar hai, wahi dukaan hai", "nahi")
VOICE_FILE = ROOT / "eval" / "speech" / "audio" / "04.m4a"
VOICE_SECONDS = 5.0  # the fallback voice answer's length
RUPEES = 100  # "cases per Rs 100"


# ---- one step's calls ----------------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    """The calls one step made (every attempt, retries included)."""

    name: str
    llm: tuple[LLMCall, ...] = ()
    speech: tuple[SpeechCall, ...] = ()

    @property
    def calls(self) -> int:
        return len(self.llm) + len(self.speech)

    @property
    def input_tokens(self) -> int:
        return sum(c.input_tokens or 0 for c in self.llm)

    @property
    def output_tokens(self) -> int:
        return sum(c.output_tokens or 0 for c in self.llm)

    @property
    def thinking_tokens(self) -> int:
        return sum(c.thinking_tokens or 0 for c in self.llm)

    @property
    def audio_seconds(self) -> float:
        return sum(c.audio_seconds or 0.0 for c in self.speech if c.kind == "stt")

    @property
    def characters(self) -> int:
        return sum(c.characters or 0 for c in self.speech if c.kind == "tts")

    @property
    def llm_usd(self) -> float:
        return sum(c.cost_usd or 0.0 for c in self.llm)

    @property
    def speech_inr(self) -> float:
        return sum(c.cost_inr or 0.0 for c in self.speech)

    @property
    def unpriced(self) -> int:
        """Calls with no cost: failed attempts (no usage), or a model with no price."""
        return sum(c.cost_usd is None for c in self.llm) + sum(
            c.cost_inr is None for c in self.speech
        )

    @property
    def latency_ms(self) -> float:
        return sum(c.latency_ms for c in (*self.llm, *self.speech))

    def cost_inr(self, usd_inr: float | None) -> float | None:
        """Everything in rupees, or None if there is an LLM cost and no exchange rate."""
        if usd_inr is None:
            return None if self.llm_usd else self.speech_inr
        return self.llm_usd * usd_inr + self.speech_inr

    def usage(self) -> str:
        parts = []
        if self.llm:
            parts.append(
                f"{self.input_tokens:,} in / {self.output_tokens:,} out /"
                f" {self.thinking_tokens:,} thinking tokens"
            )
        if self.audio_seconds:
            parts.append(f"{self.audio_seconds:.1f} s audio")
        if self.characters:
            parts.append(f"{self.characters:,} characters")
        return "; ".join(parts) or "-"


def total(steps: Sequence[Step]) -> Step:
    return Step(
        "Total per case",
        tuple(c for s in steps for c in s.llm),
        tuple(c for s in steps for c in s.speech),
    )


def cases_per(rupees: float, case_inr: float | None) -> float | None:
    return rupees / case_inr if case_inr else None


# ---- report --------------------------------------------------------------------------------

COLUMNS = ("Step", "Calls", "Tokens / seconds / characters", "LLM $", "Cost Rs", "Latency ms")


def row(step: Step, usd_inr: float | None) -> tuple[str, ...]:
    inr = step.cost_inr(usd_inr)
    return (
        step.name,
        str(step.calls),
        step.usage(),
        f"{step.llm_usd:.6f}" if step.llm else "-",
        "-" if inr is None else f"{inr:.4f}",
        f"{step.latency_ms:.0f}",
    )


def notes(steps: Sequence[Step], usd_inr: float | None) -> list[str]:
    case = total(steps)
    lines = []
    if usd_inr is None:
        lines.append(
            f"USD_INR is not set in .env: LLM cost in USD only (${case.llm_usd:.6f}), speech"
            f" Rs {case.speech_inr:.4f}; no rupee total and no cases per Rs {RUPEES}."
        )
    else:
        inr = case.cost_inr(usd_inr)
        per = cases_per(RUPEES, inr)
        lines.append(f"Total per case: Rs {inr:.4f} (USD_INR {usd_inr:g}).")
        lines.append(
            f"Cases per Rs {RUPEES}: {per:,.0f}." if per else f"Cases per Rs {RUPEES}: - (no cost)."
        )
    lines.append(f"Latency per case (calls only, no pacing waits): {case.latency_ms:,.0f} ms.")
    if case.unpriced:
        lines.append(
            f"{case.unpriced} call(s) not priced: failed attempts (no usage counts), or a model"
            " with no price in manzoor_api/pricing.py."
        )
    return lines


def table(steps: Sequence[Step], usd_inr: float | None) -> str:
    rows = [COLUMNS, *(row(s, usd_inr) for s in (*steps, total(steps)))]
    widths = [max(len(r[i]) for r in rows) for i in range(len(COLUMNS))]
    return "\n".join(
        "  ".join(cell.ljust(w) for cell, w in zip(r, widths, strict=True)) for r in rows
    )


def markdown(steps: Sequence[Step], usd_inr: float | None, header: str, stopped: str | None) -> str:
    lines = ["# Cost and latency per case", "", header, ""]
    if stopped:
        lines += [f"**Stopped early:** {stopped}", ""]
    lines += [
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "---|" * len(COLUMNS),
    ]
    for s in steps:
        lines.append("| " + " | ".join(row(s, usd_inr)) + " |")
    lines.append("| " + " | ".join(f"**{cell}**" for cell in row(total(steps), usd_inr)) + " |")
    lines += ["", *notes(steps, usd_inr), "", "Prices:", ""]
    lines += [f"- {price.describe()}" for price in PRICES]
    lines += [
        "",
        "Thinking tokens are billed as output tokens. STT is assumed billed per second of audio.",
        "Latency is the sum of each call's own time: pacing waits for the free tier are not in it.",
    ]
    return "\n".join(lines) + "\n"


# ---- the case ------------------------------------------------------------------------------


def fit_wav(audio: bytes, seconds: float) -> bytes:
    """The same WAV, cut or padded with silence to exactly seconds."""
    with wave.open(io.BytesIO(audio), "rb") as reader:
        params = reader.getparams()
        frames = reader.readframes(reader.getnframes())
    want = round(seconds * params.framerate) * params.nchannels * params.sampwidth
    silence = b"\x80" if params.sampwidth == 1 else b"\x00"  # 8-bit WAV is unsigned
    frames = frames[:want]
    frames += silence * (want - len(frames))
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setparams(params)
        writer.writeframes(frames)
    return out.getvalue()


@dataclass(frozen=True)
class Recording:
    """The voice answer: an .m4a recording and its length (None if it cannot be read)."""

    name: str
    audio: bytes
    seconds: float | None


def load_recording(path: Path) -> Recording | None:
    """The recording, or None if the file is missing (the fallback is used then)."""
    if not path.is_file():
        return None
    audio = path.read_bytes()
    return Recording(path.name, audio, m4a_seconds(audio))


def voice_note(recording: Recording | None, path: Path) -> str:
    """What the voice step sends, for the report."""
    if recording is None:
        return (
            f"Voice answer: {_shown(path)} not found, so the spoken first question (cut or"
            f" padded to {VOICE_SECONDS:g} s) was used instead, through the upload route."
        )
    length = "length unknown" if recording.seconds is None else f"{recording.seconds:.1f} s"
    return (
        f"Voice answer: {_shown(path)} (own recording, {length}): speech-to-text as the upload"
        " route sends it, then the heard text through the answer route (the upload route"
        " takes WAV, WebM, OGG or MP3, not .m4a)."
    )


def _shown(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


class Failed(Exception):
    """A step did not give what the case needs; the message says which and why."""


class Case:
    """Runs steps against the app and keeps what each one called."""

    def __init__(self, client: TestClient, llm: LLMProvider, stt: Any, tts: Any) -> None:
        self.client, self.llm, self.stt, self.speech = client, llm, stt, (stt, tts)
        self.steps: list[Step] = []

    def step(self, name: str, action: Callable[[], Any]) -> Any:
        llm_at = len(self.llm.calls)  # type: ignore[attr-defined]
        speech_at = [len(p.calls) for p in self.speech]
        try:
            return action()
        finally:
            self.steps.append(
                Step(
                    name,
                    tuple(self.llm.calls[llm_at:]),  # type: ignore[attr-defined]
                    tuple(
                        c
                        for p, at in zip(self.speech, speech_at, strict=True)
                        for c in p.calls[at:]
                    ),
                )
            )

    def post(self, path: str, expect: tuple[str, ...] | None = None, **kwargs: Any) -> Any:
        """POST to the API; the JSON body (or the bytes, with expect None). Raises Failed."""
        response = self.client.post(f"/api{path}", **kwargs)
        if response.status_code != 200:
            raise Failed(f"HTTP {response.status_code}: {response.json().get('detail')}")
        if expect is None:
            return response.content
        data = response.json()
        if data.get("type") not in expect:
            raise Failed(f"expected {' or '.join(expect)}, got {data.get('type')}")
        return data


def run(case: Case, notice: str, recording: Recording | None = None) -> str | None:
    """All the steps; None if the case ran to the end, else why it stopped."""
    try:
        session = case.step(
            "start", lambda: case.post("/session", ("question",), json={"lang": LANG})
        )["session_id"]
        speak = f"/session/{session}/speak"
        audio = case.step(
            "speak first question", lambda: case.post(speak, json={"what": "question"})
        )
        answer = f"/session/{session}/answer"
        case.step(
            "typed answer 1", lambda: case.post(answer, ("question",), json={"text": ANSWERS[0]})
        )
        case.step(
            "typed answer 2", lambda: case.post(answer, ("decision",), json={"text": ANSWERS[1]})
        )
        case.step("speak result summary", lambda: case.post(speak, json={"what": "result_summary"}))
        read_or_asked_again = ("question", "escalation")  # either way, priced

        def recorded_answer(recording: Recording) -> Any:
            other = case.post("/session", ("question",), json={"lang": LANG})["session_id"]
            try:
                heard = case.stt.transcribe(
                    recording.audio, "audio/mp4", *STT_OPTIONS[LANG], recording.seconds
                )
            except SpeechError as exc:
                raise Failed(f"speech-to-text failed: {exc}") from None
            return case.post(f"/session/{other}/answer", read_or_asked_again, json={"text": heard})

        def fallback_answer() -> Any:
            voice = fit_wav(audio, VOICE_SECONDS)
            other = case.post("/session", ("question",), json={"lang": LANG})["session_id"]
            return case.post(
                f"/session/{other}/voice-answer",
                read_or_asked_again,
                files={"audio": ("answer.wav", voice, "audio/wav")},
                data={"duration_s": str(VOICE_SECONDS)},
            )

        if recording is None:
            case.step(f"voice answer (fallback, {VOICE_SECONDS:g} s)", fallback_answer)
        else:
            length = "" if recording.seconds is None else f", {recording.seconds:.1f} s"
            case.step(
                f"voice answer ({recording.name}{length})", lambda: recorded_answer(recording)
            )
        case.step(
            "notice 06",
            lambda: case.post(f"/session/{session}/notice", ("notice",), json={"text": notice}),
        )
    except Failed as exc:
        return f"{case.steps[-1].name}: {exc}"
    return None


def measure(
    llm: LLMProvider, stt: Any, tts: Any, notice: str, recording: Recording | None = None
) -> tuple[list[Step], str | None]:
    """Run the case on the app with these providers, one fresh session store and one fresh
    audio cache (so text-to-speech is really called) for the whole run."""
    store, cache = SessionStore(), AudioCache()
    overrides = {
        web.get_llm: lambda: llm,
        web.get_stt: lambda: stt,
        web.get_tts: lambda: tts,
        web.get_store: lambda: store,
        web.get_audio_cache: lambda: cache,
    }
    app.dependency_overrides.update(overrides)
    try:
        case = Case(TestClient(app), llm, stt, tts)
        stopped = run(case, notice, recording)
    finally:
        for dependency in overrides:
            app.dependency_overrides.pop(dependency, None)
    return case.steps, stopped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--voice", type=Path, default=VOICE_FILE, help="an .m4a voice answer")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        settings = Settings()
    except ValidationError as exc:
        print(f"Cannot start: fix the settings in .env ({exc.error_count()} error(s))")
        return 2
    if settings.llm_provider != "gemini":
        print("LLM_PROVIDER is not 'gemini': this tool makes live calls. Set it in .env.")
        return 2
    pricing = Pricing(settings.usd_inr)
    try:
        llm = PacedLLM(
            lambda pause: GeminiProvider(
                settings.llm_api_key,
                settings.llm_model,
                thinking_level=settings.llm_thinking_level,
                sleep=pause,
                price=pricing.llm,
            )
        )
        stt = SarvamSTT(settings.sarvam_api_key, settings.sarvam_stt_model, price=pricing.speech)
        tts = SarvamTTS(
            settings.sarvam_api_key,
            settings.sarvam_tts_model,
            settings.sarvam_tts_speaker,
            price=pricing.speech,
        )
    except (LLMError, SpeechError) as exc:
        print(f"Cannot start: {exc}")
        return 2
    header = (
        f"One synthetic Ramesh case ({LANG}): LLM {settings.llm_model} (thinking"
        f" {settings.llm_thinking_level}), STT {settings.sarvam_stt_model}, TTS"
        f" {settings.sarvam_tts_model}. Typed answers: "
        + ", ".join(f'"{a}"' for a in ANSWERS)
        + "; one voice answer; notice fixture 06."
    )
    recording = load_recording(args.voice)
    header += "\n\n" + voice_note(recording, args.voice)
    print(f"Cost case: {header}\n")
    steps, stopped = measure(llm, stt, tts, NOTICE.read_text(encoding="utf-8"), recording)
    print(table(steps, settings.usd_inr))
    print()
    if stopped:
        print(f"Stopped early: {stopped}")
    for line in notes(steps, settings.usd_inr):
        print(line)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(markdown(steps, settings.usd_inr, header, stopped), encoding="utf-8")
    print(f"\nWrote {args.out}")
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
