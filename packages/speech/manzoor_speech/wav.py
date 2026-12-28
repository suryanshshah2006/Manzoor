"""Small WAV helpers (standard library only)."""

from __future__ import annotations

import io
import wave

WAV_TYPES = frozenset({"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave"})


def wav_seconds(audio: bytes) -> float:
    """Length of a WAV file in seconds. Raises ValueError if it is not a readable WAV."""
    try:
        with wave.open(io.BytesIO(audio), "rb") as reader:
            rate = reader.getframerate()
            if rate <= 0:
                raise ValueError("WAV with no frame rate")
            return reader.getnframes() / rate
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"not a readable WAV file: {exc}") from None


def join_wavs(parts: list[bytes]) -> bytes:
    """One WAV from several with the same format. Raises ValueError otherwise."""
    if len(parts) == 1:
        return parts[0]
    out = io.BytesIO()
    params = None
    frames = []
    try:
        for part in parts:
            with wave.open(io.BytesIO(part), "rb") as reader:
                these = reader.getparams()[:3]  # channels, sample width, frame rate
                if params is not None and these != params:
                    raise ValueError("WAV parts have different formats")
                params = these
                frames.append(reader.readframes(reader.getnframes()))
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"not a readable WAV file: {exc}") from None
    assert params is not None  # parts is not empty: Sarvam returned at least one
    with wave.open(out, "wb") as writer:
        writer.setnchannels(params[0])
        writer.setsampwidth(params[1])
        writer.setframerate(params[2])
        writer.writeframes(b"".join(frames))
    return out.getvalue()
