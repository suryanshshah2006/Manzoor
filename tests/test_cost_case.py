"""tools/cost_case.py offline: the arithmetic and the whole case on fakes. No network, no
real .env, no pacing waits."""

import importlib.util
import io
import socket
import struct
import sys
import wave
from pathlib import Path

import pytest

from manzoor_agents.llm import FakeProvider, LLMCall, LLMError
from manzoor_agents.llm import paced as paced_module
from manzoor_api.main import app
from manzoor_speech import FakeSTT, FakeTTS, SpeechCall, SpeechError, silent_wav, wav_seconds

TOOL = Path(__file__).resolve().parents[1] / "tools" / "cost_case.py"
SPOUSE = "owned_by_spouse_or_relative_or_other"
PREMISES = {"value": SPOUSE, "evidence": "papa ka ghar hai", "status": "clear"}
NO_SEZ = {"value": False, "evidence": "nahi", "status": "clear"}
UNCLEAR = {"value": None, "evidence": "", "status": "unclear"}
DEMANDS_06 = {
    "demands": [
        {
            "quote": "Please upload a copy of the rent agreement for the premises.",
            "kind": "document",
            "requirement": "rent_or_lease_agreement",
        },
        {
            "quote": "The electricity bill uploaded is not legible. Upload a clear copy.",
            "kind": "ground_a_illegible",
            "requirement": None,
        },
        {
            "quote": "Upload a photograph of the shop with the signboard visible.",
            "kind": "document",
            "requirement": "unlisted",
        },
    ]
}
NAMES = [
    "start",
    "speak first question",
    "typed answer 1",
    "typed answer 2",
    "speak result summary",
    "voice answer (fallback, 5 s)",
    "notice 06",
]


@pytest.fixture(scope="module")
def cc():
    spec = importlib.util.spec_from_file_location("cost_case", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["cost_case"] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    yield module
    del sys.modules["cost_case"]


LOOPBACK = ("127.0.0.1", "::1", "localhost")


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Loopback only: TestClient's event loop on Windows uses a loopback socket pair."""
    real_connect = socket.socket.connect

    def connect(sock, address):
        if not (isinstance(address, tuple) and address[0] in LOOPBACK):
            raise AssertionError("tests must not touch the network")
        return real_connect(sock, address)

    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "create_connection", refuse)


def fakes(*extra):
    """Providers scripted for the whole case: both typed answers, the voice answer read as
    unclear (it is the spoken question), and the notice."""
    llm = FakeProvider([PREMISES, NO_SEZ, UNCLEAR, DEMANDS_06, *extra])
    return llm, FakeSTT(["aapki dukaan kiski hai"]), FakeTTS()


# ---- arithmetic ----------------------------------------------------------------------------


def gemini(input_tokens, output, thinking, usd, inr=None) -> LLMCall:
    return LLMCall(
        "gemini",
        "gemini-3.5-flash-lite",
        800.0,
        input_tokens=input_tokens,
        output_tokens=output,
        thinking_tokens=thinking,
        cost_usd=usd,
        cost_inr=inr,
    )


STT = SpeechCall("sarvam", "saaras:v4", "stt", 300.0, audio_seconds=5.0, cost_inr=0.0408)
TTS = SpeechCall("sarvam", "bulbul:v4-flash", "tts", 450.0, characters=120, cost_inr=0.24)
FAILED = LLMCall("gemini", "gemini-3.5-flash-lite", 50.0, attempt=1)  # a 429: no usage


def test_a_step_adds_up_its_calls(cc) -> None:
    step = cc.Step(
        "voice", (gemini(1_000, 20, 100, 0.00055), FAILED, gemini(500, None, None, 0.0002)), (STT,)
    )
    assert step.calls == 4
    assert (step.input_tokens, step.output_tokens, step.thinking_tokens) == (1_500, 20, 100)
    assert step.audio_seconds == 5.0 and step.characters == 0
    assert step.llm_usd == pytest.approx(0.00075) and step.speech_inr == pytest.approx(0.0408)
    assert step.unpriced == 1  # the failed attempt
    assert step.latency_ms == pytest.approx(800 + 50 + 800 + 300)  # no pacing in it
    assert step.cost_inr(85.0) == pytest.approx(0.00075 * 85 + 0.0408)
    assert step.cost_inr(None) is None  # an LLM cost and no rate
    assert step.usage() == "1,500 in / 20 out / 100 thinking tokens; 5.0 s audio"


def test_speech_only_steps_have_a_rupee_cost_without_a_rate(cc) -> None:
    step = cc.Step("speak", (), (TTS,))
    assert step.cost_inr(None) == pytest.approx(0.24) and step.usage() == "120 characters"
    assert cc.Step("start").usage() == "-" and cc.Step("start").cost_inr(None) == 0
    unpriced = SpeechCall("fake", "fake", "stt", 1.0, audio_seconds=1.0)
    assert cc.Step("x", (), (unpriced,)).unpriced == 1


def test_totals_and_cases_per_100(cc) -> None:
    steps = [cc.Step("a", (gemini(1_000, 10, 90, 0.0005),)), cc.Step("b", (), (STT, TTS))]
    case = cc.total(steps)
    assert case.name == "Total per case" and case.calls == 3
    assert case.cost_inr(80.0) == pytest.approx(0.0005 * 80 + 0.0408 + 0.24)
    assert cc.cases_per(100, 0.25) == 400
    assert cc.cases_per(100, None) is None and cc.cases_per(100, 0.0) is None


def test_notes_with_a_rate(cc) -> None:
    steps = [cc.Step("a", (gemini(1_000, 10, 90, 0.0005), FAILED)), cc.Step("b", (), (TTS,))]
    lines = cc.notes(steps, 80.0)
    assert lines[0] == "Total per case: Rs 0.2800 (USD_INR 80)."
    assert lines[1] == "Cases per Rs 100: 357."
    assert lines[2] == "Latency per case (calls only, no pacing waits): 1,300 ms."
    assert lines[3].startswith("1 call(s) not priced: failed attempts")


def test_notes_without_a_rate_say_usd_only(cc) -> None:
    lines = cc.notes([cc.Step("a", (gemini(1_000, 10, 90, 0.0005),), (TTS,))], None)
    assert lines[0] == (
        "USD_INR is not set in .env: LLM cost in USD only ($0.000500), speech Rs 0.2400;"
        " no rupee total and no cases per Rs 100."
    )
    assert len(lines) == 2  # everything priced: no "not priced" line


def test_notes_with_nothing_billed(cc) -> None:
    assert cc.notes([cc.Step("start")], 85.0)[1] == "Cases per Rs 100: - (no cost)."


def test_table_and_markdown(cc) -> None:
    steps = [cc.Step("typed answer 1", (gemini(1_000, 10, 90, 0.0005),)), cc.Step("start")]
    text = cc.table(steps, 80.0)
    lines = text.splitlines()
    assert lines[0].split("  ")[0] == "Step" and len(lines) == 4  # header, 2 steps, total
    assert "0.000500" in lines[1] and "0.0400" in lines[1] and "800" in lines[1]
    assert lines[3].startswith("Total per case")
    no_rate = cc.table(steps, None).splitlines()[1]
    assert " - " in no_rate  # no rupee figure for an LLM step without a rate
    md = cc.markdown(steps, 80.0, "Header line.", None)
    assert md.startswith("# Cost and latency per case\n\nHeader line.\n\n| Step | Calls |")
    assert "| typed answer 1 | 1 | 1,000 in / 10 out / 90 thinking tokens | 0.000500 |" in md
    assert "| **Total per case** | **1** |" in md and "Stopped early" not in md
    assert "Cases per Rs 100: 2,500." in md
    assert "- gemini-3.5-flash-lite: $2.50 per 1M output tokens (thinking included)" in md
    assert "- saaras:v4: Rs 0.49 per minute of audio (https://sarvam.ai/api-pricing" in md
    stopped = cc.markdown(steps, None, "H", "notice 06: HTTP 503: down")
    assert "**Stopped early:** notice 06: HTTP 503: down" in stopped


def wav8(seconds: float, rate: int = 8000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(1)
        writer.setframerate(rate)
        writer.writeframes(b"\x80" * round(seconds * rate))
    return out.getvalue()


def test_fit_wav_cuts_or_pads_to_the_length(cc) -> None:
    assert wav_seconds(cc.fit_wav(silent_wav(1.0), 5.0)) == 5.0
    assert wav_seconds(cc.fit_wav(silent_wav(7.5, 8000), 5.0)) == 5.0
    padded = cc.fit_wav(wav8(1.0), 2.0)
    with wave.open(io.BytesIO(padded), "rb") as reader:
        assert reader.getsampwidth() == 1 and reader.getnframes() == 16_000
        assert set(reader.readframes(16_000)) == {0x80}  # 8-bit silence is 128


# ---- the whole case on fakes ---------------------------------------------------------------


def test_the_whole_case_runs_every_step_on_the_real_routes(cc) -> None:
    llm, stt, tts = fakes()
    steps, stopped = cc.measure(llm, stt, tts, cc.NOTICE.read_text(encoding="utf-8"))
    assert stopped is None
    assert [s.name for s in steps] == NAMES
    assert [(len(s.llm), len(s.speech)) for s in steps] == [
        (0, 0),
        (0, 1),
        (1, 0),
        (1, 0),
        (0, 1),
        (1, 1),
        (1, 0),
    ]
    assert [
        r.user_message.count(answer) for r, answer in zip(llm.requests[:2], cc.ANSWERS, strict=True)
    ] == [1, 1]
    assert stt.requests[0].audio_seconds == 5.0  # the step 2 audio, fitted to 5 s
    assert stt.requests[0].content_type == "audio/wav"
    first, summary = (r.text for r in tts.requests)  # the question, then the upload list
    assert first.count("\n") == 0 and summary.count("\n") == 3  # title and 3 documents
    assert tts.requests[0].language_code == "hi-IN"
    assert app.dependency_overrides == {}  # put back


def test_a_failed_step_stops_the_case_and_keeps_its_calls(cc) -> None:
    llm = FakeProvider([LLMError("Gemini call failed: ServerError: 503")])
    steps, stopped = cc.measure(llm, FakeSTT([]), FakeTTS(), "notice")
    assert stopped == "typed answer 1: expected question, got service_unavailable"
    assert [s.name for s in steps] == NAMES[:3] and steps[-1].calls == 1
    assert app.dependency_overrides == {}


def test_an_http_error_stops_the_case(cc) -> None:
    llm, stt, _ = fakes()
    tts = FakeTTS(SpeechError("Sarvam TTS call failed: HTTP 500"))
    steps, stopped = cc.measure(llm, stt, tts, "notice")
    assert stopped.startswith("speak first question: HTTP 503: ")
    assert steps[-1].name == "speak first question" and steps[-1].calls == 1


# ---- the voice answer from a recording -----------------------------------------------------


def m4a(seconds: float) -> bytes:
    """A minimal .m4a: moov with a version 0 movie header (timescale 1000)."""
    body = struct.pack(">B3sIIII", 0, b"\0\0\0", 0, 0, 1000, round(seconds * 1000))
    mvhd = struct.pack(">I4s", 8 + len(body), b"mvhd") + body
    return struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd


def test_the_recording_is_transcribed_then_answered_through_the_answer_route(cc) -> None:
    llm, _, tts = fakes()
    stt = FakeSTT(["papa ka ghar hai, wahi dukaan hai"])
    recording = cc.Recording("04.m4a", m4a(3.4), 3.4)
    steps, stopped = cc.measure(llm, stt, tts, cc.NOTICE.read_text(encoding="utf-8"), recording)
    assert stopped is None
    assert steps[5].name == "voice answer (04.m4a, 3.4 s)"
    assert (len(steps[5].llm), len(steps[5].speech)) == (1, 1)
    (request,) = stt.requests
    assert (request.content_type, request.language_code, request.mode) == (
        "audio/mp4",
        "hi-IN",
        "translit",
    )
    assert request.audio_seconds == 3.4 and request.audio_bytes == len(m4a(3.4))
    assert "papa ka ghar hai, wahi dukaan hai" in llm.requests[2].user_message  # what was heard


def test_a_recording_of_unknown_length_and_a_failed_transcription(cc) -> None:
    llm, _, tts = fakes()
    stt = FakeSTT([SpeechError("Sarvam STT call failed: HTTP 500")])
    recording = cc.Recording("odd.m4a", b"not an m4a", None)
    steps, stopped = cc.measure(llm, stt, tts, "notice", recording)
    assert (
        stopped == "voice answer (odd.m4a): speech-to-text failed: Sarvam STT call failed: HTTP 500"
    )
    assert steps[-1].calls == 1 and stt.requests[0].audio_seconds is None


def test_load_recording_and_the_report_note(cc, tmp_path) -> None:
    assert cc.load_recording(tmp_path / "04.m4a") is None
    missing = cc.voice_note(None, cc.VOICE_FILE)
    assert missing == (
        "Voice answer: eval/speech/audio/04.m4a not found, so the spoken first question (cut"
        " or padded to 5 s) was used instead, through the upload route."
    )
    (tmp_path / "04.m4a").write_bytes(m4a(4.25))
    recording = cc.load_recording(tmp_path / "04.m4a")
    assert (recording.name, recording.seconds) == ("04.m4a", 4.25)
    note = cc.voice_note(recording, tmp_path / "04.m4a")
    assert note.startswith(f"Voice answer: {tmp_path / '04.m4a'} (own recording, 4.2 s): ")
    assert "then the heard text through the answer route" in note
    (tmp_path / "x.m4a").write_bytes(b"not an m4a")
    odd = cc.load_recording(tmp_path / "x.m4a")
    assert odd.seconds is None and "(own recording, length unknown)" in cc.voice_note(odd, tmp_path)


# ---- main ----------------------------------------------------------------------------------


@pytest.fixture
def live_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # never the real .env
    for name in ("USD_INR", "LLM_MODEL", "LLM_THINKING_LEVEL", "SARVAM_TTS_SPEAKER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("SARVAM_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(paced_module, "LLM_GAP_S", 0.0)  # no real waits in a test
    return tmp_path


def use_fakes(cc, monkeypatch, llm, stt, tts) -> list:
    made = []
    monkeypatch.setattr(
        cc, "GeminiProvider", lambda key, model, **kwargs: made.append(kwargs) or llm
    )
    monkeypatch.setattr(cc, "SarvamSTT", lambda key, model, price: stt)
    monkeypatch.setattr(cc, "SarvamTTS", lambda key, model, speaker, price: tts)
    return made


def test_main_runs_the_case_and_writes_the_report(cc, live_env, monkeypatch, capsys) -> None:
    llm, stt, tts = fakes()
    made = use_fakes(cc, monkeypatch, llm, stt, tts)
    out = live_env / "cost" / "results.md"
    voice = ["--voice", str(live_env / "missing.m4a")]  # never the real recording
    assert cc.main(["--out", str(out), *voice]) == 0
    printed = capsys.readouterr().out
    assert "Cost case: One synthetic Ramesh case (hi): LLM gemini-3.5-flash-lite" in printed
    assert "USD_INR is not set in .env" in printed and f"Wrote {out}" in printed
    assert made[0]["sleep"].__self__.inner is llm  # the provider's retries are paced
    assert made[0]["price"].__self__.usd_inr is None
    report = out.read_text(encoding="utf-8")
    assert "| notice 06 | 1 |" in report and "test-not-a-real-key" not in printed + report
    assert "missing.m4a not found, so the spoken first question" in report
    assert "| voice answer (fallback, 5 s) | 2 |" in report
    monkeypatch.setenv("USD_INR", "85")
    (live_env / "04.m4a").write_bytes(m4a(3.0))
    llm, _, tts = fakes()
    use_fakes(cc, monkeypatch, llm, FakeSTT(["papa ka ghar hai"]), tts)
    assert cc.main(["--out", str(out), "--voice", str(live_env / "04.m4a")]) == 0
    printed = capsys.readouterr().out
    assert "Total per case: Rs 0.0000 (USD_INR 85)." in printed
    assert "(own recording, 3.0 s)" in printed
    assert "| voice answer (04.m4a, 3.0 s) | 2 |" in out.read_text(encoding="utf-8")


def test_main_exits_1_when_a_step_fails(cc, live_env, monkeypatch, capsys) -> None:
    use_fakes(cc, monkeypatch, FakeProvider([LLMError("down")]), FakeSTT([]), FakeTTS())
    out = live_env / "results.md"
    assert cc.main(["--out", str(out), "--voice", str(live_env / "none.m4a")]) == 1
    assert "Stopped early: typed answer 1:" in capsys.readouterr().out
    assert "**Stopped early:** typed answer 1:" in out.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("env", "says"),
    [
        ({"LLM_PROVIDER": "fake"}, "LLM_PROVIDER is not 'gemini'"),
        ({"SARVAM_API_KEY": ""}, "Cannot start: SARVAM_API_KEY is not set"),
        ({"LLM_API_KEY": ""}, "Cannot start: LLM_API_KEY is not set"),
        ({"USD_INR": "-3"}, "fix the settings in .env (1 error(s))"),
    ],
)
def test_main_refuses_to_start(cc, live_env, monkeypatch, capsys, env, says) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert cc.main(["--out", str(live_env / "r.md"), "--voice", str(live_env / "no.m4a")]) == 2
    assert says in capsys.readouterr().out
    assert not (live_env / "r.md").exists()
