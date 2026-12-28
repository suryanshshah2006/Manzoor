// Manzoor demo page. Vanilla JS, no build step, no external scripts.
// Every legal text shown here comes from the API (messages.yaml via the engine and agents).
// This file only holds interface labels. Server text is always set with textContent.
"use strict";

const UI = {
  hi: {
    banner: "Synthetic demo. Kahin kuch bhi submit nahi hota.",
    chatTitle: "GST registration: aapki kaam ki jagah",
    answerLabel: "Aapka jawaab",
    send: "Bhejein",
    restart: "Phir se shuru karein",
    resultTitle: "Kya upload karna hai",
    upload: "Yeh {n} upload karein",
    answered: "Jawaab poore. Neeche dekhein.",
    askCa: "CA se poochhein",
    notNeeded: "Aapke liye zaroori nahi",
    noticeTitle: "Officer ka notice aaya hai?",
    noticeLabel: "Notice (FORM GST REG-03) ka text yahan paste karein",
    sample: "Sample notice lagaayein",
    check: "Notice check karein",
    replyTitle: "Jawaab ka draft (FORM GST REG-04)",
    copy: "Letter copy karein",
    copied: "Copy ho gaya",
    checklist: "Kya lagaana hai",
    openItems: "Kya bharna hai",
    ca: "CA",
    footer: "Sirf banaaye hue jawaab. Asli PAN, Aadhaar, GSTIN ya phone number nahi.",
    expired: "Yeh session khatam ho gaya. Phir se shuru karein.",
    failed: "Server se jawaab nahi mila. Thodi der baad phir koshish karein.",
    voice: "Bolkar jawaab dein",
    voiceStop: "Rokein aur bhejein",
    youSaid: "Aapne kaha: {text}",
    play: "Suniye",
    autoplay: "Auto-play",
    fixedTitle: "7 working days mein jawaab dein",
    chips: {
      LISTED_DOCUMENT: "Dena hai",
      ALLOWED_GROUND: "Officer maang sakte hain",
      SHOULD_NOT_BE_SOUGHT: "Nahi maanga jaana chahiye",
      QUERY_SHOULD_NOT_BE_RAISED: "Query nahi uthaani chahiye",
      UNLISTED_DOCUMENT: "List mein nahi",
      NEEDS_CA: "CA se poochhein",
      NOT_ON_THEIR_PATH: "CA se poochhein",
    },
  },
  hi_deva: {
    banner: "सिंथेटिक डेमो। कहीं कुछ भी सबमिट नहीं होता।",
    chatTitle: "GST रजिस्ट्रेशन: आपकी काम की जगह",
    answerLabel: "आपका जवाब",
    send: "भेजें",
    restart: "फिर से शुरू करें",
    resultTitle: "क्या अपलोड करना है",
    upload: "ये {n} अपलोड करें",
    answered: "जवाब पूरे। नीचे देखें।",
    askCa: "CA से पूछें",
    notNeeded: "आपके लिए ज़रूरी नहीं",
    noticeTitle: "अधिकारी का नोटिस आया है?",
    noticeLabel: "नोटिस (FORM GST REG-03) का टेक्स्ट यहाँ पेस्ट करें",
    sample: "सैंपल नोटिस लगाएँ",
    check: "नोटिस जाँचें",
    replyTitle: "जवाब का ड्राफ़्ट (FORM GST REG-04)",
    copy: "पत्र कॉपी करें",
    copied: "कॉपी हो गया",
    checklist: "क्या लगाना है",
    openItems: "क्या भरना है",
    ca: "CA",
    footer: "सिर्फ़ बनाए हुए जवाब। असली PAN, आधार, GSTIN या फ़ोन नंबर नहीं।",
    expired: "यह सेशन ख़त्म हो गया। फिर से शुरू करें।",
    failed: "सर्वर से जवाब नहीं मिला। थोड़ी देर बाद फिर कोशिश करें।",
    voice: "बोलकर जवाब दें",
    voiceStop: "रोकें और भेजें",
    youSaid: "आपने कहा: {text}",
    play: "सुनिए",
    autoplay: "ऑटो-प्ले",
    fixedTitle: "7 कार्य दिवस में जवाब दें",
    chips: {
      LISTED_DOCUMENT: "देना है",
      ALLOWED_GROUND: "अधिकारी माँग सकते हैं",
      SHOULD_NOT_BE_SOUGHT: "नहीं माँगा जाना चाहिए",
      QUERY_SHOULD_NOT_BE_RAISED: "क्वेरी नहीं उठानी चाहिए",
      UNLISTED_DOCUMENT: "सूची में नहीं",
      NEEDS_CA: "CA से पूछें",
      NOT_ON_THEIR_PATH: "CA से पूछें",
    },
  },
  en: {
    banner: "Synthetic demo. Nothing is submitted anywhere.",
    chatTitle: "GST registration: your place of business",
    answerLabel: "Your answer",
    send: "Send",
    restart: "Start again",
    resultTitle: "What to upload",
    upload: "Upload these {n}",
    answered: "All answered. See below.",
    askCa: "Ask a CA",
    notNeeded: "Not needed for you",
    noticeTitle: "Got a notice from the officer?",
    noticeLabel: "Paste the text of the notice (FORM GST REG-03)",
    sample: "Use sample notice",
    check: "Check notice",
    replyTitle: "Draft reply (FORM GST REG-04)",
    copy: "Copy letter",
    copied: "Copied",
    checklist: "What to attach",
    openItems: "What to fill in",
    ca: "CA",
    footer: "Made-up answers only. No real PAN, Aadhaar, GSTIN or phone numbers.",
    expired: "This session has ended. Start again.",
    failed: "No answer from the server. Please try again in a little while.",
    voice: "Answer by voice",
    voiceStop: "Stop and send",
    youSaid: "You said: {text}",
    play: "Listen",
    autoplay: "Auto-play",
    fixedTitle: "Reply within 7 working days",
    chips: {
      LISTED_DOCUMENT: "Provide this",
      ALLOWED_GROUND: "The officer may ask this",
      SHOULD_NOT_BE_SOUGHT: "Should not be asked",
      QUERY_SHOULD_NOT_BE_RAISED: "Query should not be raised",
      UNLISTED_DOCUMENT: "Not in the list",
      NEEDS_CA: "Ask a CA",
      NOT_ON_THEIR_PATH: "Ask a CA",
    },
  },
};

// Verdict -> card colour. provide = green; "should not be asked" = red outline; CA = gold.
const VERDICT_COLOUR = {
  LISTED_DOCUMENT: "green",
  ALLOWED_GROUND: "green",
  SHOULD_NOT_BE_SOUGHT: "red",
  QUERY_SHOULD_NOT_BE_RAISED: "red",
  UNLISTED_DOCUMENT: "red",
  NEEDS_CA: "gold",
  NOT_ON_THEIR_PATH: "gold",
};
const BLANK = /\[[^[\]]+\]/g;
const MAX_RECORDING_S = 25; // the API refuses longer recordings
const RECORDING_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/ogg"];

const state = { lang: "hi", sessionId: null, busy: false, autoplay: false };
const $ = (id) => document.getElementById(id);

function t(key) {
  return UI[state.lang][key];
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (name === "class") node.className = value;
    else node.setAttribute(name, value);
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function applyLabels() {
  document.documentElement.lang = state.lang === "en" ? "en" : "hi";
  for (const node of document.querySelectorAll("[data-i18n]")) {
    node.textContent = t(node.dataset.i18n);
  }
  for (const button of document.querySelectorAll(".lang")) {
    button.setAttribute("aria-pressed", String(button.dataset.lang === state.lang));
  }
}

// ---- API --------------------------------------------------------------------------------

class ApiError extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
  }
}

function requestOptions(body) {
  if (body === undefined) return { method: "GET" };
  if (body instanceof FormData) return { method: "POST", body }; // the browser sets the boundary
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

async function api(path, body) {
  const options = requestOptions(body);
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError(0, t("failed"));
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : t("failed");
    throw new ApiError(response.status, response.status === 404 ? t("expired") : detail);
  }
  return data;
}

// ---- chat -------------------------------------------------------------------------------

function bubble(kind, ...children) {
  const item = el("li", { class: `bubble ${kind}` }, ...children);
  $("log").append(item);
  item.scrollIntoView({ block: "nearest" });
  return item;
}

function waiting() {
  return bubble("wait", "...");
}

function setBusy(busy) {
  state.busy = busy;
  $("answer").disabled = busy;
  $("answer-form").querySelector("button[type=submit]").disabled = busy;
  if (!recorder.active) $("voice").disabled = busy;
}

function endConversation() {
  cancelRecording();
  dropQuestionPlayButtons();
  $("answer-form").hidden = true;
  $("restart-row").hidden = false;
}

// No more questions: the answer box and Send button go; one line says where to look.
function answersDone() {
  cancelRecording();
  dropQuestionPlayButtons();
  $("answer-form").hidden = true;
  $("answered").hidden = false;
}

function reducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// The top bar is fixed: keep its real height (it wraps on narrow screens) in --header-h,
// which sets the page's top padding and every section's and card's scroll-margin-top.
function trackHeaderHeight() {
  const header = document.querySelector(".topbar");
  const update = () => {
    document.documentElement.style.setProperty("--header-h", `${header.offsetHeight}px`);
  };
  update();
  if ("ResizeObserver" in window) new ResizeObserver(update).observe(header);
  else window.addEventListener("resize", update);
}

function showTurn(turn) {
  if (turn.type === "question") {
    const reask = turn.reask ? el("span", { class: "reask" }, turn.reask) : null;
    dropQuestionPlayButtons(); // only the current question can be read out
    bubble("bot", reask, turn.question, playButton("question"));
    $("answer").focus();
    if (state.autoplay) playSpeech("question");
  } else if (turn.type === "escalation") {
    bubble("note", turn.text);
    answersDone();
    $("restart-row").hidden = false;
  } else if (turn.type === "service_unavailable") {
    bubble("note", turn.text);
  } else if (turn.type === "decision") {
    answersDone();
    showDecision(turn);
  }
}

async function startSession() {
  state.sessionId = null;
  $("log").replaceChildren();
  for (const id of ["result", "notice", "reply"]) $(id).hidden = true;
  $("verdicts").replaceChildren();
  $("notice-status").replaceChildren();
  $("reply-body").replaceChildren();
  cancelRecording();
  stopSpeech();
  $("answer-form").hidden = false;
  $("answered").hidden = true;
  $("restart-row").hidden = true;
  setBusy(true);
  const wait = waiting();
  try {
    const data = await api("/api/session", { lang: state.lang });
    state.sessionId = data.session_id;
    wait.remove();
    setBusy(false);
    showTurn(data);
  } catch (error) {
    wait.remove();
    bubble("note", error.message);
    endConversation();
  }
}

async function sendAnswer(event) {
  event.preventDefault();
  if (state.busy || !state.sessionId) return;
  const text = $("answer").value;
  bubble("me", text);
  $("answer").value = "";
  setBusy(true);
  const wait = waiting();
  try {
    const turn = await api(`/api/session/${state.sessionId}/answer`, { text });
    wait.remove();
    setBusy(false);
    showTurn(turn);
  } catch (error) {
    wait.remove();
    setBusy(false);
    bubble("note", error.message);
    if (error.status === 404 || error.status === 409) endConversation();
  }
}

// ---- decision ---------------------------------------------------------------------------

function citeLine(cites) {
  return cites.length ? el("span", { class: "cite" }, cites.join("; ")) : null;
}

function itemList(items) {
  return el(
    "ul",
    {},
    ...items.map((item) =>
      el(
        "li",
        {},
        el("span", { class: "item-name" }, item.name),
        item.text ? el("span", { class: "item-text" }, item.text) : null,
        citeLine(item.cites),
      ),
    ),
  );
}

function showDecision(decision) {
  const cards = [];
  if (decision.upload.length) {
    const head = el(
      "div",
      { class: "card-head" },
      el("h3", {}, t("upload").replace("{n}", decision.upload.length)),
      playButton("result_summary"),
    );
    cards.push(el("section", { class: "card green" }, head, itemList(decision.upload)));
  }
  if (decision.ask_ca.length) {
    cards.push(el("section", { class: "card gold" }, el("h3", {}, t("askCa")), itemList(decision.ask_ca)));
  }
  if (decision.not_needed.length) {
    cards.push(
      el(
        "details",
        { class: "card" },
        el("summary", {}, `${t("notNeeded")} (${decision.not_needed.length})`),
        itemList(decision.not_needed),
      ),
    );
  }
  $("result-cards").replaceChildren(...cards);
  $("result").hidden = false;
  if (decision.kind === "DECISION") $("notice").hidden = false;
  if (state.autoplay && decision.upload.length) playSpeech("result_summary");
}

// ---- voice ------------------------------------------------------------------------------
// Audio goes to our own API only. Nothing is kept: the recording is dropped once it is sent,
// and spoken audio is a blob: URL that is revoked when it ends.

const recorder = { active: false, media: null, stream: null, chunks: [], started: 0, timer: null, cancelled: false };
let speech = null; // { audio, url } of what is playing now

function recordingType() {
  if (!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder)) return null;
  return RECORDING_TYPES.find((type) => MediaRecorder.isTypeSupported(type)) || null;
}

// No microphone, no support or permission denied: the voice button just goes away.
function hideVoice() {
  $("voice-row").hidden = true;
}

function clock(seconds) {
  const s = Math.floor(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function showRecording(active) {
  recorder.active = active;
  $("voice").setAttribute("aria-pressed", String(active));
  $("voice").textContent = t(active ? "voiceStop" : "voice");
  $("voice-timer").hidden = !active;
  $("voice-timer").textContent = `0:00 / ${clock(MAX_RECORDING_S)}`;
}

async function toggleRecording() {
  if (recorder.active) {
    stopRecording();
    return;
  }
  if (state.busy || !state.sessionId) return;
  const type = recordingType();
  if (!type) {
    hideVoice();
    return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    hideVoice();
    return;
  }
  stopSpeech();
  const media = new MediaRecorder(stream, { mimeType: type });
  Object.assign(recorder, { media, stream, chunks: [], started: performance.now(), cancelled: false });
  media.addEventListener("dataavailable", (event) => {
    if (event.data.size) recorder.chunks.push(event.data);
  });
  media.addEventListener("stop", finishRecording);
  media.start();
  showRecording(true);
  recorder.timer = setInterval(() => {
    const elapsed = (performance.now() - recorder.started) / 1000;
    $("voice-timer").textContent = `${clock(elapsed)} / ${clock(MAX_RECORDING_S)}`;
    if (elapsed >= MAX_RECORDING_S - 0.3) stopRecording(); // stay inside the API's limit
  }, 200);
}

function stopRecording() {
  clearInterval(recorder.timer);
  if (recorder.media && recorder.media.state !== "inactive") recorder.media.stop();
}

function cancelRecording() {
  if (!recorder.active) return;
  recorder.cancelled = true;
  stopRecording();
}

async function finishRecording() {
  const seconds = Math.min((performance.now() - recorder.started) / 1000, MAX_RECORDING_S);
  for (const track of recorder.stream.getTracks()) track.stop(); // the mic light goes off
  const type = recorder.media.mimeType || RECORDING_TYPES[0];
  const blob = new Blob(recorder.chunks, { type });
  recorder.chunks = [];
  showRecording(false);
  if (recorder.cancelled || !blob.size || !state.sessionId) return;
  const form = new FormData();
  form.append("audio", blob, type.includes("ogg") ? "answer.ogg" : "answer.webm");
  form.append("duration_s", seconds.toFixed(2));
  setBusy(true);
  const wait = waiting();
  try {
    const turn = await api(`/api/session/${state.sessionId}/voice-answer`, form);
    wait.remove();
    setBusy(false);
    if (turn.heard) bubble("me", t("youSaid").replace("{text}", turn.heard));
    showTurn(turn);
  } catch (error) {
    wait.remove();
    setBusy(false);
    bubble("note", error.message);
    if (error.status === 404 || error.status === 409) endConversation();
  }
}

function playButton(what) {
  const button = el("button", { type: "button", class: "play", "aria-label": t("play"), title: t("play"), "data-what": what }, "\u25B6");
  button.addEventListener("click", () => playSpeech(what, button));
  return button;
}

function dropQuestionPlayButtons() {
  for (const button of $("log").querySelectorAll('.play[data-what="question"]')) button.remove();
}

function stopSpeech() {
  if (!speech) return;
  speech.audio.pause();
  URL.revokeObjectURL(speech.url);
  speech = null;
}

// Quietly does nothing if speech is unavailable: the text is always on screen.
async function playSpeech(what, button) {
  if (!state.sessionId) return;
  stopSpeech();
  button?.setAttribute("aria-busy", "true");
  try {
    const response = await fetch(`/api/session/${state.sessionId}/speak`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ what }),
    });
    if (!response.ok) return;
    const url = URL.createObjectURL(await response.blob());
    const audio = new Audio(url);
    speech = { audio, url };
    audio.addEventListener("ended", () => {
      if (speech?.audio === audio) stopSpeech();
    });
    await audio.play().catch(() => {}); // the browser may refuse auto-play: fine
  } catch {
    // network error: nothing to play
  } finally {
    button?.removeAttribute("aria-busy");
  }
}

// ---- notice -----------------------------------------------------------------------------

async function useSample() {
  try {
    const data = await api("/api/sample-notice");
    $("notice-text").value = data.text;
    $("notice-text").focus();
  } catch (error) {
    $("notice-status").replaceChildren(el("p", { class: "bubble note" }, error.message));
  }
}

async function checkNotice(event) {
  event.preventDefault();
  if (state.busy || !state.sessionId) return;
  const button = $("notice-form").querySelector("button[type=submit]");
  button.disabled = true;
  state.busy = true;
  $("verdicts").replaceChildren();
  $("reply").hidden = true;
  $("notice-status").replaceChildren(el("p", { class: "bubble wait" }, "..."));
  try {
    const data = await api(`/api/session/${state.sessionId}/notice`, { text: $("notice-text").value });
    $("notice-status").replaceChildren();
    if (data.type === "notice") {
      showVerdicts(data);
      $("verdicts").firstElementChild?.scrollIntoView({
        behavior: reducedMotion() ? "auto" : "smooth",
        block: "start",
      });
      showReply(data.reply);
    } else {
      $("notice-status").replaceChildren(el("p", { class: "bubble note" }, data.text));
    }
  } catch (error) {
    $("notice-status").replaceChildren(el("p", { class: "bubble note" }, error.message));
  } finally {
    button.disabled = false;
    state.busy = false;
  }
}

function showVerdicts(data) {
  const cards = data.verdicts.map((v) =>
    el(
      "article",
      { class: `card ${VERDICT_COLOUR[v.verdict] || "gold"}` },
      el("span", { class: "chip" }, t("chips")[v.verdict] || t("chips").NEEDS_CA),
      v.intro ? el("p", { class: "intro" }, v.intro) : null,
      el("blockquote", {}, v.quote),
      el("p", {}, v.text),
      citeLine(v.cites),
    ),
  );
  // 8(vii) reply deadline and 8(viii) may reject: one boxed card under one heading.
  const fixed = el(
    "section",
    { class: "card fixed" },
    el("h3", {}, t("fixedTitle")),
    ...data.fixed.map((line) => el("p", {}, line.text, citeLine(line.cites))),
  );
  $("verdicts").replaceChildren(...cards, fixed);
}

// ---- reply ------------------------------------------------------------------------------

function letterWithBlanks(letter) {
  const pre = el("pre", { class: "letter", id: "letter", tabindex: "0" });
  let last = 0;
  for (const match of letter.matchAll(BLANK)) {
    pre.append(letter.slice(last, match.index), el("mark", {}, match[0]));
    last = match.index + match[0].length;
  }
  pre.append(letter.slice(last));
  return pre;
}

async function copyLetter(letter, status) {
  try {
    await navigator.clipboard.writeText(letter);
  } catch {
    const range = document.createRange();
    range.selectNodeContents($("letter"));
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    document.execCommand("copy");
  }
  status.textContent = t("copied");
}

function showReply(reply) {
  const status = el("span", { class: "copied", role: "status" });
  const copy = el("button", { type: "button", class: "btn btn-line" }, t("copy"));
  copy.addEventListener("click", () => copyLetter(reply.letter, status));
  const lists = el("div", { class: "reply-list" });
  if (reply.checklist.length) {
    lists.append(el("h3", {}, t("checklist")), el("ul", {}, ...reply.checklist.map((x) => el("li", {}, x))));
  }
  lists.append(
    el("h3", {}, t("openItems")),
    el(
      "ul",
      {},
      ...reply.open_items.map((item) =>
        el("li", {}, item.text, item.needs_ca ? el("span", { class: "ca-flag" }, t("ca")) : null),
      ),
    ),
  );
  $("reply-body").replaceChildren(
    el("p", { class: "draft-notice" }, reply.draft_notice),
    letterWithBlanks(reply.letter),
    el("div", { class: "copy-row" }, copy, status),
    lists,
  );
  $("reply").hidden = false;
}

// ---- wiring -----------------------------------------------------------------------------

function setLanguage(lang) {
  if (lang === state.lang) return;
  state.lang = lang;
  applyLabels();
  startSession(); // restarts in the new language; drops a recording in progress
}

document.addEventListener("DOMContentLoaded", () => {
  for (const button of document.querySelectorAll(".lang")) {
    button.addEventListener("click", () => setLanguage(button.dataset.lang));
  }
  $("answer-form").addEventListener("submit", sendAnswer);
  $("answer").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      $("answer-form").requestSubmit();
    }
  });
  $("restart").addEventListener("click", startSession);
  $("sample").addEventListener("click", useSample);
  $("notice-form").addEventListener("submit", checkNotice);
  $("voice").addEventListener("click", toggleRecording);
  $("autoplay").addEventListener("change", (event) => {
    state.autoplay = event.target.checked;
  });
  $("voice-row").hidden = !recordingType();
  trackHeaderHeight();
  applyLabels();
  startSession();
});
