"""Manzoor speech providers: speech-to-text and text-to-speech behind two small interfaces
(SpeechToText.transcribe, TextToSpeech.speak), Sarvam AI for real calls, fakes for tests."""

from manzoor_speech.base import (
    MAX_TTS_CHARS,
    STT_OPTIONS,
    TTS_OPTIONS,
    SpeechCall,
    SpeechError,
    SpeechToText,
    TextToSpeech,
)
from manzoor_speech.fake import FakeSTT, FakeTTS, silent_wav
from manzoor_speech.sarvam import (
    DEFAULT_STT_MODEL,
    DEFAULT_TTS_MODEL,
    SUPPORTED_AUDIO_TYPES,
    SarvamSTT,
    SarvamTTS,
    base_type,
)
from manzoor_speech.wav import WAV_TYPES, join_wavs, wav_seconds

__all__ = [
    "DEFAULT_STT_MODEL",
    "DEFAULT_TTS_MODEL",
    "MAX_TTS_CHARS",
    "STT_OPTIONS",
    "SUPPORTED_AUDIO_TYPES",
    "TTS_OPTIONS",
    "WAV_TYPES",
    "FakeSTT",
    "FakeTTS",
    "SarvamSTT",
    "SarvamTTS",
    "SpeechCall",
    "SpeechError",
    "SpeechToText",
    "TextToSpeech",
    "base_type",
    "join_wavs",
    "silent_wav",
    "wav_seconds",
]
