"""Manzoor speech providers: speech-to-text and text-to-speech behind two small interfaces
(SpeechToText.transcribe, TextToSpeech.speak, RealtimeSTT.open for live transcription),
Sarvam AI for real calls, fakes for tests."""

from manzoor_speech.base import (
    MAX_TTS_CHARS,
    STT_OPTIONS,
    TTS_OPTIONS,
    SpeechCall,
    SpeechError,
    SpeechToText,
    TextToSpeech,
)
from manzoor_speech.fake import END, FakeRealtimeSTT, FakeStream, FakeSTT, FakeTTS, silent_wav
from manzoor_speech.pcm import BYTES_PER_SECOND, CHUNK_BYTES, STREAM_RATE, chunks, wav_to_stream_pcm
from manzoor_speech.realtime import (
    REALTIME_URL,
    RealtimeStream,
    RealtimeSTT,
    SarvamRealtimeSTT,
    StreamEvent,
    parse_event,
)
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
    "BYTES_PER_SECOND",
    "CHUNK_BYTES",
    "END",
    "REALTIME_URL",
    "STREAM_RATE",
    "FakeRealtimeSTT",
    "FakeStream",
    "RealtimeSTT",
    "RealtimeStream",
    "SarvamRealtimeSTT",
    "StreamEvent",
    "chunks",
    "parse_event",
    "wav_to_stream_pcm",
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
