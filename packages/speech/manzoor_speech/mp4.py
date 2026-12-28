"""Length of an MP4 / M4A audio file (standard library only), e.g. a phone or Windows Sound
Recorder voice memo. Read from the box structure, never by searching for the bytes "mvhd":
those can also occur inside the audio data, which Windows Sound Recorder writes before moov.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator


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
