"""Sarvam AI speech-to-text and text-to-speech over plain HTTP (httpx, no SDK).

Checked against docs.sarvam.ai on 28 Dec 2026 (verified against the live API only by
tools/speech_smoke.py):
- STT: POST https://api.sarvam.ai/speech-to-text, header api-subscription-key, multipart
  field "file", form fields model, mode, language_code; at most 30 s of audio; the JSON
  response has "transcript".
- TTS: POST https://api.sarvam.ai/text-to-speech, same header, JSON {text (1-2500 chars),
  language_code, model, optional speaker}; the response has "audios", a list of base64
  strings (WAV by default).

Retries: like GeminiProvider, a 503 or 429 is retried after 2 s, then once more after 5 s;
nothing else is retried (no other status, no timeout). Each attempt keeps the 20 s timeout
and is recorded as one SpeechCall; price(call), if given, fills in the cost of an attempt
that got HTTP 200 (a failed attempt is left unpriced). Errors carry the HTTP status and
Sarvam's own error message (see error_detail), never the key, the audio or the text sent.
Callers log them (server log, terminal); they never go to the browser.
"""

from __future__ import annotations

import base64
import binascii
import time
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import SecretStr

from manzoor_speech.base import SpeechCall, SpeechError, SpeechKind, check_tts_text
from manzoor_speech.wav import join_wavs

BASE_URL = "https://api.sarvam.ai"
TIMEOUT_S = 20.0
RETRY_WAITS_S = (2.0, 5.0)  # waits before the 2nd and 3rd attempt, on 503 or 429 only
MAX_ATTEMPTS = 1 + len(RETRY_WAITS_S)
RETRYABLE = frozenset({429, 503})
MAX_DETAIL_CHARS = 200
_MESSAGE_KEYS = ("message", "detail", "code")  # Sarvam's error fields: nothing else is shown
DEFAULT_STT_MODEL = "saaras:v4"
DEFAULT_TTS_MODEL = "bulbul:v4-flash"
_EXTENSIONS = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/vnd.wave": "wav",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
}
SUPPORTED_AUDIO_TYPES = frozenset(_EXTENSIONS)  # what the web upload accepts
# Also sent by SarvamSTT, for tools/eval_speech.py recordings (phone voice memos). Sarvam's
# REST STT lists m4a among its formats (docs.sarvam.ai, 28 Dec 2026; unverified live).
_EVAL_EXTENSIONS = {"audio/mp4": "m4a", "audio/x-m4a": "m4a"}


def base_type(content_type: str) -> str:
    """'audio/webm;codecs=opus' -> 'audio/webm'."""
    return content_type.split(";", 1)[0].strip().lower()


def error_detail(response: httpx.Response, hide: str = "") -> str:
    """Sarvam's error message from a failed response, at most MAX_DETAIL_CHARS, or "".

    Only the message fields of a JSON body are used: {"error": {"message", "code"}},
    {"detail": ...} or {"message": ...}; a list of details gives each one's "msg". Any other
    field (an echoed "input", say) and any non-JSON body are left out, so the audio or the
    text sent cannot come back through here. `hide`, if it appears, is masked as well.
    """
    try:
        data = response.json()
    except ValueError:
        return ""
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        data = data["error"]
    if not isinstance(data, dict):
        return ""
    parts = []
    for key in _MESSAGE_KEYS:
        value = data.get(key)
        if isinstance(value, str | int) and not isinstance(value, bool) and str(value).strip():
            parts.append(str(value).strip())
        elif isinstance(value, list):  # FastAPI-style validation errors
            parts += [
                item["msg"]
                for item in value
                if isinstance(item, dict) and isinstance(item.get("msg"), str)
            ]
    text = " ".join(" | ".join(parts).split())  # one line
    if hide.strip():
        text = text.replace(hide.strip(), "[text]")
    if len(text) > MAX_DETAIL_CHARS:
        text = text[: MAX_DETAIL_CHARS - 1] + "…"
    return text


class _Sarvam:
    """One HTTP client, the key header, bounded retries and per-attempt records."""

    name = "sarvam"
    kind: SpeechKind

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        price: Callable[[SpeechCall], SpeechCall] | None = None,
    ) -> None:
        """client: tests pass one on an httpx.MockTransport. sleep: tests skip the waits.
        price: returns the call with its cost filled in (manzoor_api.pricing)."""
        if not api_key.get_secret_value():
            raise SpeechError("SARVAM_API_KEY is not set")
        self._api_key = api_key
        self.model = model
        self._client = client if client is not None else httpx.Client(base_url=BASE_URL)
        self._sleep = sleep
        self._price = price
        self.calls: list[SpeechCall] = []

    def __repr__(self) -> str:
        return f"{type(self).__name__}(model={self.model!r})"

    def _post(
        self, path: str, usage: dict[str, Any], hide: str = "", **request: Any
    ) -> dict[str, Any]:
        """hide: the request text (TTS), masked if Sarvam's error message repeats it."""
        headers = {"api-subscription-key": self._api_key.get_secret_value()}
        what = f"Sarvam {self.kind.upper()}"
        waits = iter(RETRY_WAITS_S)
        attempt = 1
        while True:
            start = time.perf_counter()
            try:
                response = self._client.post(path, headers=headers, timeout=TIMEOUT_S, **request)
            except httpx.HTTPError as exc:  # timeout, connection: final at once
                self._record(start, usage, attempt)
                raise SpeechError(
                    self._scrub(f"{what} call failed: {type(exc).__name__}")
                ) from None
            self._record(start, usage, attempt, billed=response.status_code == 200)
            if response.status_code == 200:
                break
            wait = next(waits, None) if response.status_code in RETRYABLE else None
            if wait is None:
                tries = f" (after {attempt} attempts)" if attempt > 1 else ""
                detail = error_detail(response, hide)
                raise SpeechError(
                    self._scrub(
                        f"{what} call failed: HTTP {response.status_code}{tries}"
                        + (f": {detail}" if detail else "")
                    )
                )
            self._sleep(wait)
            attempt += 1
        try:
            data = response.json()
        except ValueError:
            raise SpeechError(f"{what} returned a body that is not JSON") from None
        if not isinstance(data, dict):
            raise SpeechError(f"{what} returned JSON that is not an object")
        return data

    def _record(
        self, start: float, usage: dict[str, Any], attempt: int, billed: bool = False
    ) -> None:
        call = SpeechCall(
            provider=self.name,
            model=self.model,
            kind=self.kind,
            latency_ms=(time.perf_counter() - start) * 1000,
            attempt=attempt,
            **usage,
        )
        self.calls.append(call if not billed or self._price is None else self._price(call))

    def _scrub(self, text: str) -> str:
        return text.replace(self._api_key.get_secret_value(), "**********")


class SarvamSTT(_Sarvam):
    kind: SpeechKind = "stt"

    def __init__(self, api_key: SecretStr, model: str = DEFAULT_STT_MODEL, **kwargs: Any) -> None:
        super().__init__(api_key, model, **kwargs)

    def transcribe(
        self,
        audio: bytes,
        content_type: str,
        language_code: str,
        mode: str,
        audio_seconds: float | None = None,
    ) -> str:
        kind = base_type(content_type)
        extension = _EXTENSIONS.get(kind) or _EVAL_EXTENSIONS.get(kind)
        if extension is None:
            raise SpeechError(f"Audio type {kind!r} is not supported")
        data = self._post(
            "/speech-to-text",
            {"audio_seconds": audio_seconds},
            files={"file": (f"answer.{extension}", audio, kind)},
            data={"model": self.model, "mode": mode, "language_code": language_code},
        )
        transcript = data.get("transcript")
        if not isinstance(transcript, str):
            raise SpeechError("Sarvam STT returned no transcript")
        return transcript.strip()


class SarvamTTS(_Sarvam):
    kind: SpeechKind = "tts"

    def __init__(
        self,
        api_key: SecretStr,
        model: str = DEFAULT_TTS_MODEL,
        speaker: str = "",
        **kwargs: Any,
    ) -> None:
        """speaker: empty means the API's default voice."""
        super().__init__(api_key, model, **kwargs)
        self.speaker = speaker

    def speak(self, text: str, language_code: str) -> bytes:
        check_tts_text(text)
        body = {"text": text, "language_code": language_code, "model": self.model}
        if self.speaker:
            body["speaker"] = self.speaker
        data = self._post("/text-to-speech", {"characters": len(text)}, hide=text, json=body)
        audios = data.get("audios")
        if not (isinstance(audios, list) and audios and all(isinstance(a, str) for a in audios)):
            raise SpeechError("Sarvam TTS returned no audio")
        try:
            return join_wavs([base64.b64decode(a, validate=True) for a in audios])
        except (binascii.Error, ValueError):
            raise SpeechError("Sarvam TTS returned audio that is not base64 WAV") from None
