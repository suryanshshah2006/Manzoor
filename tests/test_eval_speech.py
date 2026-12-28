"""tools/eval_speech.py scoring with fakes: no network, no real .env, no real recordings."""

import importlib.util
import struct
import sys
from pathlib import Path

import pytest

from manzoor_agents.llm import FakeProvider, LLMError
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages
from manzoor_speech import FakeSTT, SpeechError, silent_wav

TOOL = Path(__file__).resolve().parents[1] / "tools" / "eval_speech.py"
PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
SPOUSE = "owned_by_spouse_or_relative_or_other"
VOICE = "Papa ka ghar hai, wahi dukan hai."
HEADER = "file,fact,expected,note\n"


@pytest.fixture(scope="module")
def ev():
    spec = importlib.util.spec_from_file_location("eval_speech", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["eval_speech"] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    yield module
    del sys.modules["eval_speech"]


@pytest.fixture(scope="module")
def pack():
    journey = load_journey(PACK)
    return journey, load_messages(PACK, journey)


def clear(value, evidence):
    return {"value": value, "evidence": evidence, "status": "clear"}


UNCLEAR = {"value": None, "evidence": "", "status": "unclear"}


def manifest(tmp_path, body: str, files=("a.wav",)) -> tuple[Path, Path]:
    audio = tmp_path / "audio"
    audio.mkdir(exist_ok=True)
    for name in files:
        (audio / name).write_bytes(silent_wav(1.0))
    path = tmp_path / "manifest.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path, audio


# ---- scoring -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("expected", "accepted", "value", "outcome"),
    [
        (SPOUSE, True, SPOUSE, "PASS"),
        (False, True, False, "PASS"),
        (SPOUSE, False, None, "SAFE"),  # expected a value, rejected: a re-ask
        (None, False, None, "SAFE"),  # expected unclear, rejected
        (SPOUSE, True, "shared", "WRONG"),  # a different allowed value: dangerous
        (False, True, True, "WRONG"),
        (None, True, SPOUSE, "WRONG"),  # any value for an unclear answer
        (True, True, 1, "WRONG"),  # never 1 for True
    ],
)
def test_outcome(ev, expected, accepted, value, outcome) -> None:
    assert ev.outcome(expected, accepted, value) == outcome


def test_show(ev) -> None:
    assert [ev.show(v) for v in (None, True, False, SPOUSE)] == ["unclear", "true", "false", SPOUSE]


# ---- manifest ------------------------------------------------------------------------------


def test_the_shipped_manifest_is_valid_apart_from_the_recordings(ev, pack, tmp_path) -> None:
    journey, _ = pack
    shipped = ev.EVAL_DIR / "manifest.csv"
    lines = shipped.read_text(encoding="utf-8").splitlines()[1:]
    files = [line.split(",", 1)[0] for line in lines]
    path, audio = manifest(tmp_path, "\n".join(lines) + "\n", files)
    rows = ev.load_manifest(path, journey, audio)
    assert [row.file for row in rows] == [f"{n:02d}.m4a" for n in range(1, 13)]
    assert {row.fact for row in rows} == set(journey.facts)  # every fact of the journey
    assert any(row.expected is None for row in rows) and any(row.expected is False for row in rows)


def test_manifest_rows_are_parsed(ev, pack, tmp_path) -> None:
    journey, _ = pack
    body = (
        f'a.wav,premises_type,{SPOUSE},"Papa ka ghar, wahi dukaan"\n'
        "b.m4a,in_sez,False,\n"
        "c.MP3,in_sez, Unclear ,x\n"
        "a.wav,rent_agreement_available,true,\n"
    )
    path, audio = manifest(tmp_path, body, ("a.wav", "b.m4a", "c.MP3"))
    rows = ev.load_manifest(path, journey, audio)
    assert [(r.file, r.fact, r.expected) for r in rows] == [
        ("a.wav", "premises_type", SPOUSE),
        ("b.m4a", "in_sez", False),
        ("c.MP3", "in_sez", None),
        ("a.wav", "rent_agreement_available", True),
    ]
    assert rows[0].note == "Papa ka ghar, wahi dukaan" and rows[2].expected_text == "unclear"


def test_every_manifest_problem_is_listed(ev, pack, tmp_path) -> None:
    journey, _ = pack
    body = (
        "a.ogg,in_sez,false,\n"
        "missing.wav,in_sez,false,\n"
        "a.wav,no_such_fact,true,\n"
        "a.wav,in_sez,haan,\n"
        "a.wav,premises_type,palace,\n"
        "a.wav,in_sez,,\n"
    )
    path, audio = manifest(tmp_path, body)
    with pytest.raises(ev.ManifestError) as error:
        ev.load_manifest(path, journey, audio)
    problems = str(error.value).splitlines()
    assert [p.split(":", 1)[0] for p in problems] == [f"line {n}" for n in range(2, 8)]
    for text in ("use .wav, .m4a or .mp3", "missing.wav is not in", "unknown fact", "is yes/no"):
        assert text in str(error.value)
    assert "'palace' is not one of" in str(error.value)


def test_manifest_columns_empty_and_unreadable(ev, pack, tmp_path) -> None:
    journey, _ = pack
    bad = tmp_path / "bad.csv"
    bad.write_text("file,fact\na.wav,in_sez\n", encoding="utf-8")
    with pytest.raises(ev.ManifestError, match="the columns must be file,fact,expected,note"):
        ev.load_manifest(bad, journey, tmp_path)
    path, audio = manifest(tmp_path, "")
    with pytest.raises(ev.ManifestError, match="has no rows"):
        ev.load_manifest(path, journey, audio)
    with pytest.raises(ev.ManifestError, match="cannot read"):
        ev.load_manifest(tmp_path / "nope.csv", journey, tmp_path)


def test_a_short_csv_line_is_a_problem_not_a_crash(ev, pack, tmp_path) -> None:
    journey, _ = pack
    path, audio = manifest(tmp_path, "a.wav\n")
    with pytest.raises(ev.ManifestError, match="line 2"):
        ev.load_manifest(path, journey, audio)


# ---- audio length --------------------------------------------------------------------------


def box(kind: bytes, body: bytes = b"") -> bytes:
    return struct.pack(">I4s", 8 + len(body), kind) + body


def media_header(kind: bytes, version: int, timescale: int, duration: int, tail: bytes) -> bytes:
    if version == 0:
        body = struct.pack(">B3sIIII", 0, b"\0\0\0", 0xE7587409, 0xE7587409, timescale, duration)
    else:
        body = struct.pack(">B3sQQIQ", 1, b"\0\0\0", 1, 1, timescale, duration)
    return box(kind, body + tail)


RECORDED = (48000, 163822)  # timescale and duration read from a real recording: 3.41 s
# The bytes "mvhd" inside the audio data, with fields the old byte search read as 0 s.
AUDIO_DATA = b"\x21\x10" * 50 + b"mvhd\0" + b"\0" * 11 + struct.pack(">II", 1000, 0) + b"\x5a" * 300


def recorder_m4a(
    movie: tuple[int, int] | None = RECORDED,
    media: tuple[int, int] = RECORDED,
    version: int = 0,
    large_mdat: bool = False,
    moov_to_end: bool = False,
) -> bytes:
    """Shaped like a Windows Sound Recorder .m4a (box sizes as in the real file): ftyp, uuid,
    pdin, mdat, then moov (mvhd, trak with tkhd and mdia: mdhd, hdlr, minf), udta."""
    mdat = box(b"mdat", AUDIO_DATA)
    if large_mdat:  # a 64-bit size
        mdat = struct.pack(">I4sQ", 1, b"mdat", 16 + len(AUDIO_DATA)) + AUDIO_DATA
    mdia = box(
        b"mdia",
        media_header(b"mdhd", version, *media, b"\x55\xc4\0\0")
        + box(b"hdlr", b"\0" * 37)
        + box(b"minf", box(b"smhd", b"\0" * 8) + box(b"stbl", box(b"stts", b"\0" * 8))),
    )
    children = (
        (media_header(b"mvhd", version, *movie, b"\0" * 80) if movie else b"")
        + box(b"trak", box(b"tkhd", b"\0" * 84) + mdia)
        + box(b"udta", box(b"meta", b"\0" * 45))
    )
    moov = box(b"moov", children)
    if moov_to_end:  # size 0: the box runs to the end of the file
        moov = struct.pack(">I4s", 0, b"moov") + children
    head = box(b"ftyp", b"M4A \0\0\0\0M4A mp42") + box(b"uuid", b"\0" * 32)
    return head + box(b"pdin", b"\0" * 12) + mdat + moov


def test_wav_length(ev) -> None:
    assert ev.audio_seconds(silent_wav(1.5, 8000), ".wav") == 1.5
    assert ev.audio_seconds(b"not a wav", ".wav") is None


@pytest.mark.parametrize(
    ("audio", "seconds"),
    [
        (recorder_m4a(), 163822 / 48000),  # not the "mvhd" bytes inside the audio data
        (recorder_m4a(version=1), 163822 / 48000),
        (recorder_m4a(movie=(1000, 2500), version=1), 2.5),  # the movie header comes first
        (recorder_m4a(movie=None, media=(44100, 44100 * 3)), 3.0),  # no mvhd: the track's mdhd
        (recorder_m4a(movie=(48000, 0), media=(16000, 32000)), 2.0),  # mvhd says 0: mdhd
        (recorder_m4a(movie=(0, 5)), 163822 / 48000),  # mvhd without a timescale: mdhd
        (recorder_m4a(large_mdat=True), 163822 / 48000),
        (recorder_m4a(moov_to_end=True), 163822 / 48000),
    ],
)
def test_m4a_length(ev, audio, seconds) -> None:
    assert ev.audio_seconds(audio, ".m4a") == pytest.approx(seconds)


def test_the_old_byte_search_would_read_the_audio_data(ev) -> None:
    audio = recorder_m4a()
    assert audio.find(b"mvhd") < audio.find(b"moov")  # the trap the box walk avoids
    assert ev.m4a_seconds(audio) == pytest.approx(3.413, abs=0.001)


def test_m4a_track_without_media_header_is_skipped(ev) -> None:
    mdhd = media_header(b"mdhd", 0, 8000, 12000, b"\0" * 4)
    audio = box(b"moov", box(b"trak", box(b"tkhd")) + box(b"trak", box(b"mdia", mdhd)))
    assert ev.m4a_seconds(audio) == 1.5


UNKNOWN_32 = 0xFFFFFFFF


@pytest.mark.parametrize(
    "audio",
    [
        b"no boxes here at all",
        recorder_m4a(movie=(0, 0), media=(0, 0)),  # no timescale
        recorder_m4a(movie=(1000, 0), media=(1000, 0)),  # zero length
        recorder_m4a(movie=(1000, UNKNOWN_32), media=(1000, UNKNOWN_32)),  # "unknown"
        recorder_m4a(movie=None, media=(1000, 2**64 - 1), version=1),
        recorder_m4a()[:-60],  # cut short: moov does not fit
        recorder_m4a(version=1)[:-60],
        box(b"moov", box(b"mvhd", b"\0" * 10)),  # header too short, version 0
        box(b"moov", box(b"mvhd", b"\x01" + b"\0" * 20)),  # too short, version 1
        box(b"moov", box(b"mvhd")),  # empty
        box(b"moov", box(b"mvhd", b"\x02" + b"\0" * 40)),  # unknown version
        struct.pack(">I4s", 1, b"mdat") + b"\0\0",  # a 64-bit size cut short
        struct.pack(">I4s", 4, b"moov") + b"\0" * 40,  # a size smaller than its header
        struct.pack(">I4sQ", 1, b"moov", 8) + b"\0" * 40,  # 64-bit size below its header
    ],
)
def test_unreadable_m4a_length_is_none(ev, audio) -> None:
    assert ev.m4a_seconds(audio) is None


MPEG1_128K_44K = b"\xff\xfb\x90\x00"  # MPEG-1 Layer III, 128 kbit/s, 44.1 kHz
MPEG2_80K_22K = b"\xff\xf3\x90\x00"  # MPEG-2 Layer III, 80 kbit/s, 22.05 kHz


def xing(tag: bytes, flags: int, frames: int) -> bytes:
    return MPEG1_128K_44K + b"\0" * 32 + tag + struct.pack(">II", flags, frames) + b"\0" * 100


def test_mp3_lengths(ev) -> None:
    assert ev.audio_seconds(MPEG1_128K_44K + b"\0" * 15_996, ".mp3") == 1.0  # CBR: 16,000 bytes
    id3 = b"ID3\x04\x00\x00\x00\x00\x00\x0a" + b"\0" * 10
    assert ev.mp3_seconds(id3 + MPEG1_128K_44K + b"\0" * 15_996) == 1.0  # the tag is skipped
    assert ev.mp3_seconds(xing(b"Xing", 1, 38)) == pytest.approx(38 * 1152 / 44100)
    assert ev.mp3_seconds(xing(b"Info", 3, 100)) == pytest.approx(100 * 1152 / 44100)
    no_count = xing(b"Xing", 0, 999)  # no frame count: fall back to the bitrate
    assert ev.mp3_seconds(no_count) == pytest.approx(len(no_count) * 8 / 128_000)
    assert ev.mp3_seconds(MPEG2_80K_22K + b"\0" * 9_996) == pytest.approx(1.0)
    assert ev.mp3_seconds(
        MPEG2_80K_22K[:2] + b"\x90\x00" + b"Xing" + struct.pack(">II", 1, 50)
    ) == (pytest.approx(50 * 576 / 22050))


@pytest.mark.parametrize(
    "audio",
    [
        b"\x00\x00\x00\x00 not a frame",
        b"\xff\xfb",  # too short
        b"\xff\xeb\x90\x00",  # reserved MPEG version
        b"\xff\xfd\x90\x00",  # Layer II
        b"\xff\xfb\x9c\x00",  # reserved sample rate
        b"\xff\xfb\x00\x00",  # free bitrate
        b"\xff\xfb\xf0\x00",  # bad bitrate
        b"\xff\x1b\x90\x00",  # no frame sync
    ],
)
def test_unreadable_mp3_length_is_none(ev, audio) -> None:
    assert ev.mp3_seconds(audio + b"\0" * 100) is None


# ---- LLM pacing and short errors -----------------------------------------------------------

RATE_LIMIT_TEXT = (
    "Gemini call failed: rate limited (429 RESOURCE_EXHAUSTED): ClientError: 429"
    " RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota"
    " ... limit: 15, model: gemini-3.5-flash-lite ... Please retry in 37.135689188s.',"
    " 'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '37s'}]}}"
    " (after 3 attempts)"
)


class Clock:
    """A fake monotonic clock: sleeping moves it on."""

    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def paced(ev, responses, clock, said=None):
    return ev.PacedLLM(
        lambda pause: FakeProvider(responses),
        clock=clock,
        sleep=clock.sleep,
        say=(said.append if said is not None else lambda _: None),
    )


def test_llm_calls_are_at_least_the_gap_apart(ev) -> None:
    clock = Clock()
    llm = paced(ev, [{"n": 1}, {"n": 2}, {"n": 3}], clock)
    assert llm.generate_json("s", "u", {}) == {"n": 1}  # the first: no wait
    clock.now += 1.0  # the extraction took 1 s
    assert llm.generate_json("s", "u", {}) == {"n": 2}
    clock.now += 10.0  # long enough already
    assert llm.generate_json("s", "u", {}) == {"n": 3}
    assert clock.slept == [pytest.approx(3.5)]
    assert ev.LLM_GAP_S == 4.5 and len(llm.calls) == 3 and llm.calls is llm.inner.calls


def test_the_providers_own_retries_are_paced_too(ev) -> None:
    class Retrying:
        calls: list = []

        def __init__(self, pause) -> None:
            self.pause = pause

        def generate_json(self, system_prompt, user_message, schema):
            self.pause(2.0)  # the provider's 2 s retry wait, before its second attempt
            return {"ok": True}

    clock = Clock()
    llm = ev.PacedLLM(Retrying, clock=clock, sleep=clock.sleep)
    assert llm.generate_json("s", "u", {}) == {"ok": True}
    assert clock.slept == [4.5]  # not 2 s: the gap wins


def test_a_429_waits_the_apis_retry_delay_once(ev) -> None:
    clock, said = Clock(), []
    llm = paced(ev, [LLMError(RATE_LIMIT_TEXT), {"ok": True}], clock, said)
    assert llm.generate_json("s", "u", {}) == {"ok": True}
    assert clock.slept == [pytest.approx(37.135689188)]
    assert said == ["      rate limited: waiting 37 s as the API asks, then one more try"]


def test_a_429_without_a_delay_waits_a_minute_then_gives_up(ev) -> None:
    clock = Clock()
    gave_up = LLMError("Gemini call failed: rate limited (429 RESOURCE_EXHAUSTED): again")
    llm = paced(ev, [LLMError(f"{ev.RATE_LIMITED}: no delay"), gave_up, {"unused": 1}], clock)
    with pytest.raises(LLMError, match="again"):
        llm.generate_json("s", "u", {})
    assert clock.slept == [60.0]  # one wait, one more try, then the error


def test_other_llm_errors_are_not_retried(ev) -> None:
    clock = Clock()
    llm = paced(ev, [LLMError("Gemini call failed: ServerError: 503"), {"unused": 1}], clock)
    with pytest.raises(LLMError, match="503"):
        llm.generate_json("s", "u", {})
    assert clock.slept == []


@pytest.mark.parametrize(
    ("message", "delay"),
    [
        (RATE_LIMIT_TEXT, 37.135689188),  # the first one named
        ("{'retryDelay': '29s'}", 29.0),
        ('{"retryDelay": "12.5s"}', 12.5),
        ("rate limited, no hint", None),
    ],
)
def test_retry_delay(ev, message, delay) -> None:
    assert ev.retry_delay(message) == delay


@pytest.mark.parametrize(
    ("error", "short"),
    [
        (LLMError(RATE_LIMIT_TEXT), "LLMError 429 rate limited"),
        (
            LLMError("Gemini call failed: ServerError: 503 UNAVAILABLE. {...}"),
            "LLMError 503 unavailable",
        ),
        (SpeechError("Sarvam STT call failed: HTTP 500"), "SpeechError 500"),
        (
            SpeechError("Sarvam STT call failed: HTTP 503 (after 3 attempts)"),
            "SpeechError 503 unavailable",
        ),
        (SpeechError("Sarvam STT call failed: ReadTimeout"), "SpeechError"),
        (LLMError("model gemini-1.429.0 not found"), "LLMError"),  # not a status
    ],
)
def test_short_error(ev, error, short) -> None:
    assert ev.short_error(error) == short


# ---- extraction and a whole run ------------------------------------------------------------


def test_extract_uses_the_apps_extraction_and_question(ev, pack) -> None:
    journey, messages = pack
    llm = FakeProvider([clear(SPOUSE, "wahi dukaan hai"), clear(SPOUSE, "mera apna ghar")])
    assert ev.extract(journey, messages, llm, "hi", "premises_type", VOICE) == (True, SPOUSE, None)
    assert messages.questions["premises_type"].text.hi in llm.requests[0].user_message
    rejected = ev.extract(journey, messages, llm, "hi_deva", "premises_type", VOICE)
    assert rejected == (False, None, "evidence_not_found")
    assert messages.questions["premises_type"].text.hi_deva in llm.requests[1].user_message
    assert ev.extract(journey, messages, llm, "hi", "in_sez", "  ") == (False, None, "empty")
    with pytest.raises(LLMError, match="down"):
        ev.extract(journey, messages, FakeProvider([LLMError("down")]), "hi", "in_sez", "nahi")


def test_run_scores_both_modes_and_summarises(ev, pack, tmp_path) -> None:
    journey, messages = pack
    body = (
        f"a.wav,premises_type,{SPOUSE},\n"
        "b.wav,in_sez,unclear,\n"
        "c.wav,in_sez,false,\n"
        "d.wav,in_sez,false,\n"
    )
    path, audio = manifest(tmp_path, body, ("a.wav", "b.wav", "c.wav", "d.wav"))
    rows = ev.load_manifest(path, journey, audio)
    stt = FakeSTT(
        [
            VOICE,  # a translit
            "पापा का घर है, वही दुकान है।",  # a transcribe
            "SEZ kya hota hai?",  # b translit
            "SEZ क्या होता है?",  # b transcribe
            "Haan ji",  # c translit: the extraction reads True -> WRONG
            SpeechError("Sarvam STT call failed: HTTP 500"),  # c transcribe
            "Nahi.",  # d translit
            "नहीं",  # d transcribe: the LLM fails
        ]
    )
    llm = FakeProvider(
        [
            clear(SPOUSE, "wahi dukaan hai"),
            clear(SPOUSE, "पापा का घर है"),
            UNCLEAR,
            UNCLEAR,
            clear(True, "haan ji"),
            clear(False, "Nahi"),
            LLMError("Gemini call failed: ServerError: 503"),
        ]
    )
    lines = []
    results, summaries = ev.run(rows, audio, stt, llm, journey, messages, lines.append)
    assert [(r.row.file, r.mode, r.outcome) for r in results] == [
        ("a.wav", "translit", "PASS"),
        ("a.wav", "transcribe", "PASS"),
        ("b.wav", "translit", "SAFE"),
        ("b.wav", "transcribe", "SAFE"),
        ("c.wav", "translit", "WRONG"),
        ("c.wav", "transcribe", "ERROR"),
        ("d.wav", "translit", "PASS"),
        ("d.wav", "transcribe", "ERROR"),
    ]
    assert [(r.language_code, r.mode) for r in stt.requests][:2] == [
        ("hi-IN", "translit"),
        ("hi-IN", "transcribe"),
    ]
    assert all(r.content_type == "audio/wav" and r.audio_seconds == 1.0 for r in stt.requests)
    assert results[2].reason == "status_unclear" and results[7].transcript == "नहीं"
    assert results[5].error == "SpeechError 500" and results[7].error == "LLMError 503 unavailable"
    assert results[5].reason == "Sarvam STT call failed: HTTP 500"  # in full, for the terminal
    translit, transcribe = summaries
    assert (translit.counts["PASS"], translit.counts["SAFE"], translit.counts["WRONG"]) == (2, 1, 1)
    assert (transcribe.counts["PASS"], transcribe.counts["ERROR"]) == (1, 2)
    assert translit.audio_seconds == 4.0 and transcribe.audio_seconds == 4.0  # sent, even if failed
    assert translit.cost_rs == pytest.approx(4 / 60 * 0.49)
    assert translit.median_stt_ms == 0 and transcribe.median_llm_ms == 0
    printed = "\n".join(lines)
    assert "WRONG translit   c.wav  in_sez: expected false, got true" in printed
    assert "error: Sarvam STT call failed: HTTP 500" in printed and "heard: -" in printed
    assert "rejected (status_unclear)" in printed and f"heard: {VOICE}" in printed
    assert "translit: 2 pass / 1 safe / 1 wrong / 0 error;" in printed
    assert "STT cost Rs 0.03" in printed


def test_too_long_and_unknown_length_recordings(ev, pack, tmp_path) -> None:
    journey, messages = pack
    audio = tmp_path / "audio"
    audio.mkdir()
    (audio / "long.wav").write_bytes(silent_wav(31.0, 8000))
    (audio / "odd.mp3").write_bytes(b"not an mp3 at all")
    path = tmp_path / "m.csv"
    path.write_text(HEADER + "long.wav,in_sez,false,\nodd.mp3,in_sez,false,\n", encoding="utf-8")
    rows = ev.load_manifest(path, journey, audio)
    stt = FakeSTT(["Nahi.", "नहीं"])
    llm = FakeProvider([clear(False, "Nahi"), clear(False, "नहीं")])
    results, summaries = ev.run(rows, audio, stt, llm, journey, messages, lambda _: None)
    assert [r.outcome for r in results] == ["ERROR", "ERROR", "PASS", "PASS"]
    assert results[0].reason == "longer than 30 s" and results[0].stt_ms is None
    assert stt.requests[0].content_type == "audio/mpeg" and stt.requests[0].audio_seconds is None
    assert summaries[0].audio_seconds == 0 and summaries[0].unknown_length == 1
    assert "| error: longer than 30 s | **ERROR** |" in ev.markdown(results, summaries, "h")
    line = ev.summary_line(summaries[0])
    assert "(+1 of unknown length)" in line and "median STT 0 ms" in line
    assert ev.summarise([], "translit").median_stt_ms is None


def test_markdown_report(ev, pack, tmp_path) -> None:
    journey, messages = pack
    path, audio = manifest(
        tmp_path, f"a.wav,premises_type,{SPOUSE},\nb.mp3,in_sez,false,\n", ("a.wav", "b.mp3")
    )
    rows = ev.load_manifest(path, journey, audio)
    stt = FakeSTT(
        ["dukaan | papa ki\nhai", "", SpeechError("HTTP 429"), SpeechError(RATE_LIMIT_TEXT)]
    )
    llm = FakeProvider([clear("shared", "papa ki")])
    results, summaries = ev.run(rows, audio, stt, llm, journey, messages, lambda _: None)
    text = ev.markdown(results, summaries, "STT saaras:v4, LLM fake, 2 recording(s).")
    assert text.startswith("# Speech evaluation\n\nSTT saaras:v4, LLM fake, 2 recording(s).")
    assert "Rs 0.49 per minute" in text
    assert "| translit | 0 | 0 | 1 | 1 | 0 | 0 | 1.0 (+1 unknown) | 0.01 |" in text
    assert "| a.wav | translit | premises_type |" in text
    assert "dukaan \\| papa ki hai | shared | **WRONG**" in text  # escaped, one line
    assert "| - | rejected: empty | **SAFE** |" in text
    assert "| - | error: SpeechError 429 rate limited | **ERROR** | 0 | - |" in text
    assert "RESOURCE_EXHAUSTED" not in text and "retryDelay" not in text  # terminal only


# ---- main ----------------------------------------------------------------------------------


def test_main_refuses_a_bad_manifest(ev, tmp_path, capsys, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)  # never the real .env
    path, audio = manifest(tmp_path, "a.wav,in_sez,maybe,\n")
    assert ev.main(["--manifest", str(path), "--audio", str(audio)]) == 2
    assert "line 2: in_sez is yes/no" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("env", "says"),
    [
        ({"LLM_PROVIDER": "fake"}, "LLM_PROVIDER is not 'gemini'"),
        (
            {"LLM_PROVIDER": "gemini", "LLM_API_KEY": "x", "SARVAM_API_KEY": ""},
            "SARVAM_API_KEY is not set",
        ),
        ({"LLM_PROVIDER": "nonsense"}, "fix the settings in .env"),
    ],
)
def test_main_refuses_without_live_settings(ev, tmp_path, capsys, monkeypatch, env, says) -> None:
    monkeypatch.chdir(tmp_path)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    path, audio = manifest(tmp_path, "a.wav,in_sez,false,\n")
    assert ev.main(["--manifest", str(path), "--audio", str(audio)]) == 2
    assert says in capsys.readouterr().out


def test_main_runs_writes_results_and_exits_1_on_wrong(ev, tmp_path, capsys, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("SARVAM_API_KEY", "test-not-a-real-key")
    stt = FakeSTT(["Haan ji", "हाँ जी"])
    llm = FakeProvider([clear(True, "haan ji"), clear(True, "हाँ जी")])
    monkeypatch.setattr(ev, "SarvamSTT", lambda key, model: stt)
    pauses = []
    monkeypatch.setattr(
        ev, "GeminiProvider", lambda key, model, thinking_level, sleep: pauses.append(sleep) or llm
    )
    monkeypatch.setattr(ev, "LLM_GAP_S", 0.0)  # no real waits in a test
    path, audio = manifest(tmp_path, "a.wav,in_sez,false,\n")
    out = tmp_path / "results.md"
    assert ev.main(["--manifest", str(path), "--audio", str(audio), "--out", str(out)]) == 1
    assert "**WRONG**" in out.read_text(encoding="utf-8")
    printed = capsys.readouterr().out
    assert "Speech eval: STT saaras:v4" in printed and f"Wrote {out}" in printed
    assert "test-not-a-real-key" not in printed + out.read_text(encoding="utf-8")
    stt._transcripts.extend(["Nahi.", "नहीं"])
    llm._responses.extend([clear(False, "Nahi"), clear(False, "नहीं")])
    assert ev.main(["--manifest", str(path), "--audio", str(audio), "--out", str(out)]) == 0
    assert all(pause.__self__.inner is llm for pause in pauses)  # its retries are paced too
