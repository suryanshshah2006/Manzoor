"""tools/eval_speech.py scoring with fakes: no network, no real .env, no real recordings."""

import importlib.util
import struct
import sys
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from manzoor_agents.llm import FakeProvider, LLMError
from manzoor_agents.llm import paced as paced_module
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages
from manzoor_speech import FakeSTT, SarvamSTT, SpeechError, silent_wav
from manzoor_speech.mp4 import m4a_seconds
from manzoor_speech.sarvam import BASE_URL

TOOL = Path(__file__).resolve().parents[1] / "tools" / "eval_speech.py"
PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
SPOUSE = "owned_by_spouse_or_relative_or_other"
VOICE = "Papa ka ghar hai, wahi dukan hai."
HEADER = "file,fact,expected,note\n"
FOLDERS = "folder,speaker,noise,note\n"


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


def folders_csv(tmp_path, body: str) -> Path:
    path = tmp_path / "folders.csv"
    path.write_text(FOLDERS + body, encoding="utf-8")
    return path


def test_the_shipped_manifest_and_folders(ev, pack, tmp_path) -> None:
    journey, _ = pack
    lines = (ev.EVAL_DIR / "manifest.csv").read_text(encoding="utf-8").splitlines()[1:]
    files = [line.split(",", 1)[0] for line in lines]
    assert files == [f"{n:02d}.m4a" for n in range(1, 13)]
    shipped = ev.load_folders(ev.EVAL_DIR / "folders.csv")  # yours to edit: it only has to load
    assert shipped and all(f.speaker in ev.SPEAKERS and f.noise in ev.NOISE for f in shipped)
    layout = ".,S1,quiet,\ns1,S1,noisy,\ns2,S2,noisy,traffic\ns3,S3,quiet,\ns4,S4,noisy,\n"
    folders = ev.load_folders(folders_csv(tmp_path, layout))
    # Recorded here: the audio folder itself, s2 and s3; s1 and s4 do not exist (optional).
    names = files + [f"s2/{f}" for f in files] + [f"s3/{f}" for f in files]
    path, audio = manifest(tmp_path, "\n".join(lines) + "\n", ())
    for folder in ("s2", "s3"):
        (audio / folder).mkdir()
    for name in names:
        (audio / name).write_bytes(silent_wav(1.0))
    skipped: list[str] = []
    rows = ev.load_manifest(path, journey, audio, folders, skipped)
    assert skipped == ["s1", "s4"]
    assert [r.file for r in rows] == names
    assert [(r.speaker, r.noise) for r in rows[::12]] == [
        ("S1", "quiet"),
        ("S2", "noisy"),
        ("S3", "quiet"),
    ]
    assert {r.fact for r in rows[:12]} == set(journey.facts)  # every fact of the journey
    assert [(r.fact, r.expected) for r in rows[12:24]] == [(r.fact, r.expected) for r in rows[:12]]
    assert any(row.expected is None for row in rows) and any(row.expected is False for row in rows)


def test_a_missing_file_in_an_existing_folder_is_a_problem(ev, pack, tmp_path) -> None:
    journey, _ = pack
    path, audio = manifest(
        tmp_path, "a.wav,in_sez,false,\nb.wav,in_sez,true,\n", ("a.wav", "b.wav")
    )
    (audio / "s2").mkdir()
    (audio / "s2" / "a.wav").write_bytes(silent_wav(1.0))  # s2/b.wav is missing
    folders = ev.load_folders(folders_csv(tmp_path, ".,S1,quiet,\ns2,S2,noisy,traffic\n"))
    with pytest.raises(ev.ManifestError) as error:
        ev.load_manifest(path, journey, audio, folders)
    assert str(error.value) == f"s2/b.wav is not in {audio}"
    gone = ev.load_folders(folders_csv(tmp_path, "s9,S4,quiet,\n"))
    with pytest.raises(ev.ManifestError, match="has no rows"):  # every folder skipped
        ev.load_manifest(path, journey, audio, gone)
    rows = ev.load_manifest(path, journey, audio)  # default: the audio folder, S1 quiet
    assert [(r.file, r.speaker, r.noise) for r in rows] == [
        ("a.wav", "S1", "quiet"),
        ("b.wav", "S1", "quiet"),
    ]


def test_folders_are_checked(ev, tmp_path) -> None:
    body = (
        "s2,Ramesh,quiet,\n"  # a name, not a code
        "s2,S5,quiet,\n"
        "s2,S2,loud,\n"
        "s2,S2,,\n"
        "../up,S2,quiet,\n"  # never outside the audio folder
        ",S2,quiet,\n"
        "s3,S3, Noisy ,\n"
        "s3,S3,quiet,\n"  # twice
    )
    with pytest.raises(ev.ManifestError) as error:
        ev.load_folders(folders_csv(tmp_path, body))
    problems = str(error.value).splitlines()
    assert [p.split(":", 1)[0] for p in problems] == [
        f"folders.csv line {n}" for n in (2, 3, 4, 5, 6, 7, 9)
    ]
    assert "speaker 'Ramesh': use a code, S1, S2, S3, S4" in problems[0]
    assert "speaker 'S5'" in problems[1] and "noise 'loud': use quiet or noisy" in problems[2]
    assert "noise ''" in problems[3] and "folder '../up': use . or a plain folder" in problems[4]
    assert "folder ''" in problems[5] and "folder s3 is listed twice" in problems[6]
    with pytest.raises(ev.ManifestError, match="has no folders"):
        ev.load_folders(folders_csv(tmp_path, ""))
    wrong = tmp_path / "wrong.csv"
    wrong.write_text(HEADER, encoding="utf-8")  # the manifest's columns
    with pytest.raises(ev.ManifestError, match="the columns must be folder,speaker,noise,note"):
        ev.load_folders(wrong)
    with pytest.raises(ev.ManifestError, match="cannot read"):
        ev.load_folders(tmp_path / "nope.csv")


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
        "a.flac,in_sez,false,\n"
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
    assert [p.split(":", 1)[0] for p in problems[:-1]] == [f"line {n}" for n in (2, 4, 5, 6, 7)]
    assert problems[-1] == f"missing.wav is not in {audio}"  # the files are checked last
    for text in (
        "use .m4a, .mp3, .mpeg, .wav, .ogg",
        "missing.wav is not in",
        "unknown fact",
        "is yes/no",
    ):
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


def test_wav_length(ev) -> None:
    assert ev.audio_seconds(silent_wav(1.5, 8000), "audio/wav") == 1.5
    assert ev.audio_seconds(b"not a wav", "audio/wav") is None
    assert ev.audio_seconds(b"not an m4a", "audio/mp4") is None  # manzoor_speech.mp4
    assert ev.audio_seconds(b"OggS" + b"\0" * 100, "audio/ogg") is None  # no OGG reader
    assert ev.m4a_seconds is m4a_seconds


MPEG1_128K_44K = b"\xff\xfb\x90\x00"  # MPEG-1 Layer III, 128 kbit/s, 44.1 kHz
MPEG2_80K_22K = b"\xff\xf3\x90\x00"  # MPEG-2 Layer III, 80 kbit/s, 22.05 kHz


def xing(tag: bytes, flags: int, frames: int) -> bytes:
    return MPEG1_128K_44K + b"\0" * 32 + tag + struct.pack(">II", flags, frames) + b"\0" * 100


def test_mp3_lengths(ev) -> None:
    assert (
        ev.audio_seconds(MPEG1_128K_44K + b"\0" * 15_996, "audio/mpeg") == 1.0
    )  # CBR: 16,000 bytes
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


PHONE_MP3 = b"\xff\xfb\xe4\x64\x00\x0f\xf0\x00\x00\x69\x00\x00"  # s2's first bytes: 320k
PHONE_FRAME = PHONE_MP3 + b"\0" * (960 - len(PHONE_MP3))  # MPEG-1 320 kbit/s 48 kHz: 960 bytes
FRAME_128K = MPEG1_128K_44K + b"\0" * 413  # MPEG-1 128 kbit/s 44.1 kHz: 417 bytes
FRAME_MPEG2 = MPEG2_80K_22K + b"\0" * 257  # MPEG-2 80 kbit/s 22.05 kHz: 72*80000//22050 = 261
OGG = b"OggS" + b"\0" * 100  # accepted, but no length reader here


def phone_mp3(frames: int) -> bytes:
    return PHONE_FRAME * frames  # 0.024 s a frame


@pytest.mark.parametrize(
    ("head", "content_type"),
    [
        (silent_wav(0.1)[:12], "audio/wav"),
        (PHONE_MP3, "audio/mpeg"),  # MPEG-1 Layer III frame, no tag
        (b"ID3\x04\x00\x00\x00\x00\x00\x0a\x00\x00", "audio/mpeg"),
        (b"\xff\xf3\x90\x00" + b"\0" * 8, "audio/mpeg"),  # MPEG-2 Layer III
        (b"\x00\x00\x00\x1cftypM4A ", "audio/mp4"),
        (b"OggS\x00\x02" + b"\0" * 6, "audio/ogg"),
        (b"\xff\xf1\x50\x80" + b"\0" * 8, None),  # AAC ADTS: frame sync, but not MP3
        (b"\xff\xfd\x90\x00" + b"\0" * 8, None),  # MPEG Layer II
        (b"RIFF\x00\x00\x00\x00AVI ", None),
        (b"fLaC\x00\x00\x00\x22" + b"\0" * 4, None),  # FLAC
        (b"\x1aE\xdf\xa3" + b"\0" * 8, None),  # WebM: Sarvam takes it, but phones do not send it
        (b"\xff", None),
        (b"", None),
    ],
)
def test_sniff(ev, head, content_type) -> None:
    assert ev.sniff(head) == content_type


def test_phone_mp3_length_reads_like_the_real_files(ev) -> None:
    clip = phone_mp3(128)  # the frames of the real s2/2.mpeg
    assert ev.audio_seconds(clip, "audio/mpeg") == pytest.approx(128 * 1152 / 48000)


# ---- MP3 frame walk ------------------------------------------------------------------------

APPENDED = b"[12, 68, 14, 3, 0, 255, 9]" * 30  # a phone app's numbers after the audio


def test_clean_mp3_keeps_a_clean_file_whole(ev) -> None:
    assert ev.clean_mp3(phone_mp3(3)) == (phone_mp3(3), 0)
    assert ev.clean_mp3(PHONE_FRAME) == (PHONE_FRAME, 0)  # one frame, ending the file
    assert ev.clean_mp3(FRAME_MPEG2 * 2) == (FRAME_MPEG2 * 2, 0)


def test_clean_mp3_drops_trailing_data(ev) -> None:
    clip = phone_mp3(5) + APPENDED
    assert ev.clean_mp3(clip) == (phone_mp3(5), len(APPENDED))
    cut = phone_mp3(5) + PHONE_FRAME[:500]  # the last frame cut off
    assert ev.clean_mp3(cut) == (phone_mp3(5), 500)
    seconds = ev.audio_seconds(ev.clean_mp3(clip)[0], "audio/mpeg")
    assert seconds == pytest.approx(5 * 1152 / 48000)  # exact: the junk is not counted


def test_clean_mp3_skips_junk_in_the_middle(ev) -> None:
    junk = b"UUUU" * 219  # 876 bytes, like the real s2/1.mpeg
    clip = phone_mp3(53) + junk + phone_mp3(70) + APPENDED
    assert ev.clean_mp3(clip) == (phone_mp3(123), len(junk) + len(APPENDED))
    with_sync = b"\x00\xff\xfb\xe4" + b"\xff\x00" * 10  # stray syncs, no frames
    assert ev.clean_mp3(phone_mp3(2) + with_sync + phone_mp3(2)) == (phone_mp3(4), len(with_sync))


def test_clean_mp3_stays_on_one_stream(ev) -> None:
    # A real-looking frame of another rate in the junk is not taken into the stream.
    clip = phone_mp3(2) + FRAME_128K + phone_mp3(2)
    assert ev.clean_mp3(clip) == (phone_mp3(4), len(FRAME_128K))
    # Before the stream starts, a lone sync (no frame of the same stream after it) is skipped.
    lone = FRAME_128K + PHONE_FRAME * 2
    assert ev.clean_mp3(lone) == (phone_mp3(2), len(FRAME_128K))
    id3 = b"ID3\x04\x00\x00\x00\x00\x00\x0a" + b"\xff\xfb\xe4\x64" + b"\0" * 6  # sync in a tag
    assert ev.clean_mp3(id3 + phone_mp3(2)) == (phone_mp3(2), 20)


@pytest.mark.parametrize(
    "audio",
    [
        b"",
        APPENDED,
        PHONE_FRAME[:959],  # one frame, cut off
        PHONE_MP3,
        b"\xff" * 2000,
        b"ID3\x04\x00\x00\x00\x00\x00\x00",
        b"\xff\xeb\x90\x00" * 500,  # reserved MPEG version
        b"\xff\xfb\x00\x00" * 500,  # free bitrate
        b"\xff\xfb\x9c\x00" * 500,  # reserved sample rate
    ],
)
def test_clean_mp3_without_frames_is_an_error(ev, audio) -> None:
    with pytest.raises(ValueError, match="no valid MP3 frames"):
        ev.clean_mp3(audio)


def test_an_mp3_without_frames_stops_the_eval_before_any_call(ev, pack, tmp_path) -> None:
    journey, _ = pack
    path, audio = manifest(tmp_path, "1.m4a,in_sez,false,\n2.m4a,in_sez,false,\n", ())
    (audio / "1.mpeg").write_bytes(PHONE_MP3 + APPENDED)  # MP3 header, then no frame
    (audio / "2.mpeg").write_bytes(phone_mp3(3) + APPENDED)  # fine
    with pytest.raises(ev.ManifestError) as error:
        ev.load_manifest(path, journey, audio)
    assert str(error.value) == "1.mpeg: no valid MP3 frames: re-export or convert the recording"
    assert (audio / "1.mpeg").read_bytes() == PHONE_MP3 + APPENDED  # never changed on disk


def test_find_clip_by_number(ev, tmp_path) -> None:
    for name in ("1.mpeg", "02.m4a", "003.WAV", "4.ogg", "5.flac", "6.mp3.txt", "x.wav", "a.wav"):
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "7.wav").mkdir()  # a folder, not a recording
    found = {n: ev.find_clip(tmp_path, f"{n:02d}.m4a") for n in range(1, 8)}
    assert {n: p and p.name for n, p in found.items()} == {
        1: "1.mpeg",  # any padding, any of the extensions
        2: "02.m4a",
        3: "003.WAV",
        4: "4.ogg",
        5: None,  # .flac is not looked for
        6: None,
        7: None,
    }
    assert ev.find_clip(tmp_path, "a.wav").name == "a.wav"  # not numbered: as written
    assert ev.find_clip(tmp_path, "b.wav") is None
    (tmp_path / "01.wav").write_bytes(b"")
    with pytest.raises(
        ev.ManifestError, match="more than one recording numbered 1: 01.wav, 1.mpeg"
    ):
        ev.find_clip(tmp_path, "01.m4a")


def test_a_phone_folder_of_mpeg_files(ev, pack, tmp_path) -> None:
    journey, _ = pack
    path, audio = manifest(tmp_path, "01.m4a,in_sez,false,\n02.m4a,in_sez,true,\n", ())
    (audio / "01.m4a").write_bytes(b"\x00\x00\x00\x1cftypM4A " + b"\0" * 20)
    (audio / "2.wav").write_bytes(silent_wav(1.0))
    (audio / "s2").mkdir()
    for n in (1, 2):
        (audio / "s2" / f"{n}.mpeg").write_bytes(phone_mp3(2))
    folders = ev.load_folders(folders_csv(tmp_path, ".,S1,quiet,\ns2,S2,noisy,traffic\n"))
    rows = ev.load_manifest(path, journey, audio, folders)
    assert [(r.file, r.content_type, r.speaker) for r in rows] == [
        ("01.m4a", "audio/mp4", "S1"),
        ("2.wav", "audio/wav", "S1"),
        ("s2/1.mpeg", "audio/mpeg", "S2"),  # sent as MP3, whatever the extension says
        ("s2/2.mpeg", "audio/mpeg", "S2"),
    ]
    (audio / "s2" / "2.mpeg").write_bytes(b"fLaC" + b"\0" * 100)  # not a format Sarvam takes
    (audio / "s2" / "01.mp3").write_bytes(phone_mp3(2))  # two clips numbered 1
    with pytest.raises(ev.ManifestError) as error:
        ev.load_manifest(path, journey, audio, folders)
    assert str(error.value).splitlines() == [
        "s2: more than one recording numbered 1: 01.mp3, 1.mpeg",
        "s2/2.mpeg: not a format Sarvam's REST STT accepts (WAV, MP3, MP4/M4A, OGG); convert"
        " it first",
    ]


def test_the_sniffed_type_is_what_is_sent(ev, pack, tmp_path) -> None:
    journey, messages = pack
    path, audio = manifest(tmp_path, "1.m4a,in_sez,false,\n", ())
    (audio / "s2").mkdir()
    (audio / "1.ogg").write_bytes(b"OggS" + b"\0" * 100)
    (audio / "s2" / "1.mpeg").write_bytes(phone_mp3(125) + APPENDED)  # 3 s, then a phone's data
    folders = ev.load_folders(folders_csv(tmp_path, ".,S1,quiet,\ns2,S2,noisy,\n"))
    rows = ev.load_manifest(path, journey, audio, folders)
    stt = FakeSTT(["Nahi.", "नहीं", "Nahi.", "नहीं"])
    llm = FakeProvider([clear(False, "Nahi"), clear(False, "नहीं")] * 2)
    said = []
    results, summaries = ev.run(rows, audio, stt, llm, journey, messages, said.append)
    assert said[2] == f"      s2/1.mpeg: {len(APPENDED)} bytes that are not MP3 frames left out"
    assert not any("1.ogg:" in line for line in said)  # only MP3 is cleaned
    assert stt.requests[2].audio_bytes == len(phone_mp3(125))  # the frames only are sent
    assert [(r.content_type, r.audio_seconds) for r in stt.requests] == [
        ("audio/ogg", None),
        ("audio/ogg", None),
        ("audio/mpeg", 3.0),
        ("audio/mpeg", 3.0),
    ]
    assert [r.outcome for r in results] == ["PASS"] * 4
    assert summaries[0].audio_seconds == 3.0 and summaries[0].unknown_length == 1
    assert (audio / "s2" / "1.mpeg").read_bytes() == phone_mp3(125) + APPENDED  # disk unchanged


def test_a_mpeg_file_is_uploaded_as_mp3(ev, pack, tmp_path) -> None:
    """The real SarvamSTT on a mock transport: s2/1.mpeg goes as answer.mp3, audio/mpeg."""
    journey, messages = pack
    path, audio = manifest(tmp_path, "01.m4a,in_sez,false,\n", ())
    (audio / "1.mp3").write_bytes(phone_mp3(2))  # clean: sent as it is
    (audio / "s2").mkdir()
    (audio / "s2" / "1.mpeg").write_bytes(phone_mp3(2) + APPENDED)
    folders = ev.load_folders(folders_csv(tmp_path, ".,S1,quiet,\ns2,S2,noisy,\n"))
    rows = ev.load_manifest(path, journey, audio, folders)
    sent: list[httpx.Request] = []

    def sarvam(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"transcript": "Nahi."})

    client = httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(sarvam))
    stt = SarvamSTT(SecretStr("test-not-a-real-key"), client=client)
    llm = FakeProvider([clear(False, "Nahi")] * 4)
    said = []
    results, _ = ev.run(rows, audio, stt, llm, journey, messages, said.append)
    assert [r.outcome for r in results] == ["PASS"] * 4
    assert not any("1.mp3:" in line for line in said)  # nothing left out of a clean file
    for request in sent:
        body = request.content
        assert b'name="file"; filename="answer.mp3"' in body
        assert b"Content-Type: audio/mpeg" in body
        assert b".mpeg" not in body  # the name on disk is never sent
        assert phone_mp3(2) in body and APPENDED[:20] not in body  # frames only


# ---- LLM pacing and short errors -----------------------------------------------------------

RATE_LIMIT_TEXT = (
    "Gemini call failed: rate limited (429 RESOURCE_EXHAUSTED): ClientError: 429"
    " RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota"
    " ... limit: 15, model: gemini-3.5-flash-lite ... Please retry in 37.135689188s.',"
    " 'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '37s'}]}}"
    " (after 3 attempts)"
)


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
    assert "S1 translit: 2 pass / 1 safe / 1 wrong / 0 error" in printed
    assert "quiet transcribe: 1 pass / 1 safe / 0 wrong / 2 error" in printed
    assert lines[-1] == "WRONG: 1 of 6 scored answers (translit 1, transcribe 0)."
    assert "STT cost Rs 0.03" in printed


def test_too_long_and_unknown_length_recordings(ev, pack, tmp_path) -> None:
    journey, messages = pack
    audio = tmp_path / "audio"
    audio.mkdir()
    (audio / "long.wav").write_bytes(silent_wav(31.0, 8000))
    (audio / "odd.ogg").write_bytes(OGG)  # no length reader for OGG
    path = tmp_path / "m.csv"
    path.write_text(
        HEADER + "long.wav,in_sez,false,\nodd.ogg,in_sez,false,\n",
        encoding="utf-8",
    )
    rows = ev.load_manifest(path, journey, audio)
    stt = FakeSTT(["Nahi.", "नहीं"])
    llm = FakeProvider([clear(False, "Nahi"), clear(False, "नहीं")])
    results, summaries = ev.run(rows, audio, stt, llm, journey, messages, lambda _: None)
    assert [r.outcome for r in results] == ["ERROR", "ERROR", "PASS", "PASS"]
    assert results[0].reason == "longer than 30 s" and results[0].stt_ms is None
    assert stt.requests[0].content_type == "audio/ogg" and stt.requests[0].audio_seconds is None
    assert summaries[0].audio_seconds == 0 and summaries[0].unknown_length == 1
    assert "| error: longer than 30 s | **ERROR** |" in ev.markdown(results, summaries, "h")
    line = ev.summary_line(summaries[0])
    assert "(+1 of unknown length)" in line and "median STT 0 ms" in line
    assert ev.summarise([], "translit").median_stt_ms is None


def test_markdown_report(ev, pack, tmp_path) -> None:
    journey, messages = pack
    path, audio = manifest(
        tmp_path,
        f"a.wav,premises_type,{SPOUSE},\nb.ogg,in_sez,false,\n",
        ("a.wav", "b.ogg"),
    )
    (audio / "b.ogg").write_bytes(OGG)  # length unknown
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
    assert "| a.wav | S1 | quiet | translit | premises_type |" in text
    assert "dukaan \\| papa ki hai | shared | **WRONG**" in text  # escaped, one line
    assert "| - | rejected: empty | **SAFE** |" in text
    assert "| - | error: SpeechError 429 rate limited | **ERROR** | 0 | - |" in text
    assert "RESOURCE_EXHAUSTED" not in text and "retryDelay" not in text  # terminal only


# ---- grouping by speaker and noise ---------------------------------------------------------


def result(ev, speaker, noise, mode, outcome, file="x.wav"):
    row = ev.Row(file, "in_sez", False, "", speaker, noise, "audio/wav")
    return ev.Result(row=row, mode=mode, outcome=outcome)


@pytest.fixture
def mixed(ev):
    return [
        result(ev, "S1", "quiet", "translit", "PASS", "01.m4a"),
        result(ev, "S1", "quiet", "transcribe", "SAFE", "01.m4a"),
        result(ev, "S1", "quiet", "translit", "PASS", "02.m4a"),
        result(ev, "S1", "quiet", "transcribe", "PASS", "02.m4a"),
        result(ev, "S1", "noisy", "translit", "WRONG", "s1/01.m4a"),
        result(ev, "S1", "noisy", "transcribe", "ERROR", "s1/01.m4a"),
        result(ev, "S3", "noisy", "translit", "SAFE", "s3/01.m4a"),  # no S2; S3 translit only
    ]


def test_group_counts_by_speaker_and_noise(ev, mixed) -> None:
    speakers = ev.group_counts(mixed, "speaker")
    assert [(g.name, g.mode) for g in speakers] == [
        ("S1", "translit"),
        ("S1", "transcribe"),
        ("S3", "translit"),  # empty groups are left out
    ]
    assert speakers[0].counts == {"PASS": 2, "WRONG": 1}
    assert speakers[1].counts == {"SAFE": 1, "PASS": 1, "ERROR": 1}
    noise = ev.group_counts(mixed, "noise")
    assert [(g.name, g.mode, dict(g.counts)) for g in noise] == [
        ("quiet", "translit", {"PASS": 2}),
        ("quiet", "transcribe", {"SAFE": 1, "PASS": 1}),
        ("noisy", "translit", {"WRONG": 1, "SAFE": 1}),
        ("noisy", "transcribe", {"ERROR": 1}),
    ]
    assert ev.group_counts([], "speaker") == []
    assert ev.group_line(noise[2]) == "noisy translit: 0 pass / 1 safe / 1 wrong / 0 error"


def test_quiet_vs_noisy_side_by_side(ev, mixed) -> None:
    table = ev.quiet_vs_noisy(mixed)
    assert [(mode, dict(q), dict(n)) for mode, q, n in table] == [
        ("translit", {"PASS": 2}, {"WRONG": 1}),
        ("transcribe", {"SAFE": 1, "PASS": 1}, {"ERROR": 1}),
    ]
    assert ev.quiet_vs_noisy(mixed, "S3") == [
        ("translit", None, ev.Counter({"SAFE": 1})),
        ("transcribe", None, None),
    ]
    assert ev.quiet_vs_noisy(mixed, "S2") == []


def test_wrong_is_the_headline(ev, mixed) -> None:
    assert ev.wrong_headline(mixed) == (
        "WRONG: 1 of 6 scored answers (translit 1, transcribe 0)."  # ERROR is not scored
    )
    assert ev.wrong_headline([]) == "WRONG: 0 of 0 scored answers (translit 0, transcribe 0)."


def test_markdown_groups_and_no_names(ev, mixed) -> None:
    summaries = [ev.summarise(mixed, mode) for mode, _ in ev.MODES]
    text = ev.markdown(mixed, summaries, "h")
    assert "\n\n**WRONG: 1 of 6 scored answers (translit 1, transcribe 0).**\n\n" in text
    assert text.index("**WRONG:") < text.index("## Summary") < text.index("## By speaker")
    assert (
        "| S1 | translit | 2 | 0 | 1 | 0 |" in text and "| S3 | translit | 0 | 1 | 0 | 0 |" in text
    )
    assert "| S2 |" not in text
    assert "| noisy | transcribe | 0 | 0 | 0 | 1 |" in text
    assert "## S1 quiet vs S1 noisy" in text and "over 2 quiet and 1 noisy recordings." in text
    assert "| translit | 2 / 0 / 0 / 0 | 0 / 0 / 1 / 0 |" in text
    assert "| transcribe | 1 / 1 / 0 / 0 | 0 / 0 / 0 / 1 |" in text
    assert "| s1/01.m4a | S1 | noisy | translit | in_sez | false |" in text
    no_s1 = [r for r in mixed if r.row.speaker != "S1"]
    other = ev.markdown(no_s1, summaries, "h")
    assert "## S1 quiet vs S1 noisy" not in other and "## By noise" in other
    one_side = ev.markdown(mixed[:4], summaries, "h")
    assert "| translit | 2 / 0 / 0 / 0 | - |" in one_side


# ---- main ----------------------------------------------------------------------------------


def test_main_refuses_a_bad_manifest(ev, tmp_path, capsys, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)  # never the real .env
    path, audio = manifest(tmp_path, "a.wav,in_sez,maybe,\n")
    folders = folders_csv(tmp_path, ".,S1,quiet,\n")
    args = ["--manifest", str(path), "--audio", str(audio), "--folders", str(folders)]
    assert ev.main(args) == 2
    assert "line 2: in_sez is yes/no" in capsys.readouterr().err
    path, audio = manifest(tmp_path, "a.wav,in_sez,false,\n")
    folders_csv(tmp_path, ".,Ramesh,quiet,\n")
    assert ev.main(args) == 2
    assert "folders.csv line 2: speaker 'Ramesh'" in capsys.readouterr().err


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
    folders = folders_csv(tmp_path, ".,S1,quiet,\n")
    assert ev.main(["--manifest", str(path), "--audio", str(audio), "--folders", str(folders)]) == 2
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
    monkeypatch.setattr(paced_module, "LLM_GAP_S", 0.0)  # no real waits in a test
    path, audio = manifest(tmp_path, "a.wav,in_sez,false,\n")
    folders = folders_csv(tmp_path, ".,S1,quiet,\ns4,S4,noisy,\n")  # no s4 folder
    out = tmp_path / "results.md"
    args = ["--manifest", str(path), "--audio", str(audio), "--folders", str(folders)]
    assert ev.main([*args, "--out", str(out)]) == 1
    report = out.read_text(encoding="utf-8")
    assert "**WRONG**" in report and "| a.wav | S1 | quiet |" in report
    assert "Folders: . = S1 quiet. Skipped (no such folder): s4." in report
    printed = capsys.readouterr().out
    assert "Speech eval: STT saaras:v4" in printed and f"Wrote {out}" in printed
    assert "test-not-a-real-key" not in printed + out.read_text(encoding="utf-8")
    stt._transcripts.extend(["Nahi.", "नहीं"])
    llm._responses.extend([clear(False, "Nahi"), clear(False, "नहीं")])
    path.write_text(HEADER + "a.wav,in_sez,false,\n", encoding="utf-8")  # no S4 row
    folders_csv(tmp_path, ".,S1,quiet,quiet room\n")
    assert ev.main([*args, "--out", str(out)]) == 0
    assert all(pause.__self__.inner is llm for pause in pauses)  # its retries are paced too
    report = out.read_text(encoding="utf-8")
    assert "Folders: . = S1 quiet (quiet room)." in report and "Skipped" not in report
