"""Sarvam realtime STT with a fake WebSocket: request building, events, errors. No network."""

import asyncio
import json
import socket

import pytest
from pydantic import SecretStr
from websockets.datastructures import Headers
from websockets.exceptions import (
    ConnectionClosedError,
    ConnectionClosedOK,
    InvalidStatus,
    InvalidURI,
)
from websockets.frames import Close
from websockets.http11 import Response

from manzoor_speech import (
    END,
    REALTIME_URL,
    FakeRealtimeSTT,
    SarvamRealtimeSTT,
    SpeechError,
    StreamEvent,
    chunks,
    parse_event,
    silent_wav,
    wav_to_stream_pcm,
)
from manzoor_speech.realtime import OPEN_TIMEOUT_S

KEY = "sk-TEST-not-a-real-sarvam-key-stream"


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Loopback only: asyncio's event loop on Windows uses a loopback socket pair."""
    real_connect = socket.socket.connect

    def connect(sock, address):
        if not (isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}):
            raise AssertionError("tests must not touch the network")
        return real_connect(sock, address)

    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "create_connection", refuse)


def run(coro):
    return asyncio.run(coro)


def closed(ok: bool):
    frame = Close(1000 if ok else 1011, "")
    return ConnectionClosedOK(frame, None) if ok else ConnectionClosedError(frame, None)


class FakeSocket:
    """Scripted server messages (str, bytes or an exception to raise from recv)."""

    def __init__(self, *messages, send_error=None, close_error=None) -> None:
        self.messages = list(messages)
        self.sent: list[bytes] = []
        self.send_error = send_error
        self.close_error = close_error
        self.closed = False
        self.close_code = None

    async def send(self, data):
        if self.send_error is not None:
            raise self.send_error
        self.sent.append(data)

    async def recv(self):
        if not self.messages:
            raise closed(True)
        message = self.messages.pop(0)
        if isinstance(message, Exception):
            raise message
        return message

    async def close(self, code=1000):
        self.closed = True
        self.close_code = code
        if self.close_error is not None:
            raise self.close_error


class Connector:
    def __init__(self, socket=None, error=None) -> None:
        self.socket = socket or FakeSocket()
        self.error = error
        self.calls = []

    async def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error is not None:
            raise self.error
        return self.socket


def provider(connector, **kwargs) -> SarvamRealtimeSTT:
    return SarvamRealtimeSTT(SecretStr(KEY), connect=connector, **kwargs)


def ev(kind, **fields) -> str:
    return json.dumps({"type": kind, **fields})


async def collect(stream) -> list[StreamEvent]:
    return [event async for event in stream.events()]


# ---- parse_event -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (ev("transcript.partial", transcript="meri"), StreamEvent("transcript.partial", "meri")),
        (ev("transcript.final", text="haan"), StreamEvent("transcript.final", "haan")),
        (
            json.dumps({"event": "transcript.final", "data": {"transcript": "ji"}}),
            StreamEvent("transcript.final", "ji"),
        ),
        (ev("session.end", audio_duration_s=2), StreamEvent("session.end", audio_duration_s=2.0)),
        (
            ev("error", code=4001, is_fatal=True, message="bad audio"),
            StreamEvent("error", code="4001", is_fatal=True, message="bad audio"),
        ),
        (ev("error", is_fatal="yes", message=5), StreamEvent("error")),
        (ev("vad.speech_start", transcript=7, data=[1]), StreamEvent("vad.speech_start")),
    ],
)
def test_parse_event(raw, expected) -> None:
    assert parse_event(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [("not json", "not JSON"), ("[1]", "not an object"), ('{"data": {}}', "without a type")],
)
def test_parse_event_refuses_unusable_messages(raw, message) -> None:
    with pytest.raises(SpeechError, match=message):
        parse_event(raw)


# ---- opening ---------------------------------------------------------------------------------


def test_open_sends_the_documented_query_and_the_key_in_a_header_only() -> None:
    connector = Connector()
    realtime = provider(connector, params={"stream_type": "test"})
    run(realtime.open("hi-IN", "translit"))
    ((url, kwargs),) = connector.calls
    assert url == (
        f"{REALTIME_URL}?language_code=hi-IN&model=saaras%3Av4&mode=translit&stream_type=test"
    )
    assert KEY not in url
    assert kwargs["additional_headers"] == {"api-subscription-key": KEY}
    assert kwargs["open_timeout"] == OPEN_TIMEOUT_S
    assert repr(realtime) == "SarvamRealtimeSTT(model='saaras:v4')"


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (InvalidStatus(Response(403, "Forbidden", Headers(), KEY.encode())), "HTTP 403"),
        (OSError("no route"), "connection failed: OSError"),
        (TimeoutError(), "connection failed: TimeoutError"),
        (InvalidURI("x", KEY), "connection failed: InvalidURI"),
    ],
)
def test_open_failures_name_only_the_status_or_type(error, message) -> None:
    with pytest.raises(SpeechError, match=message) as caught:
        run(provider(Connector(error=error)).open("hi-IN", "translit"))
    assert KEY not in str(caught.value)


def test_missing_key_is_refused() -> None:
    with pytest.raises(SpeechError, match="SARVAM_API_KEY is not set"):
        SarvamRealtimeSTT(SecretStr(""))


def test_default_connect_is_websockets() -> None:
    from websockets.asyncio.client import connect

    assert SarvamRealtimeSTT(SecretStr(KEY))._connect is connect


# ---- streaming -------------------------------------------------------------------------------


def test_audio_finish_events_and_the_billing_record() -> None:
    socket_ = FakeSocket(
        ev("session.begin"),
        b"\x00binary",
        ev("transcript.partial", transcript="meri"),
        ev("transcript.final", transcript="meri wife"),
        ev("transcript.final", transcript="ke naam"),
        ev("session.end", audio_duration_s=2.5),
    )
    raw: list = []
    realtime = provider(Connector(socket_), on_raw=raw.append)

    async def go():
        stream = await realtime.open("hi-IN", "translit")
        await stream.send_audio(b"\1\0" * 1600)
        await stream.finish()
        events = await collect(stream)
        await stream.close()
        return stream, events

    stream, events = run(go())
    assert [e.type for e in events] == [
        "session.begin",
        "transcript.partial",
        "transcript.final",
        "transcript.final",
        "session.end",
    ]
    assert len(raw) == 6 and raw[1] == b"\x00binary"  # the smoke test sees binary too
    assert stream.sent_bytes == 3200 and stream.billed_seconds == 2.5
    assert socket_.sent[1:] == ['{"event": "end"}']  # a text frame; no trailing silence
    (call,) = realtime.calls
    assert (call.kind, call.audio_seconds, call.model) == ("stt_stream", 2.5, "saaras:v4")
    assert call.latency_ms >= 0 and socket_.closed and socket_.close_code == 1000
    assert call.cost_inr is None  # no price given


def test_a_finished_session_is_priced_from_the_billed_seconds() -> None:
    from manzoor_api.pricing import Pricing

    def session(*events):
        realtime = provider(Connector(FakeSocket(*events)), price=Pricing().speech)

        async def go():
            stream = await realtime.open("hi-IN", "translit")
            await stream.finish()
            await collect(stream)
            await stream.close()

        run(go())
        return realtime.calls[0]

    billed = session(
        ev("transcript.final", transcript="nahi"), ev("session.end", audio_duration_s=6)
    )
    assert billed.cost_inr == pytest.approx(6 / 60 * 0.49)
    unbilled = session(ev("transcript.final", transcript="nahi"))  # closed without session.end
    assert unbilled.audio_seconds is None and unbilled.cost_inr is None


def test_finish_with_flush_sends_flush_then_end() -> None:
    socket_ = FakeSocket()
    realtime = provider(Connector(socket_))

    async def go():
        stream = await realtime.open("hi-IN", "translit")
        await stream.finish(flush=True)

    run(go())
    assert socket_.sent == ['{"event": "flush"}', '{"event": "end"}']


def test_a_final_before_finish_does_not_count_as_latency() -> None:
    socket_ = FakeSocket(ev("transcript.final", transcript="a"))
    realtime = provider(Connector(socket_))

    async def go():
        stream = await realtime.open("hi-IN", "translit")
        await collect(stream)
        await stream.close()
        return stream

    stream = run(go())
    assert stream._final_latency_ms is None and realtime.calls[0].audio_seconds is None


def test_an_abnormal_close_is_an_error() -> None:
    realtime = provider(Connector(FakeSocket(ev("session.begin"), closed(False))))

    async def go():
        stream = await realtime.open("hi-IN", "translit")
        await collect(stream)

    with pytest.raises(SpeechError, match="closed: ConnectionClosedError"):
        run(go())


def test_a_failed_send_is_an_error() -> None:
    realtime = provider(Connector(FakeSocket(send_error=closed(False))))

    async def go():
        stream = await realtime.open("hi-IN", "translit")
        await stream.send_audio(b"\0\0")

    with pytest.raises(SpeechError, match="send failed"):
        run(go())


def test_close_on_a_socket_already_gone_still_records() -> None:
    realtime = provider(Connector(FakeSocket(close_error=closed(False))))

    async def go():
        stream = await realtime.open("hi-IN", "translit")
        await stream.close()

    run(go())
    assert len(realtime.calls) == 1


# ---- fake ------------------------------------------------------------------------------------


def test_fake_realtime_scripts_by_frame_and_finish() -> None:
    final = StreamEvent("transcript.final", "haan")
    fake = FakeRealtimeSTT(
        on_open=[StreamEvent("session.begin")],
        on_frame={1: [StreamEvent("transcript.partial", "ha")]},
        on_finish=[final, StreamEvent("session.end", audio_duration_s=1.0), END],
    )

    async def go():
        stream = await fake.open("hi-IN", "translit")
        await stream.send_audio(b"\0\0")
        await stream.send_audio(b"\0\0\0\0")
        await stream.finish()
        events = await collect(stream)
        await stream.close()
        return stream, events

    stream, events = run(go())
    assert [e.type for e in events] == [
        "session.begin",
        "transcript.partial",
        "transcript.final",
        "session.end",
    ]
    assert (stream.frames, stream.sent_bytes, stream.finished, stream.closed) == (2, 6, True, True)
    assert not stream.flushed
    assert fake.opened == [("hi-IN", "translit")] and fake.calls[0].audio_seconds == 1.0


def test_fake_realtime_errors() -> None:
    with pytest.raises(SpeechError, match="down"):
        run(FakeRealtimeSTT(open_error=SpeechError("down")).open("hi-IN", "translit"))
    fake = FakeRealtimeSTT(on_open=[SpeechError("broke")])

    async def go():
        await collect(await fake.open("hi-IN", "translit"))

    with pytest.raises(SpeechError, match="broke"):
        run(go())


# ---- PCM -------------------------------------------------------------------------------------


def _wav(rate: int, channels: int, samples: list[int], width: int = 2) -> bytes:
    import io
    import struct
    import wave

    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(width)
        writer.setframerate(rate)
        if width == 2:
            writer.writeframes(struct.pack(f"<{len(samples)}h", *samples))
        else:
            writer.writeframes(bytes(samples))
    return out.getvalue()


def test_pcm_at_16_khz_passes_through() -> None:
    assert wav_to_stream_pcm(_wav(16000, 1, [1, -2, 3])) == b"\x01\x00\xfe\xff\x03\x00"


def test_pcm_is_resampled_and_mixed_to_mono() -> None:
    import struct

    pcm = wav_to_stream_pcm(_wav(8000, 2, [100, 300, 400, 600]))  # two stereo frames
    assert struct.unpack("<3h", pcm) == (200, 350, 500)  # 8 -> 16 kHz, interpolated
    assert len(wav_to_stream_pcm(silent_wav(1.0, rate=24000))) == 2 * 16000


def test_pcm_conversion_refuses_what_it_cannot_read() -> None:
    with pytest.raises(ValueError, match="not a readable WAV"):
        wav_to_stream_pcm(b"junk")
    with pytest.raises(ValueError, match="only 16-bit"):
        wav_to_stream_pcm(_wav(16000, 1, [1, 2], width=1))


def test_chunks() -> None:
    assert chunks(b"abcdefg", 3) == [b"abc", b"def", b"g"]
    assert [len(c) for c in chunks(b"\0" * 7000)] == [3200, 3200, 600]
