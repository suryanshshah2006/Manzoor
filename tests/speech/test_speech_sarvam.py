"""Sarvam STT/TTS over httpx.MockTransport: real request building, no network."""

import base64
import json
import socket
from dataclasses import replace

import httpx
import pytest
from pydantic import SecretStr

from manzoor_speech import (
    DEFAULT_STT_MODEL,
    DEFAULT_TTS_MODEL,
    MAX_TTS_CHARS,
    STT_OPTIONS,
    TTS_OPTIONS,
    SarvamSTT,
    SarvamTTS,
    SpeechError,
    base_type,
    silent_wav,
    wav_seconds,
)
from manzoor_speech.sarvam import (
    BASE_URL,
    MAX_DETAIL_CHARS,
    RETRY_WAITS_S,
    TIMEOUT_S,
    error_detail,
)

KEY = "sk-TEST-not-a-real-sarvam-key-321"
WAV = silent_wav(0.5)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


class Server:
    """Scripted responses (status, json body or raw bytes, or an exception); keeps requests."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        status, body = reply
        if isinstance(body, bytes):
            return httpx.Response(status, content=body)
        return httpx.Response(status, json=body)

    def client(self) -> httpx.Client:
        return httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(self))


def stt(server: Server, sleeps: list[float] | None = None) -> SarvamSTT:
    sleep = sleeps.append if sleeps is not None else (lambda s: None)
    return SarvamSTT(SecretStr(KEY), client=server.client(), sleep=sleep)


def tts(server: Server, speaker: str = "", sleeps: list[float] | None = None) -> SarvamTTS:
    sleep = sleeps.append if sleeps is not None else (lambda s: None)
    return SarvamTTS(SecretStr(KEY), speaker=speaker, client=server.client(), sleep=sleep)


def audio_reply(*parts: bytes) -> tuple[int, dict]:
    return 200, {"audios": [base64.b64encode(p).decode() for p in parts]}


# ---- per-language choices --------------------------------------------------------------------


def test_stt_mode_and_language_follow_the_ui_language() -> None:
    assert STT_OPTIONS == {
        "hi": ("hi-IN", "translit"),
        "hi_deva": ("hi-IN", "transcribe"),
        "en": ("en-IN", "transcribe"),
    }


def test_tts_speaks_devanagari_for_both_hindi_uis_and_english_for_en() -> None:
    assert TTS_OPTIONS == {
        "hi": ("hi_deva", "hi-IN"),
        "hi_deva": ("hi_deva", "hi-IN"),
        "en": ("en", "en-IN"),
    }


def test_default_models() -> None:
    assert (DEFAULT_STT_MODEL, DEFAULT_TTS_MODEL) == ("saaras:v4", "bulbul:v4-flash")


# ---- speech-to-text --------------------------------------------------------------------------


def test_stt_sends_the_documented_multipart_request() -> None:
    server = Server((200, {"transcript": "  meri wife ke naam  ", "request_id": "x"}))
    provider = stt(server)
    text = provider.transcribe(WAV, "audio/webm;codecs=opus", "hi-IN", "translit", 3.5)
    assert text == "meri wife ke naam"
    (request,) = server.requests
    assert request.method == "POST" and str(request.url) == f"{BASE_URL}/speech-to-text"
    assert request.headers["api-subscription-key"] == KEY
    assert request.extensions["timeout"]["read"] == TIMEOUT_S
    body = request.content
    assert b'name="file"; filename="answer.webm"' in body and b"Content-Type: audio/webm" in body
    for name, value in (("model", "saaras:v4"), ("mode", "translit"), ("language_code", "hi-IN")):
        assert f'name="{name}"\r\n\r\n{value}\r\n'.encode() in body
    (call,) = provider.calls
    assert (call.provider, call.model, call.kind, call.attempt) == ("sarvam", "saaras:v4", "stt", 1)
    assert call.audio_seconds == 3.5 and call.characters is None and call.cost_inr is None
    assert call.latency_ms >= 0


@pytest.mark.parametrize(
    ("content_type", "filename"),
    [
        ("audio/wav", "answer.wav"),
        ("audio/ogg; codecs=opus", "answer.ogg"),
        ("AUDIO/MPEG", "answer.mp3"),
        ("audio/mp4", "answer.m4a"),  # eval recordings (phone voice memos)
    ],
)
def test_stt_names_the_file_by_its_type(content_type, filename) -> None:
    server = Server((200, {"transcript": "ok"}))
    stt(server).transcribe(WAV, content_type, "en-IN", "transcribe")
    assert f'filename="{filename}"'.encode() in server.requests[0].content


def test_stt_refuses_an_unsupported_type_without_a_call() -> None:
    server = Server()
    with pytest.raises(SpeechError, match="'video/mp4' is not supported"):
        stt(server).transcribe(WAV, "video/mp4", "hi-IN", "translit")
    assert server.requests == []


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ((200, {"request_id": "x"}), "no transcript"),
        ((200, {"transcript": 7}), "no transcript"),
        ((200, b"not json"), "not JSON"),
        ((200, ["a list"]), "not an object"),
    ],
)
def test_stt_bad_bodies_are_errors(reply, message) -> None:
    with pytest.raises(SpeechError, match=message):
        stt(Server(reply)).transcribe(WAV, "audio/wav", "hi-IN", "translit")


@pytest.mark.parametrize("status", [503, 429])
def test_503_and_429_are_retried_after_2_then_5_seconds(status) -> None:
    sleeps: list[float] = []
    server = Server((status, {}), (status, {}), (200, {"transcript": "haan"}))
    provider = stt(server, sleeps)
    assert provider.transcribe(WAV, "audio/wav", "hi-IN", "translit") == "haan"
    assert sleeps == list(RETRY_WAITS_S) == [2.0, 5.0]
    assert [c.attempt for c in provider.calls] == [1, 2, 3]


def priced(call):
    return replace(call, cost_inr=1.25)


def test_only_an_attempt_that_got_200_is_priced() -> None:
    server = Server((503, {}), (200, {"transcript": "haan"}))
    provider = SarvamSTT(SecretStr(KEY), client=server.client(), sleep=lambda s: None, price=priced)
    provider.transcribe(WAV, "audio/wav", "hi-IN", "translit", audio_seconds=0.5)
    assert [(c.attempt, c.cost_inr) for c in provider.calls] == [(1, None), (2, 1.25)]
    assert provider.calls[1].audio_seconds == 0.5


def test_tts_is_priced_and_a_timeout_is_not() -> None:
    server = Server(audio_reply(WAV))
    provider = SarvamTTS(SecretStr(KEY), client=server.client(), price=priced)
    provider.speak("namaste", "hi-IN")
    assert provider.calls[0].characters == 7 and provider.calls[0].cost_inr == 1.25
    timeout = SarvamSTT(
        SecretStr(KEY), client=Server(httpx.ReadTimeout("slow")).client(), price=priced
    )
    with pytest.raises(SpeechError):
        timeout.transcribe(WAV, "audio/wav", "hi-IN", "translit", audio_seconds=0.5)
    assert timeout.calls[0].cost_inr is None


def test_without_price_calls_have_no_cost() -> None:
    provider = stt(Server((200, {"transcript": "haan"})))
    provider.transcribe(WAV, "audio/wav", "hi-IN", "translit", audio_seconds=0.5)
    assert provider.calls[0].cost_inr is None


def test_retries_end_with_an_error_naming_the_status_and_attempts() -> None:
    sleeps: list[float] = []
    provider = stt(Server((503, {}), (503, {}), (503, {"detail": KEY})), sleeps)
    with pytest.raises(SpeechError) as caught:
        provider.transcribe(WAV, "audio/wav", "hi-IN", "translit")
    assert str(caught.value) == "Sarvam STT call failed: HTTP 503 (after 3 attempts): **********"
    assert sleeps == [2.0, 5.0] and len(provider.calls) == 3


@pytest.mark.parametrize("status", [400, 401, 403, 422, 500])
def test_other_statuses_are_not_retried(status) -> None:
    sleeps: list[float] = []
    provider = stt(Server((status, {"error": {"message": f"bad key {KEY}"}})), sleeps)
    with pytest.raises(SpeechError) as caught:
        provider.transcribe(WAV, "audio/wav", "hi-IN", "translit")
    assert str(caught.value) == f"Sarvam STT call failed: HTTP {status}: bad key **********"
    assert sleeps == [] and len(provider.calls) == 1


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        (
            {"error": {"message": "Unsupported audio format", "code": "invalid_request"}},
            "Unsupported audio format | invalid_request",
        ),
        ({"detail": "sample rate\n  too high"}, "sample rate too high"),  # one line
        ({"message": "Bad request", "code": 400}, "Bad request | 400"),
        (
            {"detail": [{"msg": "field required", "input": "SECRET"}, "x", {"msg": 1}]},
            "field required",
        ),  # never the echoed input
        ({"error": "plain"}, ""),  # no message field
        ({"request_id": "r-1", "input": "SECRET"}, ""),
        ({"message": "", "code": True}, ""),
        (["a list"], ""),
        (b"<html>gateway SECRET</html>", ""),  # not JSON: never shown
        ({"message": "x" * 500}, "x" * 199 + "…"),
    ],
)
def test_error_detail_shows_only_sarvams_message(body, detail) -> None:
    response = (
        httpx.Response(400, content=body)
        if isinstance(body, bytes)
        else httpx.Response(400, json=body)
    )
    assert error_detail(response) == detail


def test_stt_error_text_is_short_and_never_has_the_audio() -> None:
    audio = WAV[:44] + b"AUDIO-BYTES-MARKER" + WAV[62:]
    body = {"error": {"message": "Audio could not be decoded " + "y" * 300}}
    provider = stt(Server((400, body)), [])
    with pytest.raises(SpeechError) as caught:
        provider.transcribe(audio, "audio/mpeg", "hi-IN", "translit")
    text = str(caught.value)
    assert text.startswith("Sarvam STT call failed: HTTP 400: Audio could not be decoded yyy")
    assert len(text) == len("Sarvam STT call failed: HTTP 400: ") + MAX_DETAIL_CHARS
    assert "AUDIO-BYTES-MARKER" not in text


def test_tts_error_masks_the_text_sent() -> None:
    said = "Aapka PPOB papa ka ghar hai."
    body = {"detail": f"Text '{said}' contains unsupported characters", "input": said}
    provider = tts(Server((422, body)))
    with pytest.raises(SpeechError) as caught:
        provider.speak(said, "hi-IN")
    assert str(caught.value) == (
        "Sarvam TTS call failed: HTTP 422: Text '[text]' contains unsupported characters"
    )


def test_a_timeout_is_final_at_once_and_names_only_its_type() -> None:
    sleeps: list[float] = []
    provider = stt(Server(httpx.ReadTimeout(f"timed out {KEY}")), sleeps)
    with pytest.raises(SpeechError) as caught:
        provider.transcribe(WAV, "audio/wav", "hi-IN", "translit")
    assert str(caught.value) == "Sarvam STT call failed: ReadTimeout"
    assert sleeps == [] and len(provider.calls) == 1


def test_key_is_scrubbed_should_a_message_ever_contain_it() -> None:
    provider = stt(Server())
    assert provider._scrub(f"x {KEY} y") == "x ********** y"


def test_missing_key_is_refused_before_any_call() -> None:
    with pytest.raises(SpeechError, match="SARVAM_API_KEY is not set"):
        SarvamSTT(SecretStr(""))
    with pytest.raises(SpeechError, match="SARVAM_API_KEY is not set"):
        SarvamTTS(SecretStr(""))


def test_default_client_points_at_sarvam_and_repr_hides_the_key() -> None:
    provider = SarvamSTT(SecretStr(KEY), "saaras:v4")
    assert str(provider._client.base_url).rstrip("/") == BASE_URL
    assert repr(provider) == "SarvamSTT(model='saaras:v4')" and KEY not in repr(provider)
    assert repr(SarvamTTS(SecretStr(KEY))) == "SarvamTTS(model='bulbul:v4-flash')"


def test_base_type_drops_parameters() -> None:
    assert base_type(" Audio/WebM ; codecs=opus") == "audio/webm"


# ---- text-to-speech --------------------------------------------------------------------------


def test_tts_sends_the_documented_json_and_returns_the_wav() -> None:
    server = Server(audio_reply(WAV))
    provider = tts(server)
    assert provider.speak("आपकी दुकान किसकी है?", "hi-IN") == WAV
    (request,) = server.requests
    assert str(request.url) == f"{BASE_URL}/text-to-speech"
    assert request.headers["api-subscription-key"] == KEY
    assert json.loads(request.content) == {
        "text": "आपकी दुकान किसकी है?",
        "language_code": "hi-IN",
        "model": "bulbul:v4-flash",
    }
    (call,) = provider.calls
    assert call.kind == "tts" and call.characters == len("आपकी दुकान किसकी है?")
    assert call.audio_seconds is None


def test_tts_sends_the_speaker_only_when_set() -> None:
    server = Server(audio_reply(WAV))
    tts(server, speaker="test-voice").speak("Hello", "en-IN")
    assert json.loads(server.requests[0].content)["speaker"] == "test-voice"


def test_tts_joins_several_audio_parts_into_one_wav() -> None:
    joined = tts(Server(audio_reply(silent_wav(0.25), silent_wav(0.5)))).speak("Hi", "en-IN")
    assert wav_seconds(joined) == pytest.approx(0.75)


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ((200, {}), "no audio"),
        ((200, {"audios": []}), "no audio"),
        ((200, {"audios": [3]}), "no audio"),
        ((200, {"audios": "abc"}), "no audio"),
        ((200, {"audios": ["***not base64***"]}), "not base64 WAV"),
        (audio_reply(b"RIFF but not a wav", b"x"), "not base64 WAV"),
    ],
)
def test_tts_bad_audio_is_an_error(reply, message) -> None:
    with pytest.raises(SpeechError, match=message):
        tts(Server(reply)).speak("Hi", "en-IN")


@pytest.mark.parametrize(
    ("text", "message"), [("  ", "empty"), ("x" * (MAX_TTS_CHARS + 1), "too long")]
)
def test_tts_refuses_text_sarvam_would_refuse_without_a_call(text, message) -> None:
    server = Server()
    with pytest.raises(SpeechError, match=message):
        tts(server).speak(text, "en-IN")
    assert server.requests == []


def test_tts_accepts_exactly_the_maximum_length() -> None:
    assert tts(Server(audio_reply(WAV))).speak("x" * MAX_TTS_CHARS, "en-IN") == WAV


def test_tts_retries_like_stt() -> None:
    sleeps: list[float] = []
    provider = tts(Server((429, {}), audio_reply(WAV)), sleeps=sleeps)
    assert provider.speak("Hi", "en-IN") == WAV
    assert sleeps == [2.0] and [c.attempt for c in provider.calls] == [1, 2]
