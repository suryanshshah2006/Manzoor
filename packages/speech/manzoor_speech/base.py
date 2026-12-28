"""The interfaces every speech call goes through, and the per-language choices."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

SpeechKind = Literal["stt", "tts", "stt_stream"]

# UI language -> (Sarvam language_code, STT mode). Hinglish speech is transliterated into
# Roman script (what the hi UI shows); the Devanagari and English UIs get a plain transcript.
STT_OPTIONS: dict[str, tuple[str, str]] = {
    "hi": ("hi-IN", "translit"),
    "hi_deva": ("hi-IN", "transcribe"),
    "en": ("en-IN", "transcribe"),
}
# UI language -> (messages.yaml language to speak, Sarvam language_code). Hindi is always
# spoken from the Devanagari text: TTS reads native script best.
TTS_OPTIONS: dict[str, tuple[str, str]] = {
    "hi": ("hi_deva", "hi-IN"),
    "hi_deva": ("hi_deva", "hi-IN"),
    "en": ("en", "en-IN"),
}
MAX_TTS_CHARS = 2_500  # Sarvam text-to-speech accepts 1 to 2500 characters


class SpeechError(RuntimeError):
    """A speech call failed. Its message never contains an API key, audio or a transcript."""


@dataclass(frozen=True)
class SpeechCall:
    """One call, for latency and usage reporting. Audio and text are never stored here."""

    provider: str
    model: str
    kind: SpeechKind
    latency_ms: float
    audio_seconds: float | None = None  # STT: length of the audio sent, when known
    characters: int | None = None  # TTS: characters sent
    cost_inr: float | None = None  # None until prices are configured
    attempt: int = 1  # 1 for the first try; retries of the same request count up


class SpeechToText(Protocol):
    def transcribe(
        self,
        audio: bytes,
        content_type: str,
        language_code: str,
        mode: str,
        audio_seconds: float | None = None,
    ) -> str:
        """The transcript of audio (may be empty). Raises SpeechError."""
        ...  # pragma: no cover - protocol


class TextToSpeech(Protocol):
    def speak(self, text: str, language_code: str) -> bytes:
        """WAV audio of text. Raises SpeechError."""
        ...  # pragma: no cover - protocol


def check_tts_text(text: str) -> None:
    """Refuse text Sarvam would refuse, before any network call."""
    if not text.strip():
        raise SpeechError("Nothing to speak: the text is empty")
    if len(text) > MAX_TTS_CHARS:
        raise SpeechError(f"Text too long to speak: {len(text)} characters (max {MAX_TTS_CHARS})")
