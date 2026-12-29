"""JSON API for the local web demo. Synthetic data only; sessions live in memory.

Every text in a response comes from messages.yaml (via the agents) or from the engine; the UI
adds no legal wording. Answer and notice text is never logged, and the LLM key never appears
in a response: provider errors are reported by type only.

Voice: an audio answer is transcribed and then goes down exactly the same path as a typed
answer. Audio is held in memory for that one request only and never written or logged; the
transcript is treated like typed text (kept in the session only as the answer, never logged).
Text-to-speech reads out only messages.yaml texts: the current question, the upload card
title and the plain names of the documents to upload, or a document check's headline and
findings (never a name: "the owner's name"). Never the reply letter.

What-if: after a Decision the applicant may ask, typed or spoken, what would change if one of
his answers were different. One LLM call reads which fact and value he means (checked like an
intake answer); the rules engine then runs on a copy of his facts. Nothing in the session
changes: not his facts, the Decision, the names or the document checks. The question is never
logged or kept.

Document check: after a Decision, the names the documents need (DOCUMENT_DETAILS) are asked as
chat questions, typed or spoken, and answered without the LLM: they are kept in the session
only, never logged. A document is the raw request body (Content-Type: image/jpeg, image/png or
application/pdf), read into memory up to MAX_BYTES, checked by read_document and dropped: never
written to disk, logged or kept. The session keeps only requirement -> verdict + finding codes.
"""

from __future__ import annotations

import logging
import secrets
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from manzoor_agents import (
    OUTCOME_QUESTION,
    Asked,
    DocumentRefused,
    Escalation,
    Finished,
    Handoff,
    HandoffPack,
    HandoffRefused,
    IntakeAgent,
    NoticeEscalation,
    NoticeRead,
    NoticeRecord,
    PreflightItem,
    PreflightKind,
    PreflightPack,
    PreflightRefused,
    ServiceUnavailable,
    WhatIf,
    WhatIfReask,
    WhatIfUnavailable,
    build_handoff,
    draft_reply,
    item_text,
    notice_record,
    preflight,
    read_document,
    read_notice,
    read_whatif,
    rejection_reason,
    render_findings,
    render_notice,
    what_if,
)
from manzoor_agents import summary as preflight_summary
from manzoor_agents.documents import FILE_TYPES, MAX_BYTES
from manzoor_agents.llm import GeminiProvider, LLMError, LLMProvider
from manzoor_agents.whatif import LISTS as WHATIF_LISTS
from manzoor_agents.whatif import SAME_VALUE, changed_text, chips, text_of, value_key
from manzoor_agents.whatif import spoken as whatif_spoken
from manzoor_api.handoff_page import page_csp, render_html, render_text
from manzoor_api.pricing import Pricing
from manzoor_api.sessions import CheckRecord, Session, SessionStore
from manzoor_api.settings import Settings, get_settings
from manzoor_api.speech_cache import AudioCache
from manzoor_api.voice_stream import BadFrame, Relay
from manzoor_rules import (
    DOCUMENT_DETAILS,
    JOURNEYS_DIR,
    Clauses,
    Decision,
    DocumentRule,
    ImageQuality,
    Journey,
    Messages,
    Status,
    load_clauses,
    load_document_rules,
    load_image_quality,
    load_journey,
)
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
MAX_NAME_CHARS = 100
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


@lru_cache(maxsize=1)
def get_documents() -> tuple[Mapping[str, DocumentRule], ImageQuality]:
    journey, _ = get_pack()
    return load_document_rules(PACK, journey), load_image_quality(PACK)


@lru_cache(maxsize=1)
def get_clauses() -> Clauses:
    journey, _ = get_pack()
    return load_clauses(PACK, journey)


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
Documents = Annotated[tuple[Mapping[str, DocumentRule], ImageQuality], Depends(get_documents)]
ClauseTexts = Annotated[Clauses, Depends(get_clauses)]


# ---- request bodies --------------------------------------------------------------------------


class NewSession(BaseModel):
    lang: Lang = "hi"


class TextIn(BaseModel):
    text: str


class SpeakIn(BaseModel):
    what: Literal["question", "result_summary", "detail", "document", "preflight", "whatif"]
    fact: str | None = None  # a question of this journey (or, for detail, a detail key)
    reask: bool = False  # with fact: read the re-ask line first, as that bubble showed it
    outcome: bool = False  # with reask: that line was the outcome reply, not the re-ask
    item: str | None = None  # for document: the requirement id of a checked document
    value: bool | str | None = None  # for whatif: with fact, the what-if value


class WhatIfIn(BaseModel):
    """A typed question (text), or a chip: fact and value, which needs no LLM call."""

    text: str | None = None
    fact: str | None = None
    value: bool | str | None = None


Purpose = Literal["answer", "whatif"]  # what a recording is for: the chat, or a what-if


@dataclass(frozen=True)
class DetailAsked:
    """A name the document check needs (a DOCUMENT_DETAILS key), asked in the chat."""

    key: str
    question: str
    reask: str | None


@dataclass(frozen=True)
class DetailsDone:
    """Every name the documents need has been given: the uploads can start."""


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
    return _answer_view(session, result, pack[1])


@router.post("/session/{session_id}/voice-answer")
def voice_answer(
    session_id: str,
    audio: Annotated[UploadFile, File()],
    duration_s: Annotated[float, Form(ge=0)],
    pack: Pack,
    llm: LLM,
    stt: STT,
    store: Store,
    purpose: Annotated[Purpose, Form()] = "answer",
) -> dict[str, Any]:
    """duration_s: the length the browser recorded. WAV is measured here instead; other
    formats cannot be measured without a decoder, so the browser's figure is used.
    purpose: "answer" (the chat's question) or "whatif" (a what-if question)."""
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
        _require(session, purpose)  # before paying for speech-to-text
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
        view = _reply(session, heard, pack, llm, "voice upload", purpose)  # as typed text
    return {**view, "heard": heard}


@router.post("/session/{session_id}/speak")
def speak(
    session_id: str, body: SpeakIn, pack: Pack, tts: TTS, cache: Cache, store: Store
) -> Response:
    """WAV of a messages.yaml text. The same text is synthesised once: later plays (any
    session) come from the in-memory cache and never call Sarvam again."""
    session = _live(store, session_id)
    text_lang, language_code = TTS_OPTIONS[session.lang]
    messages = pack[1]
    turn = session.turn
    if body.what == "detail":
        if body.fact not in DOCUMENT_DETAILS:
            raise ManzoorError(422, "Unknown question.")
        text = detail_text(body.fact, body.reask, messages, text_lang)
    elif body.what == "document":
        record = session.checks.get(body.item or "")
        if record is None:
            raise ManzoorError(409, "That document has not been checked.")
        rule = get_documents()[0][body.item]
        text = check_text(rule, record, messages, text_lang)
    elif body.what == "preflight":  # counts only, from the same items the page shows
        items = _preflight_items(session, pack, get_documents()[0])
        text = preflight_summary(items, messages, text_lang)
    elif body.what == "whatif":  # the changed fact and counts only, worked out again
        result = what_if(_decided(session), body.fact or "", body.value, *pack)
        if not isinstance(result, WhatIf):
            raise ManzoorError(409, "There is no what-if result to read out.")
        text = whatif_spoken(result, messages, text_lang)
    else:
        if body.what == "question" and body.fact is not None:
            if body.fact not in messages.questions:
                raise ManzoorError(422, "Unknown question.")
            rejected = OUTCOME_QUESTION if body.outcome else None
            turn = Asked(body.fact, "", "reask" if body.reask else None, {}, rejected=rejected)
        text = spoken_text(turn, body.what, messages, text_lang)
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


@router.post("/session/{session_id}/preflight")
def preflight_check(
    session_id: str, pack: Pack, documents: Documents, store: Store
) -> dict[str, Any]:
    """The file as an officer would see it, from the session's Decision and stored check
    codes only: no LLM, nothing logged. Run again at any time: the result replaces the old."""
    session = _live(store, session_id)
    _, messages = pack
    rules, _ = documents
    with _busy(session):
        items = _preflight_items(session, pack, rules)
        session.preflight_run = True  # for the CA brief: it was run
    return preflight_view(items, session, messages, rules)


def _preflight_items(
    session: Session, pack: tuple[Journey, Messages], rules: Mapping[str, DocumentRule]
) -> list[PreflightItem]:
    journey, messages = pack
    try:
        return preflight(
            session.turn,
            session.checks,
            PreflightPack(messages, rules, journey.preflight_priorities),
        )
    except PreflightRefused:
        raise ManzoorError(409, "There is no decided file to check yet.") from None


def preflight_view(
    items: list[PreflightItem],
    session: Session,
    messages: Messages,
    rules: Mapping[str, DocumentRule],
) -> dict[str, Any]:
    """The items grouped by kind (non-empty groups, in PreflightKind order), each with its
    document's plain name, text, the document check's finding texts, cite and, for
    SHOULD_NOT_BE_ASKED, the ready reply paragraph. Counts in the summary; no score."""
    lang = session.lang
    texts = messages.preflight
    groups = []
    for kind in PreflightKind:
        members = [item for item in items if item.kind is kind]
        if not members:
            continue
        name = kind.value.lower()
        groups.append(
            {
                "kind": kind.value,
                "heading": getattr(texts[f"heading_{name}"], lang),
                "chip": getattr(texts[f"chip_{name}"], lang),
                "items": [_preflight_item_view(item, session, messages, rules) for item in members],
            }
        )
    return {
        "type": "preflight",
        "summary": preflight_summary(items, messages, lang),
        "final_say": getattr(texts["final_say"], lang),
        "groups": groups,
    }


def _preflight_item_view(
    item: PreflightItem, session: Session, messages: Messages, rules: Mapping[str, DocumentRule]
) -> dict[str, Any]:
    lang = session.lang
    findings: list[str] = []
    record = session.checks.get(item.item_id)
    if item.finding_codes and record is not None:
        rendered = render_findings(rules[item.item_id], record.findings, messages, lang)
        findings = [finding.text for finding in rendered]
    reply = None
    if item.reply is not None:
        reply = {
            "label": getattr(messages.preflight["reply_label"], lang),
            "draft_notice": getattr(messages.reply.draft_notice, lang),
            "text": item.reply.text,
            "cites": list(item.reply.cites),
        }
    return {
        "item": item.item_id,
        "name": getattr(messages.notice.documents[item.item_id], lang),
        "text": item_text(item, messages, lang),
        "finding_codes": list(item.finding_codes),
        "findings": findings,
        "cites": list(filter(None, (item.cite,))),
        "reply": reply,
    }


@router.post("/session/{session_id}/whatif")
def whatif(session_id: str, body: WhatIfIn, pack: Pack, llm: LLM, store: Store) -> dict[str, Any]:
    """A what-if: a typed question (one LLM call), or a chip's fact and value (no LLM call).
    The session's facts, Decision, names and document checks are never changed."""
    session = _live(store, session_id)
    if body.text is not None:
        _check_size(body.text, MAX_ANSWER_CHARS, "question")
    with _busy(session):
        if body.text is not None:
            result = _read_whatif(session, body.text, pack, llm, "typed")
        else:
            result = what_if(_decided(session), body.fact or "", body.value, *pack)
            _log_whatif(result, "chip")
    return whatif_view(result, pack[1], session.lang)


def whatif_view(
    result: WhatIf | WhatIfReask | WhatIfUnavailable, messages: Messages, lang: str
) -> dict[str, Any]:
    """{"type": "whatif", "status": "result" | "reask" | "service_unavailable", ...}. A
    result: the changed fact, then the lists that are not empty (each item with its text and
    cite), or the one more question; always the final_say line. The CA line is only the
    ask_ca group's note: a Conflict, which has no lists, gets that group with no items."""
    texts = messages.whatif
    if isinstance(result, WhatIfUnavailable):
        unavailable = getattr(messages.system["service_unavailable"], lang)
        return {"type": "whatif", "status": "service_unavailable", "text": unavailable}
    if isinstance(result, WhatIfReask) and result.reason == OUTCOME_QUESTION:  # alone
        text = getattr(messages.system[OUTCOME_QUESTION], lang)
        return {"type": "whatif", "status": "reask", "text": text}
    if isinstance(result, WhatIfReask):
        why = texts["same_value" if result.reason == SAME_VALUE else "reask"]
        text = f"{getattr(why, lang)} {getattr(texts['reask_examples'], lang)}"
        return {"type": "whatif", "status": "reask", "text": text}
    more = None
    if result.next_fact is not None:
        more = {
            "text": getattr(texts["more_question"], lang),
            "question": getattr(messages.questions[result.next_fact].text, lang),
        }
    decided = isinstance(result.outcome, Decision)
    ca_line = getattr(messages.system["escalation"], lang)
    groups = [
        {
            "key": key,
            "heading": getattr(texts[f"heading_{key}"], lang),
            "items": [_whatif_item(item, messages, lang) for item in getattr(result, key)],
            "note": ca_line if key == "ask_ca" else None,
        }
        for key in WHATIF_LISTS
        if getattr(result, key) or (key == "ask_ca" and result.needs_ca)
    ]
    return {
        "type": "whatif",
        "status": "result",
        "fact": result.fact,
        "value": result.new,
        "changed": changed_text(result, messages, lang),
        "more_question": more,
        "no_change": getattr(texts["no_change"], lang) if decided and not result.changes else None,
        "groups": groups,
        "final_say": getattr(texts["final_say"], lang),
    }


def _whatif_item(item: Any, messages: Messages, lang: str) -> dict[str, Any]:
    return {
        "requirement": item.requirement_id,
        "name": getattr(messages.notice.documents[item.requirement_id], lang),
        "text": text_of(item.text_key, messages, lang),
        "cites": list(filter(None, (item.cite,))),
    }


def whatif_box(finished: Finished, messages: Messages, lang: str) -> dict[str, Any]:
    """The what-if box's texts, and up to three example chips from his own path."""
    journey = get_pack()[0]
    texts = messages.whatif
    return {
        **{key: getattr(texts[key], lang) for key in ("title", "label", "button")},
        "chips": [
            {
                "text": getattr(messages.whatif_examples[name][value_key(value)], lang),
                "fact": name,
                "value": value,
            }
            for name, value in chips(finished, journey, messages)
        ],
    }


@router.websocket("/session/{session_id}/voice-stream")
async def voice_stream(
    websocket: WebSocket,
    session_id: str,
    pack: Pack,
    llm: LLM,
    realtime: Realtime,
    store: Store,
    purpose: Purpose = "answer",
) -> None:
    """Live transcription, then the same path as typed text: the chat's answer, or with
    ?purpose=whatif a what-if question. Every outcome is one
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
        await _stream_answer(websocket, session, pack, llm, realtime, purpose)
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
    purpose: Purpose,
) -> None:
    try:
        _require(session, purpose)
    except ManzoorError as exc:
        await _ws_end(websocket, {"type": "error", "status": 409, "detail": exc.detail})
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
        view = await run_in_threadpool(_reply, session, heard, pack, llm, "voice stream", purpose)
        turn = {**view, "heard": heard}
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
        if isinstance(result, NoticeRead):  # for the CA brief: verdicts and English draft only
            draft = draft_reply(result.report, turn.result, messages, "en")
            session.notice = notice_record(result.report, draft)
        elif isinstance(result, NoticeEscalation):
            session.notice = NoticeRecord(escalated=True)
    if isinstance(result, NoticeRead):
        log.info("notice read: %d demand(s)", len(result.report.verdicts))
        return _notice_view(result, turn.result, messages, session.lang)
    if isinstance(result, NoticeEscalation):
        log.info("notice read: escalation")
        return {"type": "escalation", "text": result.text}
    log.warning("LLM provider failed while reading a notice: %s", result.error)
    return {"type": "service_unavailable", "text": result.text}


@router.post("/session/{session_id}/document/{item}")
async def document(
    session_id: str,
    item: str,
    request: Request,
    pack: Pack,
    llm: LLM,
    store: Store,
    documents: Documents,
) -> dict[str, Any]:
    """Check one document for one item to upload. The body is the file itself, its type in
    Content-Type. The file is held in memory for this request only."""
    session = _live(store, session_id)
    _, messages = pack
    rules, quality = documents
    turn = session.turn
    if not (isinstance(turn, Finished) and isinstance(turn.result, Decision)):
        raise ManzoorError(404, "No such document to check.")
    if item not in checkable(turn):
        raise ManzoorError(404, "No such document to check.")
    with _busy(session):
        if session.asking is not None:
            raise ManzoorError(409, "Answer the name questions first.")
        refusals = messages.documents.refusals
        mime_type = base_type(request.headers.get("content-type", ""))
        if mime_type not in FILE_TYPES:
            raise ManzoorError(415, getattr(refusals["wrong_file"], session.lang))
        declared = request.headers.get("content-length", "")
        too_big = declared.isdigit() and int(declared) > MAX_BYTES
        data = None if too_big else await _body(request)
        if data is None:
            raise ManzoorError(413, getattr(refusals["too_big"], session.lang))
        try:
            check = await run_in_threadpool(
                read_document,
                data,
                mime_type,
                rules[item],
                session.names,
                llm,
                messages,
                session.lang,
                quality=quality,
            )
        except DocumentRefused:  # empty, not what its type says, or cannot be decoded
            log.info("document refused: %s", item)
            raise ManzoorError(415, getattr(refusals["wrong_file"], session.lang)) from None
        except LLMError as exc:
            log.warning("LLM provider failed while reading a document: %s", exc)
            text = getattr(messages.system["service_unavailable"], session.lang)
            return {"type": "service_unavailable", "text": text}
        finally:
            del data  # nothing of the file is kept
    record = CheckRecord(check.verdict, tuple((f.code, f.whose) for f in check.findings))
    session.checks[item] = record
    log.info("document checked: %s -> %s %s", item, check.verdict, list(record.codes))
    return {
        "type": "document",
        "item": item,
        "verdict": check.verdict,
        "headline": check.headline,
        "findings": [{"code": f.code, "text": f.text} for f in check.findings],
        "cite": check.cite,
    }


async def _body(request: Request) -> bytes | None:
    """The request body, or None once it is over MAX_BYTES (the rest is not read)."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            return None
    return bytes(data)


@router.get("/session/{session_id}/handoff")
def handoff(
    session_id: str, pack: Pack, documents: Documents, clauses: ClauseTexts, store: Store
) -> Response:
    """The CA brief, a print-ready English page. Built from the session only: no LLM call,
    nothing written or logged. 409 while a question is still open."""
    brief = _handoff(_live(store, session_id), pack, documents, clauses)
    nonce = secrets.token_urlsafe(16)
    return HTMLResponse(
        render_html(brief, nonce), headers={"Content-Security-Policy": page_csp(nonce)}
    )


@router.get("/session/{session_id}/handoff.txt")
def handoff_text(
    session_id: str, pack: Pack, documents: Documents, clauses: ClauseTexts, store: Store
) -> Response:
    """The CA brief's short summary (under MAX_TEXT_CHARS), to paste into WhatsApp."""
    brief = _handoff(_live(store, session_id), pack, documents, clauses)
    return PlainTextResponse(render_text(brief))


def _handoff(
    session: Session,
    pack: tuple[Journey, Messages],
    documents: tuple[Mapping[str, DocumentRule], ImageQuality],
    clauses: Clauses,
) -> Handoff:
    with _busy(session):
        try:
            return build_handoff(session, HandoffPack(*pack, documents[0], clauses))
        except HandoffRefused:
            raise ManzoorError(409, _NOT_DECIDED) from None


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


def _answerable(session: Session) -> bool:
    """An intake question or a name for the document check is waiting for an answer."""
    return isinstance(session.turn, Asked) or session.asking is not None


def _require_question(session: Session) -> None:
    if not _answerable(session):
        raise ManzoorError(409, _ENDED)


_NOT_DECIDED = "There is no decision to ask about yet."


def _decided(session: Session) -> Finished:
    """The session's Finished turn holding a Decision; 409 before the decision."""
    turn = session.turn
    if not (isinstance(turn, Finished) and isinstance(turn.result, Decision)):
        raise ManzoorError(409, _NOT_DECIDED)
    return turn


def _require(session: Session, purpose: Purpose) -> None:
    if purpose == "whatif":
        _decided(session)
    else:
        _require_question(session)


def _reply(
    session: Session,
    text: str,
    pack: tuple[Journey, Messages],
    llm: LLMProvider,
    via: str,
    purpose: Purpose,
) -> dict[str, Any]:
    """A typed or transcribed text, read for its purpose. Call holding the session's lock."""
    if purpose == "whatif":
        return whatif_view(_read_whatif(session, text, pack, llm, via), pack[1], session.lang)
    return _answer_view(session, _read_answer(session, text, pack, llm, via), pack[1])


def _read_whatif(
    session: Session, text: str, pack: tuple[Journey, Messages], llm: LLMProvider, via: str
) -> WhatIf | WhatIfReask | WhatIfUnavailable:
    """One what-if question. Changes nothing in the session. Logs the way in and the outcome
    (a reason code for a re-ask): never the question."""
    result = read_whatif(text, _decided(session), *pack, llm)
    _log_whatif(result, via)
    return result


def _log_whatif(result: WhatIf | WhatIfReask | WhatIfUnavailable, via: str) -> None:
    if isinstance(result, WhatIfUnavailable):
        log.warning("LLM provider failed while reading a what-if: %s", result.error)
    reason = f", re-ask: {result.reason}" if isinstance(result, WhatIfReask) else ""
    log.info("what-if read (%s): %s%s", via, _kind(result), reason)


def _read_answer(
    session: Session, text: str, pack: tuple[Journey, Messages], llm: LLMProvider, via: str
):
    """Read one answer (typed or transcribed) into the session. Call holding its lock.
    The log line names the way in and, for a rejected answer, the reason code: never text."""
    journey, messages = pack
    _require_question(session)
    if session.asking is not None:
        return _read_detail(session, text, messages, via)
    assert isinstance(session.turn, Asked)
    result = IntakeAgent(journey, messages, llm, session.lang).answer(session.turn, text)
    if isinstance(result, ServiceUnavailable):  # keep the question: the user may retry
        log.warning("LLM provider failed while reading an answer: %s", result.error)
    else:
        session.turn = result
    reason = rejection_reason(result)
    rejected = "" if reason is None else f", rejected: {reason}"
    log.info("answer read (%s): %s%s", via, _kind(result), rejected)
    if isinstance(result, Finished) and isinstance(result.result, Decision):
        session.asking = _next_detail(session)
    return result


def checkable(finished: Finished) -> list[str]:
    """The requirement ids to upload (CONFIRMED) that documents.yaml can check, in order."""
    rules = get_documents()[0]
    return [
        item.requirement_id
        for item in finished.explanations
        if item.status is Status.CONFIRMED and item.requirement_id in rules
    ]


def _needed_details(session: Session) -> list[str]:
    """The DOCUMENT_DETAILS the session's checkable documents need, in DOCUMENT_DETAILS order.
    Only called once a Decision is reached."""
    turn = session.turn
    assert isinstance(turn, Finished)
    rules = get_documents()[0]
    wanted = {key for item in checkable(turn) for key in rules[item].names}
    return [key for key in DOCUMENT_DETAILS if key in wanted]


def _next_detail(session: Session) -> str | None:
    missing = (key for key in _needed_details(session) if not getattr(session.names, key))
    return next(missing, None)


def _plain(text: str) -> str:
    """NFC, lower case, every character that is not a letter, mark, digit or space dropped."""
    text = unicodedata.normalize("NFC", text).casefold()
    return " ".join("".join(c for c in text if c.isalnum() or c.isspace() or _is_mark(c)).split())


def _is_mark(char: str) -> bool:
    return unicodedata.category(char).startswith("M")  # Devanagari vowel signs, anusvara etc.


# Answers to a name question that are not a name: yes / no / don't know and fillers, compared
# after _plain (lower case, NFC, punctuation dropped, spaces tidied).
NOT_A_NAME = frozenset(
    _plain(word)
    for word in (
        "haan", "ha", "haa", "ji", "ji haan", "nahi", "na", "ok", "okay", "yes", "no",
        "pata nahi", "maloom nahi", "हाँ", "हां", "जी", "नहीं", "पता नहीं",
        "haan ji", "haanji", "ha ji", "theek hai", "thik hai", "achha", "accha", "sahi hai",
        "हाँ जी", "ठीक है", "अच्छा", "सही है",
    )
)  # fmt: skip


def is_name(name: str) -> bool:
    """Deterministic: a usable name has a word of 2+ letters, no digit, and is not a
    yes / no / filler answer (NOT_A_NAME)."""
    if any(c.isdigit() for c in name):
        return False
    if not any(sum(c.isalpha() for c in word) >= 2 for word in name.split()):
        return False
    return _plain(name) not in NOT_A_NAME


def _read_detail(session: Session, text: str, messages: Messages, via: str):
    """A name for the document check: kept as given (spaces tidied), never logged. Empty,
    longer than MAX_NAME_CHARS or not a name (is_name): asked again with name_reask, no
    LLM call."""
    key = session.asking
    assert key is not None
    name = " ".join(text.split())
    if not name or len(name) > MAX_NAME_CHARS or not is_name(name):
        log.info("detail read (%s): %s, asked again", via, key)
        reask = getattr(messages.system["name_reask"], session.lang)
        return DetailAsked(key, _detail_question(key, messages, session.lang), reask)
    session.names = replace(session.names, **{key: name})
    session.asking = _next_detail(session)
    log.info("detail read (%s): %s", via, key)
    return _detail_turn(session, messages)


def _detail_question(key: str, messages: Messages, lang: str) -> str:
    return getattr(messages.documents.details[key], lang)


def _detail_turn(session: Session, messages: Messages) -> DetailAsked | DetailsDone:
    if session.asking is None:
        return DetailsDone()
    question = _detail_question(session.asking, messages, session.lang)
    return DetailAsked(session.asking, question, None)


def detail_text(key: str, reask: bool, messages: Messages, lang: str) -> str:
    """A name question to read out, with the re-ask line first if that bubble showed it."""
    question = _detail_question(key, messages, lang)
    return f"{getattr(messages.system['name_reask'], lang)}\n{question}" if reask else question


def check_text(rule: DocumentRule, record: CheckRecord, messages: Messages, lang: str) -> str:
    """A stored check to read out: its headline, then each finding's text (never a name)."""
    headline = getattr(messages.documents.verdicts[record.verdict], lang)
    findings = render_findings(rule, record.findings, messages, lang)
    return "\n".join([headline, *(finding.text for finding in findings)])


def spoken_text(turn: object, what: str, messages: Messages, lang: str) -> str:
    """The messages.yaml text to read out, in lang (hi_deva or en). Raises 409 if there is
    nothing of that kind to read now."""
    if what == "question":
        if not isinstance(turn, Asked):
            raise ManzoorError(409, "There is no question to read out now.")
        question = getattr(messages.questions[turn.fact].text, lang)
        if turn.reask is None:
            return question
        key = OUTCOME_QUESTION if turn.rejected == OUTCOME_QUESTION else "reask"
        return f"{getattr(messages.system[key], lang)}\n{question}"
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
            "outcome": turn.rejected == OUTCOME_QUESTION,  # reask is the outcome reply
        }
    if isinstance(turn, Escalation):
        return {"type": "escalation", "text": turn.text, "handoff": handoff_texts(messages, lang)}
    if isinstance(turn, ServiceUnavailable):
        return {"type": "service_unavailable", "text": turn.text}
    if isinstance(turn, DetailAsked):
        return {
            "type": "question",
            "detail": turn.key,
            "question": turn.question,
            "reask": turn.reask,
        }
    if isinstance(turn, DetailsDone):
        return {"type": "details_done"}
    assert isinstance(turn, Finished)
    return decision_view(turn, messages, lang)


def _answer_view(session: Session, result: object, messages: Messages) -> dict[str, Any]:
    """The turn; with a Decision also "next": the first name question the documents need,
    or None if there is none."""
    view = _turn_view(result, messages, session.lang)
    if view["type"] == "decision":
        asked = session.asking is not None
        view["next"] = (
            _turn_view(_detail_turn(session, messages), messages, session.lang) if asked else None
        )
    return view


def decision_view(finished: Finished, messages: Messages, lang: str) -> dict[str, Any]:
    """The outcome grouped for display: upload (CONFIRMED), ask_ca (UNRESOLVED, CONDITIONAL,
    or every item of a CONFLICT), not_needed (INAPPLICABLE). An upload the document check
    covers has "check" true; any other upload has "not_checked", the line shown in place of
    the buttons, so no upload is left without one or the other."""
    conflict = not isinstance(finished.result, Decision)
    can_check = set() if conflict else set(checkable(finished))
    tips = messages.documents.tips
    groups: dict[str, list[dict[str, Any]]] = {"upload": [], "ask_ca": [], "not_needed": []}
    for item in finished.explanations:
        if conflict or item.status in (Status.UNRESOLVED, Status.CONDITIONAL):
            group = "ask_ca"
        elif item.status is Status.CONFIRMED:
            group = "upload"
        else:
            group = "not_needed"
        check = group == "upload" and item.requirement_id in can_check
        unchecked = group == "upload" and not check
        groups[group].append(
            {
                "requirement": item.requirement_id,
                "name": getattr(messages.notice.documents[item.requirement_id], lang),
                "text": item.explanation,
                "cites": list(filter(None, (item.cite,))),
                "check": check,
                "not_checked": getattr(tips["not_checked"], lang) if unchecked else None,
            }
        )
    documents = None
    if can_check:
        documents = {key: getattr(tips[key], lang) for key in ("upload", "final_say")}
    check = None  # the pre-flight section: only for a Decision, never for a Conflict
    box = None  # the what-if box: the same
    if not conflict:
        check = {key: getattr(messages.preflight[key], lang) for key in ("title", "button")}
        box = whatif_box(finished, messages, lang)
    return {
        "type": "decision",
        "kind": finished.result.kind,
        **groups,
        "documents": documents,
        "preflight": check,
        "whatif": box,
        "handoff": handoff_texts(messages, lang),  # the CA file: always under the decision
    }


def handoff_texts(messages: Messages, lang: str) -> dict[str, str]:
    """The CA file's buttons and the line under them, in lang."""
    return {key: getattr(text, lang) for key, text in messages.handoff.items()}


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
