"""JSON API for the local web demo. Synthetic data only; sessions live in memory.

Every text in a response comes from messages.yaml (via the agents) or from the engine; the UI
adds no legal wording. Answer and notice text is never logged, and the LLM key never appears
in a response: provider errors are reported by type only.

Voice: an audio answer is transcribed and then goes down exactly the same path as a typed
answer. Audio is held in memory for that one request only and never written or logged; the
transcript is treated like typed text (kept in the session only as the answer, never logged).
Text-to-speech reads out only messages.yaml texts: the current question, or the upload card
title and the plain names of the documents to upload. Never the reply letter.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from manzoor_agents import (
    Asked,
    Escalation,
    Finished,
    IntakeAgent,
    NoticeEscalation,
    NoticeRead,
    ServiceUnavailable,
    draft_reply,
    read_notice,
    rejection_reason,
    render_notice,
)
from manzoor_agents.llm import GeminiProvider, LLMError, LLMProvider
from manzoor_api.pricing import Pricing
from manzoor_api.sessions import Session, SessionStore
from manzoor_api.settings import Settings, get_settings
from manzoor_api.speech_cache import AudioCache
from manzoor_api.voice_stream import BadFrame, Relay
from manzoor_rules import JOURNEYS_DIR, Decision, Journey, Messages, Status, load_journey
from manzoor_rules import load_messages as _load_messages
from manzoor_speech import (
    STT_OPTIONS,
    SUPPORTED_AUDIO_TYPES,
    TTS_OPTIONS,
    WAV_TYPES,
    RealtimeSTT,
    SarvamRealtimeSTT,
    SarvamSTT,
    SarvamTTS,
    SpeechError,
    SpeechToText,
    TextToSpeech,
    base_type,
    wav_seconds,
)

log = logging.getLogger("manzoor_api")

PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
SAMPLE_NOTICE = (
    Path(__file__).resolve().parents[3]
    / "tests"
    / "fixtures"
    / "notices"
    / "06_ramesh_three_demands.txt"
)
MAX_ANSWER_CHARS = 1_000
MAX_NOTICE_CHARS = 10_000
MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_AUDIO_SECONDS = 25.0
SPEECH_SETUP = "Set SARVAM_API_KEY in .env, then restart the server."
FAKE_PROVIDER = (
    "LLM_PROVIDER is 'fake', so there is no model to read answers. "
    "Set LLM_PROVIDER=gemini and LLM_API_KEY in .env, then restart the server."
)
Lang = Literal["hi", "hi_deva", "en"]

router = APIRouter(prefix="/api")
_STORE = SessionStore()
_AUDIO_CACHE = AudioCache()


class ManzoorError(HTTPException):
    """An error this API raises on purpose. main.py marks its JSON body "source": "manzoor",
    so the page can tell our texts from a framework 404/405/500 and show the right one."""


# ---- dependencies (overridden in tests) ----------------------------------------------------


@lru_cache(maxsize=1)
def get_pack() -> tuple[Journey, Messages]:
    journey = load_journey(PACK)
    return journey, _load_messages(PACK, journey)


def get_store() -> SessionStore:
    return _STORE


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> LLMProvider:
    if settings.llm_provider != "gemini":
        raise ManzoorError(503, FAKE_PROVIDER)
    try:
        return GeminiProvider(
            settings.llm_api_key,
            settings.llm_model,
            thinking_level=settings.llm_thinking_level,
            price=Pricing(settings.usd_inr).llm,
        )
    except LLMError as exc:  # e.g. "LLM_API_KEY is not set"; never contains the key
        raise ManzoorError(503, f"Cannot use the LLM: {exc}") from None


def get_stt(settings: Annotated[Settings, Depends(get_settings)]) -> SpeechToText:
    try:
        return SarvamSTT(settings.sarvam_api_key, settings.sarvam_stt_model, price=Pricing().speech)
    except SpeechError as exc:  # "SARVAM_API_KEY is not set"; never contains the key
        raise ManzoorError(503, f"Cannot use speech: {exc}. {SPEECH_SETUP}") from None


def get_realtime(settings: Annotated[Settings, Depends(get_settings)]) -> RealtimeSTT | None:
    """None when speech is not set up: the voice stream then tells the browser to fall back."""
    try:
        return SarvamRealtimeSTT(
            settings.sarvam_api_key,
            settings.sarvam_stt_model,
            settings.stream_params(),
            price=Pricing().speech,
        )
    except SpeechError:
        return None


def get_audio_cache() -> AudioCache:
    return _AUDIO_CACHE


def get_tts(settings: Annotated[Settings, Depends(get_settings)]) -> TextToSpeech:
    try:
        return SarvamTTS(
            settings.sarvam_api_key,
            settings.sarvam_tts_model,
            settings.sarvam_tts_speaker,
            price=Pricing().speech,
        )
    except SpeechError as exc:
        raise ManzoorError(503, f"Cannot use speech: {exc}. {SPEECH_SETUP}") from None


Pack = Annotated[tuple[Journey, Messages], Depends(get_pack)]
LLM = Annotated[LLMProvider, Depends(get_llm)]
STT = Annotated[SpeechToText, Depends(get_stt)]
TTS = Annotated[TextToSpeech, Depends(get_tts)]
Realtime = Annotated[RealtimeSTT | None, Depends(get_realtime)]
Cache = Annotated[AudioCache, Depends(get_audio_cache)]
Store = Annotated[SessionStore, Depends(get_store)]


# ---- request bodies --------------------------------------------------------------------------


class NewSession(BaseModel):
    lang: Lang = "hi"


class TextIn(BaseModel):
    text: str


class SpeakIn(BaseModel):
    what: Literal["question", "result_summary"]
    fact: str | None = None  # a question of this journey; default: the current question
    reask: bool = False  # with fact: read the re-ask line first, as that bubble showed it


# ---- endpoints -------------------------------------------------------------------------------


@router.post("/session")
def new_session(
    body: NewSession,
    pack: Pack,
    llm: LLM,
    store: Store,
) -> dict[str, Any]:
    journey, messages = pack
    turn = IntakeAgent(journey, messages, llm, body.lang).start()
    session = store.create(body.lang, turn)
    log.info("session created")
    return {"session_id": session.id, **_turn_view(turn, messages, body.lang)}


@router.post("/session/{session_id}/answer")
def answer(
    session_id: str,
    body: TextIn,
    pack: Pack,
    llm: LLM,
    store: Store,
) -> dict[str, Any]:
    session = _live(store, session_id)
    _check_size(body.text, MAX_ANSWER_CHARS, "answer")
    with _busy(session):
        result = _read_answer(session, body.text, pack, llm, "typed")
    return _turn_view(result, pack[1], session.lang)


@router.post("/session/{session_id}/voice-answer")
def voice_answer(
    session_id: str,
    audio: Annotated[UploadFile, File()],
    duration_s: Annotated[float, Form(ge=0)],
    pack: Pack,
    llm: LLM,
    stt: STT,
    store: Store,
) -> dict[str, Any]:
    """duration_s: the length the browser recorded. WAV is measured here instead; other
    formats cannot be measured without a decoder, so the browser's figure is used."""
    session = _live(store, session_id)
    kind = base_type(audio.content_type or "")
    try:
        if kind not in SUPPORTED_AUDIO_TYPES:
            raise ManzoorError(415, "Send WAV, WebM, OGG or MP3 audio.")
        data = audio.file.read(MAX_AUDIO_BYTES + 1)
    finally:
        audio.file.close()  # a spooled temporary file is deleted on close
    if len(data) > MAX_AUDIO_BYTES:
        raise ManzoorError(413, "The recording is too large: at most 2 MB.")
    seconds = duration_s
    if kind in WAV_TYPES:
        try:
            seconds = wav_seconds(data)
        except ValueError:
            raise ManzoorError(400, "Could not read the WAV recording.") from None
    if seconds > MAX_AUDIO_SECONDS:
        raise ManzoorError(413, f"The recording is too long: at most {MAX_AUDIO_SECONDS:g} s.")
    _, messages = pack
    with _busy(session):
        _require_question(session)  # before paying for speech-to-text
        language_code, mode = STT_OPTIONS[session.lang]
        try:
            heard = stt.transcribe(data, kind, language_code, mode, audio_seconds=seconds)
        except SpeechError as exc:  # keep the question and the try count
            log.warning("speech-to-text failed: %s", exc)
            text = getattr(messages.system["service_unavailable"], session.lang)
            return {"type": "service_unavailable", "text": text, "heard": None}
        finally:
            del data  # the audio is not needed after this request
        _check_size(heard, MAX_ANSWER_CHARS, "answer")
        result = _read_answer(session, heard, pack, llm, "voice upload")  # as typed text
    return {**_turn_view(result, messages, session.lang), "heard": heard}


@router.post("/session/{session_id}/speak")
def speak(
    session_id: str, body: SpeakIn, pack: Pack, tts: TTS, cache: Cache, store: Store
) -> Response:
    """WAV of a messages.yaml text. The same text is synthesised once: later plays (any
    session) come from the in-memory cache and never call Sarvam again."""
    session = _live(store, session_id)
    text_lang, language_code = TTS_OPTIONS[session.lang]
    turn = session.turn
    if body.what == "question" and body.fact is not None:
        if body.fact not in pack[1].questions:
            raise ManzoorError(422, "Unknown question.")
        turn = Asked(body.fact, "", "reask" if body.reask else None, {})
    text = spoken_text(turn, body.what, pack[1], text_lang)
    key = AudioCache.key(language_code, text)
    audio = cache.get(key)
    if audio is None:
        try:
            audio = tts.speak(text, language_code)
        except SpeechError as exc:
            log.warning("text-to-speech failed: %s", exc)
            unavailable = getattr(pack[1].system["service_unavailable"], session.lang)
            raise ManzoorError(503, unavailable) from None
        cache.put(key, audio)
        log.info("spoke %s: %d characters", body.what, len(text))
    else:
        log.info("spoke %s: %d characters (cached)", body.what, len(text))
    return Response(audio, media_type="audio/wav")


@router.websocket("/session/{session_id}/voice-stream")
async def voice_stream(
    websocket: WebSocket,
    session_id: str,
    pack: Pack,
    llm: LLM,
    realtime: Realtime,
    store: Store,
) -> None:
    """Live transcription, then the same answer path as typed text. Every outcome is one
    JSON message before the server closes: {"type": "turn", "turn": {...}}, {"type":
    "fallback"} (upload the recording instead) or {"type": "error", "status", "detail"}.
    Without a usable LLM the handshake is refused (HTTP 503): the page then falls back to
    uploading, and the upload answers with the same 503 text."""
    await websocket.accept()
    session = store.get(session_id)
    if session is None:
        await _ws_end(websocket, {"type": "error", "status": 404, "detail": _EXPIRED})
        return
    if not session.lock.acquire(blocking=False):
        await _ws_end(websocket, {"type": "error", "status": 409, "detail": _BUSY})
        return
    try:
        await _stream_answer(websocket, session, pack, llm, realtime)
    except WebSocketDisconnect:
        log.info("voice stream: the browser left")
    finally:
        session.lock.release()


async def _stream_answer(
    websocket: WebSocket,
    session: Session,
    pack: tuple[Journey, Messages],
    llm: LLMProvider,
    realtime: RealtimeSTT | None,
) -> None:
    if not isinstance(session.turn, Asked):
        await _ws_end(websocket, {"type": "error", "status": 409, "detail": _ENDED})
        return
    if realtime is None:
        log.warning("voice stream: speech is not set up, browser falls back to upload")
        await _ws_end(websocket, {"type": "fallback"})
        return
    language_code, mode = STT_OPTIONS[session.lang]
    try:
        stream = await realtime.open(language_code, mode)
    except SpeechError as exc:
        log.warning("voice stream could not open: %s", exc)
        await _ws_end(websocket, {"type": "fallback"})
        return
    relay = Relay(websocket, stream)
    try:
        try:
            heard = await relay.run()
        except SpeechError as exc:
            log.warning("voice stream failed, browser falls back to upload: %s", exc)
            await _ws_end(websocket, {"type": "fallback"})
            return
        except BadFrame as exc:
            log.warning("voice stream: bad frame from the browser: %s", exc)
            await _ws_end(websocket, {"type": "error", "status": 400, "detail": str(exc)}, 1003)
            return
        if len(heard) > MAX_ANSWER_CHARS:
            detail = f"The answer is too long: at most {MAX_ANSWER_CHARS:,} characters."
            await _ws_end(websocket, {"type": "error", "status": 413, "detail": detail})
            return
        result = await run_in_threadpool(_read_answer, session, heard, pack, llm, "voice stream")
        turn = {**_turn_view(result, pack[1], session.lang), "heard": heard}
        await _ws_end(websocket, {"type": "turn", "turn": turn})
    finally:
        await stream.close()  # code 1000: Sarvam leaves closing the session to us
        _log_stream(relay, stream)


def _log_stream(relay: Relay, stream: Any) -> None:
    """Numbers only: never audio or text."""
    billed = stream.billed_seconds
    log.info(
        "voice stream: sent %.1f s, billed %s, %d final(s)%s",
        relay.sent_bytes / 32_000,
        "unknown" if billed is None else f"{billed:.1f} s",
        len(relay.finals),
        f", non-fatal errors {relay.warnings}" if relay.warnings else "",
    )


async def _ws_end(websocket: WebSocket, message: dict[str, Any], code: int = 1000) -> None:
    try:
        await websocket.send_json(message)
        await websocket.close(code)
    except (WebSocketDisconnect, RuntimeError):
        pass  # the browser has already gone


@router.post("/session/{session_id}/notice")
def notice(
    session_id: str,
    body: TextIn,
    pack: Pack,
    llm: LLM,
    store: Store,
) -> dict[str, Any]:
    session = _live(store, session_id)
    _check_size(body.text, MAX_NOTICE_CHARS, "notice")
    _, messages = pack
    with _busy(session):
        turn = session.turn
        if not (isinstance(turn, Finished) and isinstance(turn.result, Decision)):
            raise ManzoorError(
                409, "Answer the questions first: a notice is checked against a decided pathway."
            )
        result = read_notice(body.text, turn.result, llm, messages, session.lang)
    if isinstance(result, NoticeRead):
        log.info("notice read: %d demand(s)", len(result.report.verdicts))
        return _notice_view(result, turn.result, messages, session.lang)
    if isinstance(result, NoticeEscalation):
        log.info("notice read: escalation")
        return {"type": "escalation", "text": result.text}
    log.warning("LLM provider failed while reading a notice: %s", result.error)
    return {"type": "service_unavailable", "text": result.text}


@router.get("/sample-notice")
def sample_notice() -> dict[str, str]:
    return {"text": SAMPLE_NOTICE.read_text(encoding="utf-8")}


# ---- helpers ---------------------------------------------------------------------------------


_EXPIRED = "Unknown or expired session. Start a new one."
_ENDED = "This conversation has ended. Start a new one."
_BUSY = "Still working on the previous request."


def _live(store: SessionStore, session_id: str) -> Session:
    session = store.get(session_id)
    if session is None:
        raise ManzoorError(404, _EXPIRED)
    return session


def _require_question(session: Session) -> Asked:
    if not isinstance(session.turn, Asked):
        raise ManzoorError(409, _ENDED)
    return session.turn


def _read_answer(
    session: Session, text: str, pack: tuple[Journey, Messages], llm: LLMProvider, via: str
):
    """Read one answer (typed or transcribed) into the session. Call holding its lock.
    The log line names the way in and, for a rejected answer, the reason code: never text."""
    journey, messages = pack
    asked = _require_question(session)
    result = IntakeAgent(journey, messages, llm, session.lang).answer(asked, text)
    if isinstance(result, ServiceUnavailable):  # keep the question: the user may retry
        log.warning("LLM provider failed while reading an answer: %s", result.error)
    else:
        session.turn = result
    reason = rejection_reason(result)
    rejected = "" if reason is None else f", rejected: {reason}"
    log.info("answer read (%s): %s%s", via, _kind(result), rejected)
    return result


def spoken_text(turn: object, what: str, messages: Messages, lang: str) -> str:
    """The messages.yaml text to read out, in lang (hi_deva or en). Raises 409 if there is
    nothing of that kind to read now."""
    if what == "question":
        if not isinstance(turn, Asked):
            raise ManzoorError(409, "There is no question to read out now.")
        question = getattr(messages.questions[turn.fact].text, lang)
        if turn.reask is None:
            return question
        return f"{getattr(messages.system['reask'], lang)}\n{question}"
    if not (isinstance(turn, Finished) and isinstance(turn.result, Decision)):
        raise ManzoorError(409, "There is no result to read out yet.")
    names = [
        getattr(messages.notice.documents[item.requirement_id], lang)
        for item in turn.explanations
        if item.status is Status.CONFIRMED
    ]
    if not names:
        raise ManzoorError(409, "There is nothing to upload, so nothing to read out.")
    title = getattr(messages.speech["upload_title"], lang).format(n=len(names))
    return "\n".join([title, *names])


def _check_size(text: str, limit: int, what: str) -> None:
    if len(text) > limit:
        raise ManzoorError(413, f"The {what} is too long: at most {limit:,} characters.")


class _busy:
    """Hold the session's lock for one request; a second request at the same time gets 409."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def __enter__(self) -> None:
        if not self.session.lock.acquire(blocking=False):
            raise ManzoorError(409, _BUSY)

    def __exit__(self, *exc: object) -> None:
        self.session.lock.release()


def _kind(result: object) -> str:
    return type(result).__name__


def _turn_view(turn: object, messages: Messages, lang: str) -> dict[str, Any]:
    if isinstance(turn, Asked):
        return {
            "type": "question",
            "fact": turn.fact,
            "question": turn.question,
            "reask": turn.reask,
        }
    if isinstance(turn, Escalation):
        return {"type": "escalation", "text": turn.text}
    if isinstance(turn, ServiceUnavailable):
        return {"type": "service_unavailable", "text": turn.text}
    assert isinstance(turn, Finished)
    return decision_view(turn, messages, lang)


def decision_view(finished: Finished, messages: Messages, lang: str) -> dict[str, Any]:
    """The outcome grouped for display: upload (CONFIRMED), ask_ca (UNRESOLVED, CONDITIONAL,
    or every item of a CONFLICT), not_needed (INAPPLICABLE)."""
    conflict = not isinstance(finished.result, Decision)
    groups: dict[str, list[dict[str, Any]]] = {"upload": [], "ask_ca": [], "not_needed": []}
    for item in finished.explanations:
        if conflict or item.status in (Status.UNRESOLVED, Status.CONDITIONAL):
            group = "ask_ca"
        elif item.status is Status.CONFIRMED:
            group = "upload"
        else:
            group = "not_needed"
        groups[group].append(
            {
                "requirement": item.requirement_id,
                "name": getattr(messages.notice.documents[item.requirement_id], lang),
                "text": item.explanation,
                "cites": list(filter(None, (item.cite,))),
            }
        )
    return {"type": "decision", "kind": finished.result.kind, **groups}


def _notice_view(
    result: NoticeRead, decision: Decision, messages: Messages, lang: str
) -> dict[str, Any]:
    rendered = render_notice(result.report, messages, lang)
    draft = draft_reply(result.report, decision, messages, lang)
    verdicts = []
    for item in rendered.verdicts:
        quote = item.verdict.demand.quote
        intro, _, rest = item.text.partition(f"\n“{quote}”\n")  # layout fixed by messages.yaml
        verdicts.append(
            {
                "verdict": item.verdict.kind.value,
                "quote": quote,
                "intro": intro,
                "text": rest,
                "cites": list(item.cites),
            }
        )
    return {
        "type": "notice",
        "verdicts": verdicts,
        "fixed": [{"key": f.key, "text": f.text, "cites": list(f.cites)} for f in rendered.fixed],
        "reply": {
            "draft_notice": draft.draft_notice,
            "letter": draft.letter,
            "checklist": list(draft.checklist),
            "open_items": [
                {"item": o.item, "blank": o.blank, "text": o.text, "needs_ca": o.needs_ca}
                for o in draft.open_items
            ],
            "has_ca_items": not draft.complete,
        },
    }
