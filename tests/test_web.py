"""Local web demo API and page: TestClient + FakeProvider. No network, never the real .env."""

import logging
import socket
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from manzoor_agents import ExplainedRequirement, Finished
from manzoor_agents.llm import FakeProvider, GeminiProvider, LLMError
from manzoor_api import web
from manzoor_api.main import CSP, STATIC_DIR, app
from manzoor_api.sessions import MAX_SESSIONS, TTL_S, SessionStore
from manzoor_api.settings import Settings, get_settings
from manzoor_rules import Status

KEY = "AIza-TEST-not-a-real-key-web-777"
NOTICES = Path(__file__).resolve().parent / "fixtures" / "notices"
SAMPLE = (NOTICES / "06_ramesh_three_demands.txt").read_text(encoding="utf-8")
SPOUSE = "owned_by_spouse_or_relative_or_other"
PREMISES_ANSWER = "Dukaan ghar mein hai, ghar meri wife ke naam pe hai."
SEZ_ANSWER = "Nahi ji, SEZ mein nahi hai."
PREMISES = {"value": SPOUSE, "evidence": "wife ke naam", "status": "clear"}
NO_SEZ = {"value": False, "evidence": "Nahi ji", "status": "clear"}
UNCLEAR = {"value": None, "evidence": "", "status": "unclear"}
DEMANDS_06 = {
    "demands": [
        {
            "quote": "Please upload a copy of the rent agreement for the premises.",
            "kind": "document",
            "requirement": "rent_or_lease_agreement",
        },
        {
            "quote": "The electricity bill uploaded is not legible. Upload a clear copy.",
            "kind": "ground_a_illegible",
            "requirement": None,
        },
        {
            "quote": "Upload a photograph of the shop with the signboard visible.",
            "kind": "document",
            "requirement": "unlisted",
        },
    ]
}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse every connection except loopback: TestClient's event loop on Windows uses a
    loopback socket pair. Nothing may reach another host."""
    real_connect = socket.socket.connect

    def connect(sock, address):
        if not (isinstance(address, tuple) and address[0] in LOOPBACK):
            raise AssertionError("tests must not touch the network")
        return real_connect(sock, address)

    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store(clock) -> SessionStore:
    return SessionStore(clock=clock)


@pytest.fixture
def llm() -> FakeProvider:
    return FakeProvider([])


@pytest.fixture
def client(store, llm):
    app.dependency_overrides[web.get_store] = lambda: store
    app.dependency_overrides[web.get_llm] = lambda: llm
    yield TestClient(app)
    app.dependency_overrides.clear()


def script(llm: FakeProvider, *responses) -> None:
    llm._responses.extend(responses)


def start(client, lang="hi") -> str:
    response = client.post("/api/session", json={"lang": lang})
    assert response.status_code == 200
    return response.json()["session_id"]


def decided(client, llm, lang="hi") -> str:
    """A session that reached Ramesh's Decision."""
    session = start(client, lang)
    script(llm, PREMISES, NO_SEZ)
    client.post(f"/api/session/{session}/answer", json={"text": PREMISES_ANSWER})
    turn = client.post(f"/api/session/{session}/answer", json={"text": SEZ_ANSWER}).json()
    assert turn["type"] == "decision"
    return session


# ---- page ------------------------------------------------------------------------------------


def test_static_page_is_served_with_its_assets(client) -> None:
    page = client.get("/")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    html = page.text
    assert "Manzoor" in html and "Synthetic demo. Nothing is submitted anywhere." in html
    assert '<script src="/app.js" defer></script>' in html
    assert html.count("<script") == 1  # no external scripts
    for asset, kind in (("/app.js", "javascript"), ("/app.css", "text/css")):
        response = client.get(asset)
        assert response.status_code == 200 and kind in response.headers["content-type"]
    assert page.headers["content-security-policy"] == CSP
    assert "script-src 'self'" in CSP and page.headers["x-content-type-options"] == "nosniff"


def test_page_fonts_are_the_three_allowed_google_fonts() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "family=IBM+Plex+Mono" in html and "family=Instrument+Sans" in html
    assert "family=Tiro+Devanagari+Hindi" in html
    assert "http://" not in html and html.count("https://") == 3  # 2 preconnects + 1 stylesheet


def test_page_labels_have_no_banned_wording() -> None:
    from manzoor_rules import find_banned_wording

    script_text = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    labels = script_text.split("const UI")[1].split("const VERDICT_COLOUR")[0]  # label tables
    assert find_banned_wording(labels, notice=True) == []
    assert "innerHTML" not in script_text  # server text is set with textContent only


@pytest.mark.parametrize(
    "label",
    [
        'upload: "Yeh {n} upload karein"',
        'upload: "ये {n} अपलोड करें"',
        'upload: "Upload these {n}"',
        'answered: "Jawaab poore. Neeche dekhein."',
        'answered: "जवाब पूरे। नीचे देखें।"',
        'answered: "All answered. See below."',
    ],
)
def test_page_labels_in_every_language(label) -> None:
    assert label in (STATIC_DIR / "app.js").read_text(encoding="utf-8")


CHIPS = {
    "LISTED_DOCUMENT": ("Dena hai", "देना है", "Provide this"),
    "ALLOWED_GROUND": ("Officer maang sakte hain", "अधिकारी माँग सकते हैं", "The officer may ask this"),
    "SHOULD_NOT_BE_SOUGHT": (
        "Nahi maanga jaana chahiye",
        "नहीं माँगा जाना चाहिए",
        "Should not be asked",
    ),
    "QUERY_SHOULD_NOT_BE_RAISED": (
        "Query nahi uthaani chahiye",
        "क्वेरी नहीं उठानी चाहिए",
        "Query should not be raised",
    ),
    "UNLISTED_DOCUMENT": ("List mein nahi", "सूची में नहीं", "Not in the list"),
    "NEEDS_CA": ("CA se poochhein", "CA से पूछें", "Ask a CA"),
    "NOT_ON_THEIR_PATH": ("CA se poochhein", "CA से पूछें", "Ask a CA"),
}


def ui_tables() -> dict[str, str]:
    labels = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    labels = labels.split("const UI")[1].split("const VERDICT_COLOUR")[0]
    after_hi = labels.split("\n  hi: {")[1]
    hi, after_hi_deva = after_hi.split("\n  hi_deva: {")
    hi_deva, en = after_hi_deva.split("\n  en: {")
    return {"hi": hi, "hi_deva": hi_deva, "en": en}


def test_every_verdict_kind_has_a_chip_in_every_language() -> None:
    from manzoor_agents.notice import VerdictKind

    assert set(CHIPS) == {kind.value for kind in VerdictKind}
    tables = ui_tables()
    for kind, texts in CHIPS.items():
        for lang, text in zip(("hi", "hi_deva", "en"), texts, strict=True):
            assert f'{kind}: "{text}"' in tables[lang], (kind, lang)


@pytest.mark.parametrize(
    ("lang", "title"),
    [
        ("hi", "7 working days mein jawaab dein"),
        ("hi_deva", "7 कार्य दिवस में जवाब दें"),
        ("en", "Reply within 7 working days"),
    ],
)
def test_fixed_lines_card_heading_in_every_language(lang, title) -> None:
    assert f'fixedTitle: "{title}"' in ui_tables()[lang]


def test_verdict_cards_carry_a_chip_and_the_fixed_lines_share_one_boxed_card() -> None:
    script_text = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert 'el("span", { class: "chip" }, t("chips")[v.verdict]' in script_text
    assert '{ class: "card fixed" },\n    el("h3", {}, t("fixedTitle")),' in script_text
    css = (STATIC_DIR / "app.css").read_text(encoding="utf-8")
    assert ".card.fixed { margin: 1.25rem 0 0; border: 2px solid var(--ink); }" in css
    assert ".card.fixed h3 { font-weight: 700; }" in css
    for colour in ("green", "red", "gold"):  # chip colour follows its card
        assert f".card.{colour} .chip {{" in css


def test_page_keeps_content_clear_of_the_fixed_top_bar() -> None:
    css = (STATIC_DIR / "app.css").read_text(encoding="utf-8")
    assert "padding-top: var(--header-h)" in css and "position: fixed" in css
    assert "scroll-margin-top: calc(var(--header-h)" in css
    assert "[hidden] { display: none !important; }" in css  # the flex form really hides
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert '<p id="answered" class="answered" data-i18n="answered" hidden>' in html


def test_health_still_works(client) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_sample_notice_is_fixture_06(client) -> None:
    assert client.get("/api/sample-notice").json() == {"text": SAMPLE}


# ---- conversation ----------------------------------------------------------------------------


@pytest.mark.parametrize("lang", ["hi", "hi_deva", "en"])
def test_new_session_returns_the_first_question(client, lang) -> None:
    _, messages = web.get_pack()
    data = client.post("/api/session", json={"lang": lang}).json()
    assert data["type"] == "question" and data["reask"] is None
    assert data["question"] == getattr(messages.questions["premises_type"].text, lang)
    assert len(data["session_id"]) >= 20


def test_new_session_refuses_an_unknown_language(client) -> None:
    assert client.post("/api/session", json={"lang": "fr"}).status_code == 422


def test_answers_lead_to_a_grouped_decision(client, llm) -> None:
    _, messages = web.get_pack()
    session = start(client, "en")
    script(llm, PREMISES, NO_SEZ)
    turn = client.post(f"/api/session/{session}/answer", json={"text": PREMISES_ANSWER}).json()
    assert turn == {
        "type": "question",
        "question": messages.questions["in_sez"].text.en,
        "reask": None,
    }
    decision = client.post(f"/api/session/{session}/answer", json={"text": SEZ_ANSWER}).json()
    assert decision["type"] == "decision" and decision["kind"] == "DECISION"
    assert [i["requirement"] for i in decision["upload"]] == [
        "consent_letter",
        "identity_proof_consenter",
        "ownership_proof_consenter",
    ]
    assert [i["requirement"] for i in decision["ask_ca"]] == ["original_physical_copies"]
    assert len(decision["not_needed"]) == 9
    first = decision["upload"][0]
    assert first == {
        "requirement": "consent_letter",
        "name": "a consent letter from the owner of the place",
        "text": messages.explanations["consent_letter.iii.required"].text.en,
        "cites": ["CBIC Instruction 03/2025, para 6A(iii)"],
    }


def test_blank_answer_is_asked_again_without_the_llm(client, llm) -> None:
    _, messages = web.get_pack()
    session = start(client)
    turn = client.post(f"/api/session/{session}/answer", json={"text": "   "}).json()
    assert turn["type"] == "question" and turn["reask"] == messages.system["reask"].hi
    assert llm.requests == []


def test_two_unclear_answers_escalate_and_end_the_conversation(client, llm) -> None:
    _, messages = web.get_pack()
    session = start(client)
    script(llm, UNCLEAR, UNCLEAR)
    first = client.post(f"/api/session/{session}/answer", json={"text": "pata nahi"}).json()
    assert first["type"] == "question" and first["reask"] == messages.system["reask"].hi
    second = client.post(f"/api/session/{session}/answer", json={"text": "shayad"}).json()
    assert second == {"type": "escalation", "text": messages.system["escalation"].hi}
    again = client.post(f"/api/session/{session}/answer", json={"text": "wife"})
    assert again.status_code == 409


def test_service_unavailable_keeps_the_question_and_the_count(client, llm) -> None:
    _, messages = web.get_pack()
    session = start(client)
    script(llm, UNCLEAR, LLMError("Gemini call failed: ServerError: 503"), UNCLEAR)
    client.post(f"/api/session/{session}/answer", json={"text": "pata nahi"})
    down = client.post(f"/api/session/{session}/answer", json={"text": "wife"}).json()
    assert down == {
        "type": "service_unavailable",
        "text": messages.system["service_unavailable"].hi,
    }
    # the earlier failed try still counts: one more unclear answer escalates
    after = client.post(f"/api/session/{session}/answer", json={"text": "hmm"}).json()
    assert after["type"] == "escalation"


def test_answer_after_the_decision_is_refused(client, llm) -> None:
    session = decided(client, llm)
    assert client.post(f"/api/session/{session}/answer", json={"text": "x"}).status_code == 409


# ---- notice ----------------------------------------------------------------------------------


def test_notice_before_a_decision_is_refused_with_409(client, llm) -> None:
    session = start(client)
    response = client.post(f"/api/session/{session}/notice", json={"text": SAMPLE})
    assert response.status_code == 409
    assert "decided pathway" in response.json()["detail"] and llm.requests == []


def test_notice_on_a_conflict_is_refused_with_409(client, store) -> None:
    conflict = Finished(SimpleNamespace(kind="CONFLICT"), (), {})
    session = store.create("hi", conflict)
    assert client.post(f"/api/session/{session.id}/notice", json={"text": "x"}).status_code == 409


def test_notice_gives_verdicts_fixed_lines_and_the_reply_draft(client, llm) -> None:
    _, messages = web.get_pack()
    session = decided(client, llm)
    script(llm, DEMANDS_06)
    data = client.post(f"/api/session/{session}/notice", json={"text": SAMPLE}).json()
    assert data["type"] == "notice"
    assert [v["verdict"] for v in data["verdicts"]] == [
        "SHOULD_NOT_BE_SOUGHT",
        "ALLOWED_GROUND",
        "UNLISTED_DOCUMENT",
    ]
    first = data["verdicts"][0]
    assert first["quote"] == "1. Please upload a copy of the rent agreement for the premises."
    assert first["intro"] == "Officer ne maanga hai:"
    assert first["text"].startswith("CBIC ke nirdesh ke mutabik aapke case mein yeh nahi")
    assert first["quote"] not in first["text"]
    assert first["cites"] == ["CBIC Instruction 03/2025, para 6A(iii)"]
    assert data["verdicts"][2]["cites"] == ["CBIC Instruction 03/2025, para 8(vi)"]
    assert [f["key"] for f in data["fixed"]] == ["reply_in_reg04", "no_reply_may_reject"]
    assert data["fixed"][0]["text"] == messages.notice.fixed["reply_in_reg04"].text.hi

    reply = data["reply"]
    assert reply["draft_notice"] == messages.reply.draft_notice.hi
    assert reply["letter"].startswith("Reply in FORM GST REG-04 to the notice in FORM GST REG-03")
    assert "Item 3: It is respectfully submitted" in reply["letter"]
    assert reply["checklist"][-1] == "Item 2: us document ki poori aur saaf copy lagaayein."
    assert [o["blank"] for o in reply["open_items"]] == [
        "[Reference No. of the notice]",
        "[Name of the applicant]",
    ]
    assert reply["has_ca_items"] is False


def test_notice_with_a_ca_item_says_so(client, llm) -> None:
    session = decided(client, llm, "en")
    notice = "1. Upload your recent photograph."
    script(llm, {"demands": [{"quote": notice, "kind": "unclear", "requirement": None}]})
    data = client.post(f"/api/session/{session}/notice", json={"text": notice}).json()
    assert data["verdicts"][0]["verdict"] == "NEEDS_CA" and data["verdicts"][0]["cites"] == []
    assert data["reply"]["has_ca_items"] is True
    assert data["reply"]["open_items"][1]["needs_ca"] is True


def test_notice_escalation(client, llm) -> None:
    _, messages = web.get_pack()
    session = decided(client, llm)
    script(llm, {"demands": []})
    data = client.post(f"/api/session/{session}/notice", json={"text": SAMPLE}).json()
    assert data == {"type": "escalation", "text": messages.system["notice_escalation"].hi}


def test_notice_service_unavailable(client, llm) -> None:
    _, messages = web.get_pack()
    session = decided(client, llm)
    script(llm, LLMError("Gemini call failed: ServerError: 503"))
    data = client.post(f"/api/session/{session}/notice", json={"text": SAMPLE}).json()
    assert data == {
        "type": "service_unavailable",
        "text": messages.system["service_unavailable"].hi,
    }


# ---- unknown, expired, busy, too long --------------------------------------------------------


@pytest.mark.parametrize("path", ["answer", "notice"])
def test_unknown_session_is_404(client, path) -> None:
    response = client.post(f"/api/session/nope/{path}", json={"text": "x"})
    assert response.status_code == 404 and "expired" in response.json()["detail"]


def test_session_expires_after_30_minutes_idle(client, clock) -> None:
    session = start(client)
    clock.now += TTL_S - 1
    assert client.post(f"/api/session/{session}/answer", json={"text": " "}).status_code == 200
    clock.now += TTL_S - 1  # used just now, so still alive
    assert client.post(f"/api/session/{session}/answer", json={"text": " "}).status_code == 200
    clock.now += TTL_S + 1
    assert client.post(f"/api/session/{session}/answer", json={"text": " "}).status_code == 404


def test_store_keeps_at_most_max_sessions_dropping_the_least_recently_used(clock) -> None:
    store = SessionStore(clock=clock, max_sessions=2)
    a, b = store.create("hi", None), store.create("hi", None)
    assert store.get(a.id) is a  # a is now the most recently used
    c = store.create("hi", None)
    assert store.get(b.id) is None and store.get(a.id) is a and store.get(c.id) is c
    assert len(store) == 2 and MAX_SESSIONS == 100


def test_full_store_drops_expired_sessions_first(clock) -> None:
    store = SessionStore(clock=clock, max_sessions=2)
    old = store.create("hi", None)
    clock.now += TTL_S + 1
    store.create("hi", None)
    assert len(store) == 1 and store.get(old.id) is None


def test_a_second_request_while_one_is_running_gets_409(client, store) -> None:
    session = start(client)
    store.get(session).lock.acquire()
    try:
        response = client.post(f"/api/session/{session}/answer", json={"text": "wife"})
        assert response.status_code == 409 and "previous request" in response.json()["detail"]
    finally:
        store.get(session).lock.release()


@pytest.mark.parametrize(("path", "limit"), [("answer", 1_000), ("notice", 10_000)])
def test_texts_beyond_the_limit_get_413(client, llm, path, limit) -> None:
    session = start(client)
    response = client.post(f"/api/session/{session}/{path}", json={"text": "x" * (limit + 1)})
    assert response.status_code == 413
    assert f"at most {limit:,} characters" in response.json()["detail"]
    assert llm.requests == []


def test_answer_at_the_limit_is_read(client, llm) -> None:
    session = start(client)
    script(llm, UNCLEAR)
    response = client.post(f"/api/session/{session}/answer", json={"text": "x" * 1_000})
    assert response.status_code == 200 and len(llm.requests) == 1


# ---- provider and key ------------------------------------------------------------------------


def _settings(**values) -> Settings:
    return Settings(_env_file=None, **values)  # never the real .env


@pytest.mark.parametrize(
    ("settings", "detail"),
    [
        (_settings(llm_provider="fake"), "LLM_PROVIDER is 'fake'"),
        (_settings(llm_provider="gemini"), "Cannot use the LLM: LLM_API_KEY is not set"),
    ],
)
def test_without_a_usable_provider_the_api_says_how_to_fix_it(settings, detail) -> None:
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        response = TestClient(app).post("/api/session", json={"lang": "hi"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503 and detail in response.json()["detail"]
    if "fake" in detail:
        assert "Set LLM_PROVIDER=gemini and LLM_API_KEY in .env" in response.json()["detail"]


def test_gemini_settings_give_a_gemini_provider_without_network() -> None:
    settings = _settings(llm_provider="gemini", llm_api_key=KEY, llm_thinking_level="medium")
    provider = web.get_llm(settings)
    assert isinstance(provider, GeminiProvider) and provider.model == "gemini-3.5-flash-lite"
    assert KEY not in repr(provider)


def test_get_settings_reads_dot_env_from_the_working_folder(tmp_path, monkeypatch) -> None:
    for name in ("LLM_API_KEY", "LLM_PROVIDER", "LLM_MODEL", "LLM_THINKING_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)  # an empty folder: the project's real .env is never read
    (tmp_path / ".env").write_text("LLM_PROVIDER=gemini\nLLM_MODEL=toy-model\n", encoding="utf-8")
    settings = get_settings()
    assert (settings.llm_provider, settings.llm_model) == ("gemini", "toy-model")


class LeakyModels:
    def generate_content(self, **kwargs):
        raise RuntimeError(f"403 API key {KEY} was rejected")


def test_key_never_appears_in_a_response_or_the_log(store, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    gemini = GeminiProvider(
        SecretStr(KEY), "gemini-test", SimpleNamespace(models=LeakyModels()), sleep=lambda s: None
    )
    app.dependency_overrides[web.get_store] = lambda: store
    app.dependency_overrides[web.get_llm] = lambda: gemini
    try:
        client = TestClient(app)
        created = client.post("/api/session", json={"lang": "en"})
        session = created.json()["session_id"]
        answered = client.post(f"/api/session/{session}/answer", json={"text": PREMISES_ANSWER})
    finally:
        app.dependency_overrides.clear()
    assert answered.json()["type"] == "service_unavailable"
    for response in (created, answered):
        assert KEY not in response.text and "403" not in response.text
    assert KEY not in caplog.text and "**********" in caplog.text


def test_answer_and_notice_text_are_never_logged(client, llm, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    session = decided(client, llm)
    script(llm, DEMANDS_06)
    client.post(f"/api/session/{session}/notice", json={"text": SAMPLE})
    assert "answer read: Finished" in caplog.text and "notice read: 3 demand(s)" in caplog.text
    for secret_text in (PREMISES_ANSWER, SEZ_ANSWER, "rent agreement", "SYNTHETIC-REF-0006"):
        assert secret_text not in caplog.text


# ---- decision view ---------------------------------------------------------------------------


def _explained(requirement: str, status: Status) -> ExplainedRequirement:
    return ExplainedRequirement(requirement, status, "r", None, None, None, None)


def test_every_item_of_a_conflict_goes_to_ask_ca() -> None:
    _, messages = web.get_pack()
    finished = Finished(
        SimpleNamespace(kind="CONFLICT"),
        (
            _explained("consent_letter", Status.CONFIRMED),
            _explained("consent_letter", Status.INAPPLICABLE),
        ),
        {},
    )
    view = web.decision_view(finished, messages, "en")
    assert view["kind"] == "CONFLICT" and view["upload"] == [] and view["not_needed"] == []
    assert [i["requirement"] for i in view["ask_ca"]] == ["consent_letter", "consent_letter"]
    assert view["ask_ca"][0]["text"] is None and view["ask_ca"][0]["cites"] == []


def test_conditional_goes_to_ask_ca(store) -> None:
    from manzoor_rules import Decision

    _, messages = web.get_pack()
    finished = Finished(Decision((), ()), (_explained("consent_letter", Status.CONDITIONAL),), {})
    view = web.decision_view(finished, messages, "hi")
    assert [i["requirement"] for i in view["ask_ca"]] == ["consent_letter"]


def test_default_store_is_one_shared_in_memory_store() -> None:
    assert web.get_store() is web.get_store()
    assert isinstance(web.get_store(), SessionStore)
