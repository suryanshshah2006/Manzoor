"""PCM helpers for streaming: Sarvam realtime STT takes mono 16-bit linear PCM at 16 kHz."""

from __future__ import annotations

import io
import struct
import wave

STREAM_RATE = 16_000
BYTES_PER_SECOND = STREAM_RATE * 2  # mono, 16-bit
CHUNK_BYTES = BYTES_PER_SECOND // 10  # ~100 ms: 3200 bytes


def wav_to_stream_pcm(audio: bytes) -> bytes:
    """Mono 16 kHz PCM16 from a 16-bit WAV of any rate and channel count (channels are
    averaged; the rate is changed by linear interpolation). Raises ValueError otherwise."""
    try:
        with wave.open(io.BytesIO(audio), "rb") as reader:
            channels, width, rate = (
                reader.getnchannels(),
                reader.getsampwidth(),
                reader.getframerate(),
            )
            raw = reader.readframes(reader.getnframes())
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"not a readable WAV file: {exc}") from None
    if width != 2 or rate <= 0:
        raise ValueError("only 16-bit WAV with a frame rate can be streamed")
    samples = struct.unpack(f"<{len(raw) // 2}h", raw[: len(raw) // 2 * 2])
    mono = [sum(samples[i : i + channels]) / channels for i in range(0, len(samples), channels)]
    if rate == STREAM_RATE:
        out = mono
    else:
        step = rate / STREAM_RATE
        out = []
        position = 0.0
        while position <= len(mono) - 1:
            i = int(position)
            frac = position - i
            nxt = mono[i + 1] if i + 1 < len(mono) else mono[i]
            out.append(mono[i] + (nxt - mono[i]) * frac)
            position += step
    return struct.pack(f"<{len(out)}h", *(max(-32768, min(32767, round(v))) for v in out))


def chunks(pcm: bytes, size: int = CHUNK_BYTES) -> list[bytes]:
    """pcm cut into frames of `size` bytes (the last one may be shorter)."""
    return [pcm[i : i + size] for i in range(0, len(pcm), size)]
