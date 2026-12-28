"""m4a_seconds on files shaped like real Windows Sound Recorder recordings: no real audio."""

import struct

import pytest

from manzoor_speech.mp4 import m4a_seconds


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
def test_m4a_length(audio, seconds) -> None:
    assert m4a_seconds(audio) == pytest.approx(seconds)


def test_the_old_byte_search_would_read_the_audio_data() -> None:
    audio = recorder_m4a()
    assert audio.find(b"mvhd") < audio.find(b"moov")  # the trap the box walk avoids
    assert m4a_seconds(audio) == pytest.approx(3.413, abs=0.001)


def test_m4a_track_without_media_header_is_skipped() -> None:
    mdhd = media_header(b"mdhd", 0, 8000, 12000, b"\0" * 4)
    audio = box(b"moov", box(b"trak", box(b"tkhd")) + box(b"trak", box(b"mdia", mdhd)))
    assert m4a_seconds(audio) == 1.5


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
def test_unreadable_m4a_length_is_none(audio) -> None:
    assert m4a_seconds(audio) is None
