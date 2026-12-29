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
    unavailable: "Abhi system mein dikkat hai. Thodi der baad phir koshish karein.",
    pause: "Rokein",
    seek: "Kahan se sunein",
    speed: "Raftaar",
    voice: "Bolkar jawaab dein",
    voiceStop: "Rokein aur bhejein",
    youSaid: "Aapne kaha: {text}",
    whatifVoice: "Bolkar poochhein",
    play: "Suniye",
    autoplay: "Auto-play",
    fixedTitle: "7 working days mein jawaab dein",
    takePhoto: "Photo lein",
    snap: "Photo kheenchein",
    retake: "Dobara",
    closeCamera: "Band karein",
    cameraPreview: "Camera ka preview",
    cameraFailed: "Camera nahi khul paaya. Aap file chun kar bhej sakte hain.",
    chooseFile: "File chunein",
    checking: "Dekh rahe hain…",
    docChips: { OK: "OK", CHECK: "CHECK", FIX: "FIX", ASK_CA: "CA se baat karein" },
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
    unavailable: "अभी सिस्टम में दिक़्क़त है। थोड़ी देर बाद फिर कोशिश करें।",
    pause: "रोकें",
    seek: "कहाँ से सुनें",
    speed: "रफ़्तार",
    voice: "बोलकर जवाब दें",
    voiceStop: "रोकें और भेजें",
    youSaid: "आपने कहा: {text}",
    whatifVoice: "बोलकर पूछें",
    play: "सुनिए",
    autoplay: "ऑटो-प्ले",
    fixedTitle: "7 कार्य दिवस में जवाब दें",
    takePhoto: "फ़ोटो लें",
    snap: "फ़ोटो खींचें",
    retake: "दोबारा",
    closeCamera: "बंद करें",
    cameraPreview: "कैमरे का प्रीव्यू",
    cameraFailed: "कैमरा नहीं खुल पाया। आप फ़ाइल चुनकर भेज सकते हैं।",
    chooseFile: "फ़ाइल चुनें",
    checking: "देख रहे हैं…",
    docChips: { OK: "OK", CHECK: "CHECK", FIX: "FIX", ASK_CA: "CA से बात करें" },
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
    unavailable: "The system has a problem right now. Please try again in a little while.",
    pause: "Pause",
    seek: "Position",
    speed: "Speed",
    voice: "Answer by voice",
    voiceStop: "Stop and send",
    youSaid: "You said: {text}",
    whatifVoice: "Ask by voice",
    play: "Listen",
    autoplay: "Auto-play",
    fixedTitle: "Reply within 7 working days",
    takePhoto: "Take a photo",
    snap: "Take the photo",
    retake: "Retake",
    closeCamera: "Close",
    cameraPreview: "Camera preview",
    cameraFailed: "The camera could not be opened. You can choose a file instead.",
    chooseFile: "Choose a file",
    checking: "Checking…",
    docChips: { OK: "OK", CHECK: "CHECK", FIX: "FIX", ASK_CA: "Talk to a CA" },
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
// Document check verdict -> card colour.
const DOC_COLOUR = { OK: "green", CHECK: "gold", FIX: "red", ASK_CA: "gold" };
const PHOTO_TYPES = "image/jpeg,image/png";
const DOC_TYPES = "image/jpeg,image/png,application/pdf";
const MAX_PHOTO_SIDE = 2000; // photos are shrunk to this long side before upload
const PHOTO_QUALITY = 0.85;
const BLANK = /\[[^[\]]+\]/g;
const MAX_RECORDING_S = 25; // the API refuses longer recordings
const RECORDING_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/ogg"];

const state = { lang: "hi", sessionId: null, busy: false, autoplay: false, uploadsReady: false, handoff: null };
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
  if (body instanceof Blob) {
    // A document: the file itself is the body, its type in Content-Type (no multipart).
    return { method: "POST", headers: { "Content-Type": body.type || "application/octet-stream" }, body };
  }
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

// Our own errors say "source": "manzoor". Anything else (no answer, not JSON, a framework
// 404/405/5xx) shows the service_unavailable text; the status goes to the console only.
async function api(path, body) {
  let response;
  try {
    response = await fetch(path, requestOptions(body));
  } catch {
    console.warn(`Manzoor API: no answer from ${path}`);
    throw new ApiError(0, t("unavailable"));
  }
  const data = await response.json().catch(() => null);
  const ours = data !== null && data.source === "manzoor" && typeof data.detail === "string";
  if (!response.ok) {
    if (!ours) {
      console.warn(`Manzoor API: HTTP ${response.status} from ${path}`);
      throw new ApiError(response.status, t("unavailable"));
    }
    throw new ApiError(response.status, response.status === 404 ? t("expired") : data.detail);
  }
  if (data === null) {
    console.warn(`Manzoor API: a reply from ${path} that is not JSON`);
    throw new ApiError(response.status, t("unavailable"));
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
  if (!capture.active) $("voice").disabled = busy;
  for (const node of document.querySelectorAll(".whatif-control")) {
    if (!(capture.active && node === capture.ui?.button)) node.disabled = busy;
  }
}

function endConversation() {
  cancelRecording();
  $("answer-form").hidden = true;
  $("restart-row").hidden = false;
}

// No more questions: the answer box and Send button go; one line says where to look.
function answersDone() {
  cancelRecording();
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

// After the decision, a name the document check needs is asked in the chat: the answer box
// comes back for it.
function askInChat() {
  $("answer-form").hidden = false;
  $("answered").hidden = true;
}

function showTurn(turn) {
  if (turn.type === "question") {
    const reask = turn.reask ? el("span", { class: "reask" }, turn.reask) : null;
    const request = turn.detail
      ? { what: "detail", fact: turn.detail, reask: Boolean(turn.reask) }
      : { what: "question", fact: turn.fact, reask: Boolean(turn.reask), outcome: Boolean(turn.outcome) };
    const voice = player(request);
    bubble("bot", reask, turn.question, voice.node);
    $("answer").focus();
    if (state.autoplay) voice.play();
  } else if (turn.type === "details_done") {
    answersDone();
    setUploadsReady(true);
  } else if (turn.type === "escalation") {
    bubble("note", turn.text);
    if (turn.handoff) {
      state.handoff = turn.handoff;
      bubble("bot", handoffBox());
    }
    answersDone();
    $("restart-row").hidden = false;
  } else if (turn.type === "service_unavailable") {
    bubble("note", turn.text);
  } else if (turn.type === "decision") {
    answersDone();
    showDecision(turn);
    if (turn.next) {
      askInChat();
      showTurn(turn.next);
    } else {
      setUploadsReady(true);
    }
  }
}

async function startSession() {
  state.sessionId = null;
  state.uploadsReady = false;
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
  state.handoff = decision.handoff;
  const cards = [];
  const summary = decision.upload.length ? player({ what: "result_summary" }) : null;
  if (summary) {
    const title = el("h3", {}, t("upload").replace("{n}", decision.upload.length));
    const docs = decision.documents;
    cards.push(
      el(
        "section",
        { class: "card green" },
        title,
        summary.node,
        docs ? el("p", { class: "doc-tip" }, docs.upload) : null,
        uploadList(decision.upload),
        docs ? el("p", { class: "final-say" }, docs.final_say) : null,
      ),
    );
  }
  if (decision.preflight) cards.push(preflightSection(decision.preflight));
  if (decision.ask_ca.length) {
    cards.push(
      el("section", { class: "card gold" }, el("h3", {}, t("askCa")), itemList(decision.ask_ca), handoffBox()),
    );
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
  if (decision.whatif) cards.push(whatifSection(decision.whatif));
  cards.push(el("section", { class: "card handoff-card" }, handoffBox()));
  $("result-cards").replaceChildren(...cards);
  $("result").hidden = false;
  if (decision.kind === "DECISION") $("notice").hidden = false;
  if (state.autoplay && summary) summary.play();
}

// ---- document check ---------------------------------------------------------------------
// Each item the check can read gets two buttons: take a photo (camera) or choose a file
// (photo or PDF). A photo is shrunk first; the file goes as the request body (no multipart)
// and is not kept anywhere on the page once it is sent.

let checksShown = 0; // a new number per result, so its audio is never an older result's

function uploadList(items) {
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
        item.check ? documentSlot(item) : null,
        item.not_checked ? el("p", { class: "doc-unchecked" }, item.not_checked) : null,
      ),
    ),
  );
}

function documentSlot(item) {
  const result = el("div", { class: "doc-result", "aria-live": "polite" });
  const photo = picker(t("takePhoto"), PHOTO_TYPES, true, item, result);
  const file = picker(t("chooseFile"), DOC_TYPES, false, item, result);
  return el(
    "div",
    { class: "doc-check" },
    el("div", { class: "doc-buttons" }, photo.button, file.button),
    photo.input,
    file.input,
    result,
  );
}

function picker(label, accept, camera, item, result) {
  const attrs = { type: "file", accept, class: "visually-hidden", tabindex: "-1", "aria-hidden": "true" };
  if (camera) attrs.capture = "environment"; // the back camera; this one cannot pick a PDF
  const input = el("input", attrs);
  const button = el("button", { type: "button", class: "btn btn-line doc-button" }, label);
  button.disabled = !state.uploadsReady;
  button.addEventListener("click", () => {
    if (camera && !captureWorks()) openCamera(item, button, result, input);
    else input.click();
  });
  input.addEventListener("change", () => {
    const chosen = input.files[0];
    input.value = ""; // the same file can be picked again
    if (chosen) checkDocument(item, chosen, button, result);
  });
  return { button, input };
}

// ---- camera on a laptop -----------------------------------------------------------------
// A phone or tablet opens its camera for <input capture>; a laptop ignores capture and shows
// the file picker. There, "Photo lein" opens a dialog with a live preview instead. The photo
// is drawn on a canvas, sent as a JPEG through checkDocument (the same path and limits as a
// chosen file) and then dropped. The camera is stopped whenever the dialog closes: send,
// close, Escape, an error, or the page being hidden.

const camera = { dialog: null, stream: null };

// Touch-first devices and mobile browsers honour capture: keep the plain input there.
function captureWorks() {
  if (navigator.userAgentData?.mobile) return true;
  if (/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent)) return true;
  return window.matchMedia("(pointer: coarse)").matches;
}

function stopCamera() {
  for (const track of camera.stream?.getTracks() || []) track.stop();
  camera.stream = null;
}

function closeCamera() {
  if (camera.dialog?.open) camera.dialog.close(); // -> the close event stops the camera
  else stopCamera();
}

// No camera, no permission or not a secure origin: say so, then the file picker.
function cameraFailed(result, input) {
  closeCamera();
  result.replaceChildren(el("p", { class: "bubble note camera-failed" }, t("cameraFailed")));
  input.click(); // may be refused without a fresh click: the "choose a file" button stays
}

async function openCamera(item, button, result, input) {
  if (state.busy || !state.sessionId || camera.dialog) return;
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    cameraFailed(result, input);
    return;
  }
  try {
    camera.stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } },
    });
  } catch (error) {
    console.warn(`Manzoor camera: ${error?.name || "error"}`); // the name only
    cameraFailed(result, input);
    return;
  }
  const video = el("video", { class: "camera-video", autoplay: "", playsinline: "", "aria-label": t("cameraPreview") });
  video.muted = true;
  video.srcObject = camera.stream;
  const canvas = el("canvas", { class: "camera-shot", hidden: "", "aria-label": t("takePhoto") });
  const snap = el("button", { type: "button", class: "btn btn-ink camera-snap", autofocus: "" }, t("snap"));
  const retake = el("button", { type: "button", class: "btn btn-line camera-retake", hidden: "" }, t("retake"));
  const send = el("button", { type: "button", class: "btn btn-ink camera-send", hidden: "" }, t("send"));
  const close = el("button", { type: "button", class: "btn btn-line camera-close" }, t("closeCamera"));
  const title = el("h2", { id: "camera-title", class: "camera-title" }, t("takePhoto"));
  const dialog = el(
    "dialog",
    { class: "camera", "aria-labelledby": "camera-title" },
    title,
    el("div", { class: "camera-frame" }, video, canvas),
    el("div", { class: "camera-actions" }, snap, retake, send, close),
  );
  let photo = null; // the snapshot, until it is sent or the dialog closes
  const showShot = (taken) => {
    video.hidden = taken;
    canvas.hidden = !taken;
    snap.hidden = taken;
    retake.hidden = !taken;
    send.hidden = !taken;
    (taken ? send : snap).focus();
  };
  snap.addEventListener("click", async () => {
    try {
      const scale = Math.min(1, MAX_PHOTO_SIDE / Math.max(video.videoWidth, video.videoHeight));
      if (!video.videoWidth || !Number.isFinite(scale)) return; // no frame yet
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
      photo = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", PHOTO_QUALITY));
      if (photo) showShot(true);
    } catch {
      cameraFailed(result, input);
    }
  });
  retake.addEventListener("click", () => {
    photo = null;
    showShot(false);
  });
  send.addEventListener("click", () => {
    const file = photo && new File([photo], "photo.jpg", { type: "image/jpeg" });
    photo = null;
    dialog.close();
    if (file) checkDocument(item, file, button, result);
  });
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    stopCamera();
    photo = null;
    canvas.width = 0; // drops the drawn photo
    video.srcObject = null;
    dialog.remove();
    camera.dialog = null;
    button.focus();
  });
  for (const track of camera.stream.getTracks()) {
    track.addEventListener("ended", () => cameraFailed(result, input)); // unplugged, revoked
  }
  camera.dialog = dialog;
  document.body.append(dialog);
  dialog.showModal(); // Escape closes it; focus stays inside
}

// A JPEG or PNG longer than MAX_PHOTO_SIDE is redrawn smaller as a JPEG. Anything else (a
// PDF, a small photo, one the browser cannot decode) is sent as it is: the server decides.
async function shrinkPhoto(file) {
  if (!PHOTO_TYPES.split(",").includes(file.type)) return file;
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return file;
  }
  const scale = MAX_PHOTO_SIDE / Math.max(bitmap.width, bitmap.height);
  if (scale >= 1) {
    bitmap.close();
    return file;
  }
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#ffffff"; // a PNG's transparent parts: white, as JPEG has no transparency
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", PHOTO_QUALITY));
  return blob || file;
}

function setUploadsReady(ready) {
  state.uploadsReady = ready;
  for (const button of document.querySelectorAll(".doc-button")) button.disabled = !ready;
}

async function checkDocument(item, file, button, result) {
  if (state.busy || !state.sessionId) return;
  state.busy = true;
  const label = button.textContent;
  for (const other of document.querySelectorAll(".doc-button")) other.disabled = true;
  button.textContent = t("checking");
  result.replaceChildren();
  try {
    const path = `/api/session/${state.sessionId}/document/${encodeURIComponent(item.requirement)}`;
    const data = await api(path, await shrinkPhoto(file));
    if (data.type === "document") showCheck(data, result);
    else result.replaceChildren(el("p", { class: "bubble note" }, data.text));
  } catch (error) {
    result.replaceChildren(el("p", { class: "bubble note" }, error.message));
  } finally {
    button.textContent = label;
    state.busy = false;
    setUploadsReady(state.uploadsReady);
  }
}

function showCheck(data, result) {
  checksShown += 1;
  const voice = player({ what: "document", item: data.item, n: checksShown });
  result.replaceChildren(
    el(
      "div",
      { class: `doc-card ${DOC_COLOUR[data.verdict] || "gold"}` },
      el("span", { class: "chip" }, t("docChips")[data.verdict] || t("docChips").ASK_CA),
      el("p", { class: "doc-headline" }, data.headline),
      ...data.findings.map((finding) => el("p", {}, finding.text)),
      el("span", { class: "cite" }, data.cite),
      voice.node,
      data.verdict === "ASK_CA" ? handoffBox() : null,
    ),
  );
  if (state.autoplay) voice.play();
}

// ---- pre-flight: "Officer ki nazar se" --------------------------------------------------
// The file as an officer would see it, from the decision and the checks so far. It can run
// before or after uploads; each run replaces the last one. No score, counts only.

let preflightsShown = 0; // a new number per run, so its audio is never an older run's
const PREFLIGHT_COLOUR = {
  WILL_LIKELY_BE_ASKED: "red",
  MAY_BE_ASKED: "gold",
  SHOULD_NOT_BE_ASKED: "ink",
  ASK_CA: "gold",
};

function preflightSection(texts) {
  const result = el("div", { class: "preflight-result", "aria-live": "polite" });
  const button = el("button", { type: "button", class: "btn btn-line preflight-button" }, texts.button);
  button.addEventListener("click", () => runPreflight(button, result));
  return el("section", { class: "card preflight" }, el("h3", {}, texts.title), button, result);
}

async function runPreflight(button, result) {
  if (state.busy || !state.sessionId) return;
  state.busy = true;
  button.disabled = true;
  result.replaceChildren(el("p", { class: "bubble wait" }, "..."));
  try {
    showPreflight(await api(`/api/session/${state.sessionId}/preflight`, {}), result);
  } catch (error) {
    result.replaceChildren(el("p", { class: "bubble note" }, error.message));
  } finally {
    button.disabled = false;
    state.busy = false;
  }
}

function showPreflight(data, result) {
  preflightsShown += 1;
  const voice = player({ what: "preflight", n: preflightsShown });
  const groups = data.groups.map((group) =>
    el(
      "div",
      { class: `pf-group ${PREFLIGHT_COLOUR[group.kind] || "gold"}` },
      el("span", { class: "chip" }, group.chip),
      el("h4", {}, group.heading),
      el("ul", {}, ...group.items.map(preflightItem)),
      group.kind === "ASK_CA" ? handoffBox() : null,
    ),
  );
  result.replaceChildren(
    el("p", { class: "pf-summary" }, data.summary),
    voice.node,
    ...groups,
    el("p", { class: "final-say" }, data.final_say),
  );
  if (state.autoplay) voice.play();
}

function preflightItem(item) {
  const reply = item.reply
    ? el(
        "details",
        { class: "pf-reply" },
        el("summary", {}, item.reply.label),
        el("p", { class: "draft-notice" }, item.reply.draft_notice),
        el("p", { class: "letter" }, item.reply.text),
        citeLine(item.reply.cites),
      )
    : null;
  return el(
    "li",
    {},
    el("span", { class: "item-name" }, item.name),
    el("span", { class: "item-text" }, item.text),
    ...item.findings.map((text) => el("span", { class: "item-text pf-finding" }, text)),
    citeLine(item.cites),
    reply,
  );
}

// ---- what-if ----------------------------------------------------------------------------
// "Kya hota agar...?": a typed or spoken question, or an example chip (sent as its fact and
// value, no LLM call). The server runs the rules on a copy of his answers: nothing he has
// changes. A new question replaces the last result.

const WHATIF_COLOUR = { added: "green", removed: "ink", no_longer_ca: "ink", ask_ca: "gold" };

function whatifSection(box) {
  const field = el("textarea", { id: "whatif-text", class: "whatif-control", rows: "2", maxlength: "1000" });
  const ask = el("button", { type: "submit", class: "btn btn-ink whatif-control" }, box.button);
  const voice = el("button", { type: "button", class: "btn btn-line whatif-control whatif-voice", "aria-pressed": "false" }, t("whatifVoice"));
  const level = el("span", { class: "voice-level", "aria-hidden": "true", hidden: "" }, el("span"));
  const timer = el("span", { class: "voice-timer", hidden: "" });
  const said = el("div", { class: "whatif-said", "aria-live": "polite" });
  const result = el("div", { class: "whatif-result", "aria-live": "polite" });
  const ui = { button: voice, timer, level, out: said, result, idle: "whatifVoice" };
  const form = el(
    "form",
    { class: "answer whatif-form", autocomplete: "off" },
    el("label", { for: "whatif-text", class: "whatif-label" }, box.label),
    field,
    ask,
    voiceSupport() ? el("div", { class: "voice-row" }, voice, level, timer) : null,
  );
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const text = field.value.trim();
    if (!text) return;
    field.value = "";
    runWhatIf({ text }, text, ui);
  });
  field.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  voice.addEventListener("click", () => toggleRecording("whatif", ui));
  const chips = box.chips.map((chip) => {
    const button = el("button", { type: "button", class: "btn btn-line whatif-chip whatif-control" }, chip.text);
    button.addEventListener("click", () => runWhatIf({ fact: chip.fact, value: chip.value }, chip.text, ui));
    return button;
  });
  return el(
    "section",
    { class: "card whatif" },
    el("h3", {}, box.title),
    chips.length ? el("div", { class: "whatif-chips" }, ...chips) : null,
    form,
    said,
    result,
  );
}

async function runWhatIf(body, asked, ui) {
  if (state.busy || !state.sessionId) return;
  ui.out.replaceChildren(el("p", { class: "bubble me" }, asked));
  ui.result.replaceChildren(el("p", { class: "bubble wait" }, "..."));
  setBusy(true);
  try {
    showWhatIf(await api(`/api/session/${state.sessionId}/whatif`, body), ui);
  } catch (error) {
    ui.result.replaceChildren(el("p", { class: "bubble note" }, error.message));
  } finally {
    setBusy(false);
  }
}

function showWhatIf(data, ui) {
  if (data.status !== "result") {
    ui.result.replaceChildren(el("p", { class: "bubble note" }, data.text));
    return;
  }
  const voice = player({ what: "whatif", fact: data.fact, value: data.value });
  const parts = [el("p", { class: "whatif-changed" }, data.changed), voice.node];
  if (data.more_question) {
    parts.push(
      el("p", { class: "whatif-more" }, data.more_question.text),
      el("p", { class: "whatif-question" }, data.more_question.question),
    );
  }
  if (data.no_change) parts.push(el("p", { class: "whatif-none" }, data.no_change));
  for (const group of data.groups) {
    if (group.key === "unchanged") {
      parts.push(
        el(
          "details",
          { class: "wi-group" },
          el("summary", {}, `${group.heading} (${group.items.length})`),
          itemList(group.items),
        ),
      );
    } else {
      parts.push(
        el(
          "div",
          { class: `wi-group ${WHATIF_COLOUR[group.key] || "gold"}` },
          el("h4", {}, group.heading),
          group.note ? el("p", { class: "whatif-ca" }, group.note) : null,
          group.items.length ? itemList(group.items) : null,
        ),
      );
    }
  }
  parts.push(el("p", { class: "final-say" }, data.final_say));
  ui.result.replaceChildren(el("div", { class: "whatif-card" }, ...parts));
  if (state.autoplay) voice.play();
}

// ---- voice ------------------------------------------------------------------------------
// Live: an AudioWorklet turns the microphone into 16 kHz PCM16 frames (~100 ms each), sent
// over a WebSocket to our own server, which relays them to Sarvam; partial text shows as it
// comes. The page keeps its own copy of those frames: if the WebSocket fails at any point,
// that copy is uploaded as a WAV to /voice-answer instead. Browsers without AudioWorklet
// record with MediaRecorder and upload. Nothing is kept once the answer is sent.

const STREAM_RATE = 16000;
const MAX_STREAM_BYTES = MAX_RECORDING_S * STREAM_RATE * 2;
const AUTO_STOP_MS = 1500; // after the server reports that the speech has ended
const FINAL_TIMEOUT_MS = 15000; // after stop: no transcript by then -> upload instead
const SILENCE_CHECK_MS = 2000; // live capture this long with no sound -> record instead
const SILENT_RMS = 1e-4; // about -80 dBFS: below a real microphone's noise floor
const RESUME_WAIT_MS = 1000; // how long to wait for the AudioContext to start running

// Debug only: states, counts and levels. Never audio, partials or transcripts.
function voiceDebug(what, details) {
  console.debug(`Manzoor voice: ${what}`, details ?? "");
}

const capture = { active: false };

// The chat's voice controls. A what-if box passes its own (see whatifSection).
function chatVoice() {
  return { button: $("voice"), timer: $("voice-timer"), level: $("voice-level"), out: null, idle: "voice" };
}

// A bubble for the recording in progress: in the chat, or in the what-if box.
function voiceBubble(kind, ...children) {
  if (capture.purpose !== "whatif") return bubble(kind, ...children);
  const node = el("p", { class: `bubble ${kind}` }, ...children);
  capture.ui.out.append(node);
  return node;
}

function recordingType() {
  if (!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder)) return null;
  return RECORDING_TYPES.find((type) => MediaRecorder.isTypeSupported(type)) || null;
}

function voiceSupport() {
  if (!navigator.mediaDevices?.getUserMedia) return null;
  if (window.AudioContext && window.AudioWorkletNode) return "stream";
  return recordingType() ? "record" : null;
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
  const { button, timer, level, idle } = capture.ui;
  button.setAttribute("aria-pressed", String(active));
  button.textContent = t(active ? "voiceStop" : idle);
  timer.hidden = !active;
  level.hidden = !active;
  timer.textContent = `0:00 / ${clock(MAX_RECORDING_S)}`;
  level.firstElementChild.style.width = "0%";
}

// purpose "answer": the chat's question; "whatif": a what-if question, with that box's ui.
async function toggleRecording(purpose = "answer", ui = chatVoice()) {
  if (capture.active) {
    stopCapture();
    return;
  }
  if (state.busy || !state.sessionId) return;
  let kind = voiceSupport();
  if (!kind) {
    hideVoice();
    return;
  }
  // Created and resumed here, before any await, while the click still counts as the
  // user's gesture: an AudioContext made later may stay "suspended" and never run the
  // worklet, which then sends nothing at all.
  let ctx = null;
  let resumed = null;
  if (kind === "stream") {
    try {
      ctx = new AudioContext();
      resumed = ctx.resume();
    } catch {
      kind = recordingType() ? "record" : null;
    }
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch {
    ctx?.close().catch(() => {});
    hideVoice();
    return;
  }
  stopSpeech();
  if (purpose === "whatif") {
    ui.out.replaceChildren();
    ui.result.replaceChildren();
  }
  Object.assign(capture, {
    purpose, ui,
    active: true, kind, stream, ctx: null, media: null, chunks: [], bytes: 0,
    started: performance.now(), recordFrom: null, ws: null, live: false, stopped: false,
    done: false, cancelled: false, autoStop: null, finalTimer: null, silenceCheck: null,
    partial: null, wait: null, frames: 0, sent: 0, levelSum: 0, levelMax: 0, secondSum: 0,
  });
  if (kind === "stream") {
    try {
      await startWorklet(stream, ctx, resumed);
    } catch (error) {
      console.warn(`Manzoor voice: AudioWorklet failed (${error?.name}), recording instead`);
      capture.ctx?.close().catch(() => {});
      capture.ctx = null;
      kind = recordingType() ? "record" : null;
      capture.kind = kind;
    }
  }
  if (!kind) {
    endCapture();
    hideVoice();
    return;
  }
  if (kind === "record") {
    startMediaRecorder(stream);
  } else {
    openStream();
    capture.silenceCheck = setTimeout(checkSilence, SILENCE_CHECK_MS);
  }
  showRecording(true);
  capture.timer = setInterval(() => {
    const elapsed = (performance.now() - capture.started) / 1000;
    capture.ui.timer.textContent = `${clock(elapsed)} / ${clock(MAX_RECORDING_S)}`;
    if (elapsed >= MAX_RECORDING_S - 0.3) stopCapture(); // stay inside the API's limit
  }, 200);
}

function settle(promise, ms) {
  return Promise.race([promise, new Promise((done) => setTimeout(done, ms))]).catch(() => {});
}

// microphone -> worklet -> gain 0 -> speakers: the graph reaches the destination, so the
// browser runs the worklet, and the gain keeps the user from hearing themselves.
async function startWorklet(stream, ctx, resumed) {
  capture.ctx = ctx;
  await settle(resumed, RESUME_WAIT_MS);
  await ctx.audioWorklet.addModule("/pcm-worklet.js");
  const node = new AudioWorkletNode(ctx, "pcm-capture", { processorOptions: { targetRate: STREAM_RATE } });
  node.port.onmessage = (event) => onFrame(event.data);
  node.onprocessorerror = () => switchToRecorder("worklet error");
  const mute = ctx.createGain();
  mute.gain.value = 0;
  ctx.createMediaStreamSource(stream).connect(node);
  node.connect(mute).connect(ctx.destination);
  if (ctx.state !== "running") await settle(ctx.resume(), RESUME_WAIT_MS);
  voiceDebug("audio context", { state: ctx.state, sampleRate: ctx.sampleRate });
}

function onFrame({ pcm, level }) {
  if (!capture.active || capture.kind !== "stream") return;
  if (capture.bytes + pcm.byteLength > MAX_STREAM_BYTES) {
    stopCapture();
    return;
  }
  capture.chunks.push(pcm);
  capture.bytes += pcm.byteLength;
  capture.frames += 1;
  capture.levelSum += level;
  capture.levelMax = Math.max(capture.levelMax, level);
  capture.secondSum += level;
  if (capture.frames % 10 === 0) { // 10 frames of 100 ms: once a second
    voiceDebug("level", { second: capture.frames / 10, avgRms: (capture.secondSum / 10).toFixed(5), sent: capture.sent });
    capture.secondSum = 0;
  }
  capture.ui.level.firstElementChild.style.width = `${Math.min(100, Math.round(level * 400))}%`;
  if (capture.live && capture.ws.readyState === WebSocket.OPEN) {
    capture.ws.send(pcm);
    capture.sent += 1;
  }
}

function levels() {
  const avgRms = capture.frames ? capture.levelSum / capture.frames : 0;
  return { frames: capture.frames, sent: capture.sent, avgRms: avgRms.toFixed(5), maxRms: capture.levelMax.toFixed(5) };
}

// 2 s of live capture and no sound at all (or no frames: the worklet is not running).
// Nothing is shown to the user: this answer is quietly recorded with MediaRecorder instead.
function checkSilence() {
  capture.silenceCheck = null;
  if (!capture.active || capture.kind !== "stream") return;
  voiceDebug("after 2 s", { state: capture.ctx?.state, ...levels() });
  if (capture.levelMax < SILENT_RMS) switchToRecorder(capture.frames ? "silent input" : "no frames");
}

function switchToRecorder(reason) {
  if (!capture.active || capture.kind !== "stream" || !recordingType()) return;
  voiceDebug(`switching to MediaRecorder: ${reason}`, levels());
  clearTimeout(capture.silenceCheck);
  clearTimeout(capture.autoStop);
  if (capture.ws) {
    capture.ws.onclose = null;
    capture.ws.close();
  }
  Object.assign(capture, { ws: null, live: false, kind: "record", chunks: [], bytes: 0 });
  capture.partial?.remove();
  capture.partial = null;
  capture.ctx?.close().catch(() => {});
  capture.ctx = null;
  capture.recordFrom = performance.now();
  startMediaRecorder(capture.stream);
}

function openStream() {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  let ws;
  try {
    const query = capture.purpose === "whatif" ? "?purpose=whatif" : "";
    ws = new WebSocket(`${scheme}://${location.host}/api/session/${state.sessionId}/voice-stream${query}`);
  } catch {
    return; // stays not live: the recording is uploaded at stop
  }
  ws.binaryType = "arraybuffer";
  capture.ws = ws;
  capture.live = true;
  ws.onopen = () => {
    voiceDebug("ws open", { buffered: capture.chunks.length });
    for (const pcm of capture.chunks) ws.send(pcm); // what was heard while connecting
    capture.sent += capture.chunks.length;
    if (capture.stopped) ws.send(JSON.stringify({ type: "stop" }));
  };
  ws.onmessage = (event) => {
    let message;
    try {
      message = JSON.parse(event.data);
    } catch {
      return;
    }
    voiceDebug(`ws event: ${message.type}`); // the type only: never the text
    onStreamMessage(message);
  };
  ws.onclose = (event) => {
    voiceDebug("ws closed", { code: event.code });
    if (!capture.done) fallBack();
  };
}

function onStreamMessage(message) {
  if (message.type === "partial") {
    clearTimeout(capture.autoStop);
    showPartial(message.text);
  } else if (message.type === "speech_start") {
    clearTimeout(capture.autoStop);
  } else if (message.type === "speech_end") {
    clearTimeout(capture.autoStop);
    if (capture.active) capture.autoStop = setTimeout(stopCapture, AUTO_STOP_MS);
  } else if (message.type === "limit") {
    stopCapture();
  } else if (message.type === "turn") {
    capture.done = true;
    voiceAnswered(message.turn);
  } else if (message.type === "fallback") {
    fallBack();
  } else if (message.type === "error") {
    capture.done = true;
    voiceFailed(new ApiError(message.status, message.status === 404 ? t("expired") : message.detail));
  }
}

function showPartial(text) {
  if (!text) return;
  if (!capture.partial) capture.partial = voiceBubble("me partial", "");
  capture.partial.textContent = text;
}

// Live transcription is not available (now or from the start): use the page's own copy.
function fallBack() {
  if (capture.done || !capture.live) return;
  capture.live = false;
  clearTimeout(capture.finalTimer);
  if (capture.ws) {
    capture.ws.onclose = null;
    capture.ws.close();
  }
  console.info("Manzoor voice: live transcription unavailable, uploading the recording");
  capture.partial?.remove();
  capture.partial = null;
  if (capture.stopped) uploadPcm(); // otherwise: uploaded when the user stops
}

function stopCapture() {
  if (!capture.active) return;
  capture.active = false;
  clearInterval(capture.timer);
  clearTimeout(capture.autoStop);
  clearTimeout(capture.silenceCheck);
  showRecording(false);
  voiceDebug(`stop (${capture.kind})`, levels());
  if (capture.kind === "record") {
    if (capture.media.state !== "inactive") capture.media.stop(); // -> uploadRecording
    return;
  }
  endCapture();
  capture.stopped = true;
  if (capture.cancelled) return;
  setBusy(true);
  capture.wait = voiceBubble("wait", "...");
  if (capture.live) {
    if (capture.ws.readyState === WebSocket.OPEN) capture.ws.send(JSON.stringify({ type: "stop" }));
    capture.finalTimer = setTimeout(fallBack, FINAL_TIMEOUT_MS);
  } else {
    uploadPcm();
  }
}

// The microphone light goes off and the audio graph is released.
function endCapture() {
  for (const track of capture.stream?.getTracks() || []) track.stop();
  capture.ctx?.close().catch(() => {});
  capture.ctx = null;
}

function cancelRecording() {
  if (!capture.active && !capture.live) return;
  capture.cancelled = true;
  capture.done = true;
  if (capture.ws) {
    capture.ws.onclose = null;
    capture.ws.close();
  }
  capture.live = false;
  stopCapture();
  endCapture();
  capture.partial?.remove();
  capture.chunks = [];
}

function wavFromPcm(chunks, bytes) {
  const header = new DataView(new ArrayBuffer(44));
  const text = (offset, value) => [...value].forEach((c, i) => header.setUint8(offset + i, c.charCodeAt(0)));
  text(0, "RIFF");
  header.setUint32(4, 36 + bytes, true);
  text(8, "WAVE");
  text(12, "fmt ");
  header.setUint32(16, 16, true);
  header.setUint16(20, 1, true); // PCM
  header.setUint16(22, 1, true); // mono
  header.setUint32(24, STREAM_RATE, true);
  header.setUint32(28, STREAM_RATE * 2, true);
  header.setUint16(32, 2, true);
  header.setUint16(34, 16, true);
  text(36, "data");
  header.setUint32(40, bytes, true);
  return new Blob([header, ...chunks], { type: "audio/wav" });
}

function uploadPcm() {
  const { chunks, bytes } = capture;
  capture.chunks = [];
  if (!bytes) {
    voiceAnswered(null);
    return;
  }
  uploadAudio(wavFromPcm(chunks, bytes), bytes / (STREAM_RATE * 2), "answer.wav");
}

function startMediaRecorder(stream) {
  const type = recordingType();
  const media = new MediaRecorder(stream, { mimeType: type });
  capture.media = media;
  media.addEventListener("dataavailable", (event) => {
    if (event.data.size) capture.chunks.push(event.data);
  });
  media.addEventListener("stop", uploadRecording);
  media.start();
}

function uploadRecording() {
  const from = capture.recordFrom ?? capture.started;
  const seconds = Math.min((performance.now() - from) / 1000, MAX_RECORDING_S);
  endCapture();
  const type = capture.media.mimeType || RECORDING_TYPES[0];
  const blob = new Blob(capture.chunks, { type });
  capture.chunks = [];
  if (capture.cancelled || !blob.size || !state.sessionId) return;
  setBusy(true);
  capture.wait = voiceBubble("wait", "...");
  uploadAudio(blob, seconds, type.includes("ogg") ? "answer.ogg" : "answer.webm");
}

async function uploadAudio(blob, seconds, name) {
  if (!state.sessionId) return;
  const form = new FormData();
  form.append("audio", blob, name);
  form.append("duration_s", seconds.toFixed(2));
  form.append("purpose", capture.purpose);
  try {
    voiceAnswered(await api(`/api/session/${state.sessionId}/voice-answer`, form));
  } catch (error) {
    voiceFailed(error);
  }
}

// One answer: the grey live bubble becomes "You said: ...", then the turn shows as usual.
function voiceAnswered(turn) {
  capture.done = true;
  clearTimeout(capture.finalTimer);
  capture.wait?.remove();
  setBusy(false);
  const partial = capture.partial;
  capture.partial = null;
  if (turn?.heard) {
    const said = t("youSaid").replace("{text}", turn.heard);
    if (partial) {
      partial.textContent = said;
      partial.classList.remove("partial");
    } else {
      voiceBubble("me", said);
    }
  } else {
    partial?.remove();
  }
  if (!turn) return;
  if (capture.purpose === "whatif") showWhatIf(turn, capture.ui);
  else showTurn(turn);
}

function voiceFailed(error) {
  clearTimeout(capture.finalTimer);
  capture.wait?.remove();
  capture.partial?.remove();
  capture.partial = null;
  setBusy(false);
  voiceBubble("note", error.message);
  if (capture.purpose === "whatif") return;
  if (error.status === 404 || error.status === 409) endConversation();
}

// ---- player -----------------------------------------------------------------------------
// WhatsApp-style: play/pause, a draggable progress bar, elapsed / total, 1x / 1.5x. Only one
// plays at a time. Each text's audio is fetched once (blob: URL kept per message); the
// server caches it too, so a replay never calls Sarvam again.

const audioUrls = new Map(); // message key -> Promise of a blob: URL (or null)
let nowPlaying = null; // the <audio> element playing now

function speechKey(request) {
  if (request.what === "result_summary") return `${state.sessionId}|result_summary`;
  if (request.what === "document") return `${state.sessionId}|document|${request.item}|${request.n}`;
  if (request.what === "preflight") return `${state.sessionId}|preflight|${request.n}`;
  if (request.what === "whatif") return `${state.sessionId}|whatif|${request.fact}|${String(request.value)}`;
  if (request.what === "detail") return [state.lang, "detail", request.fact, request.reask ? 1 : 0].join("|");
  return [state.lang, "question", request.fact || "", request.reask ? 1 : 0, request.outcome ? 1 : 0].join("|");
}

function speechUrl(request) {
  const key = speechKey(request);
  if (!audioUrls.has(key)) {
    audioUrls.set(
      key,
      fetchSpeech(request).then((url) => {
        if (!url) audioUrls.delete(key); // try again next time
        return url;
      }),
    );
  }
  return audioUrls.get(key);
}

// Quietly null if speech is unavailable: the text is always on screen.
async function fetchSpeech(request) {
  if (!state.sessionId) return null;
  try {
    const response = await fetch(`/api/session/${state.sessionId}/speak`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    if (!response.ok) {
      console.warn(`Manzoor API: HTTP ${response.status} from /speak`);
      return null;
    }
    return URL.createObjectURL(await response.blob());
  } catch {
    console.warn("Manzoor API: no answer from /speak");
    return null;
  }
}

function stopSpeech() {
  nowPlaying?.pause();
  nowPlaying = null;
}

function player(request) {
  const audio = new Audio();
  audio.preload = "none";
  let rate = 1;
  let dragging = false;
  const toggle = el("button", { type: "button", class: "pp", "aria-label": t("play") }, "\u25B6");
  const seek = el("input", { type: "range", class: "seek", min: "0", max: "1000", step: "1", value: "0", "aria-label": t("seek") });
  const time = el("span", { class: "time" }, "0:00 / 0:00");
  const speed = el("button", { type: "button", class: "speed", "aria-label": t("speed") }, "1x");
  const node = el("div", { class: "player" }, toggle, seek, time, speed);
  const duration = () => (Number.isFinite(audio.duration) ? audio.duration : 0);
  const show = () => {
    time.textContent = `${clock(audio.currentTime)} / ${clock(duration())}`;
    if (!dragging && duration()) seek.value = String(Math.round((audio.currentTime / duration()) * 1000));
  };
  audio.addEventListener("timeupdate", show);
  audio.addEventListener("loadedmetadata", show);
  audio.addEventListener("play", () => {
    toggle.textContent = "\u275A\u275A";
    toggle.setAttribute("aria-label", t("pause"));
  });
  audio.addEventListener("pause", () => {
    toggle.textContent = "\u25B6";
    toggle.setAttribute("aria-label", t("play"));
  });
  audio.addEventListener("ended", () => {
    audio.currentTime = 0;
    seek.value = "0";
    show();
  });
  seek.addEventListener("input", () => {
    dragging = true;
    if (duration()) audio.currentTime = (Number(seek.value) / 1000) * duration();
    show();
  });
  seek.addEventListener("change", () => {
    dragging = false;
  });
  speed.addEventListener("click", () => {
    rate = rate === 1 ? 1.5 : 1;
    audio.defaultPlaybackRate = rate;
    audio.playbackRate = rate;
    speed.textContent = `${rate}x`;
  });
  async function play() {
    if (!audio.src) {
      node.setAttribute("aria-busy", "true");
      const url = await speechUrl(request);
      node.removeAttribute("aria-busy");
      if (!url) return;
      audio.src = url;
      audio.defaultPlaybackRate = rate;
    }
    if (nowPlaying && nowPlaying !== audio) nowPlaying.pause(); // one at a time
    nowPlaying = audio;
    audio.playbackRate = rate;
    await audio.play().catch(() => {}); // the browser may refuse auto-play: fine
  }
  toggle.addEventListener("click", () => (audio.paused ? play() : audio.pause()));
  return { node, play };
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
      const ca = data.type === "escalation" ? handoffBox() : null;
      $("notice-status").replaceChildren(el("p", { class: "bubble note" }, data.text), ca || "");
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
  const needsCa = data.verdicts.some((v) => v.verdict === "NEEDS_CA");
  $("verdicts").replaceChildren(...cards, ...(needsCa ? [el("section", { class: "card gold" }, handoffBox())] : []), fixed);
}

// ---- CA file ------------------------------------------------------------------------------
// Whenever the case goes to a CA, and always under the decision: open the English brief in a
// new tab (print-ready), or copy its short summary for WhatsApp. He sends it himself; the page
// sends nothing anywhere.

function handoffBox() {
  const texts = state.handoff;
  if (!texts || !state.sessionId) return null;
  const base = `/api/session/${encodeURIComponent(state.sessionId)}/handoff`;
  const open = el("a", { class: "btn btn-line", href: base, target: "_blank", rel: "noopener" }, texts.button);
  const status = el("span", { class: "copied", role: "status" });
  const copy = el("button", { type: "button", class: "btn btn-line" }, texts.copy);
  copy.addEventListener("click", () => copyHandoff(`${base}.txt`, status));
  return el(
    "div",
    { class: "handoff" },
    el("div", { class: "copy-row" }, open, copy, status),
    el("p", { class: "handoff-note" }, texts.note),
  );
}

async function copyHandoff(url, status) {
  try {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(String(response.status));
    await navigator.clipboard.writeText(await response.text());
    status.textContent = state.handoff.copied;
  } catch {
    window.open(url, "_blank", "noopener");
    status.textContent = state.handoff.copy_failed;
  }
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
  $("voice").addEventListener("click", () => toggleRecording());
  $("autoplay").addEventListener("change", (event) => {
    state.autoplay = event.target.checked;
  });
  $("voice-row").hidden = !voiceSupport();
  window.addEventListener("pagehide", closeCamera);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) closeCamera();
  });
  trackHeaderHeight();
  applyLabels();
  startSession();
});
