import { ApiError, checkReady, resetChat, sendChat } from "./api.js";
import { clearActions, addBotMessage, addUserMessage, clearConversation, enterWelcome, setStatus, showActions, showTyping } from "./ui.js";
import { icon, setIcon } from "./icons.js";
import { lookAt, trackEyes } from "./look.js";
import { clearImage, createSpeaker, getImageData, initCamera, initImage, initMic } from "./media.js";

const $ = (id) => document.getElementById(id);

// One-click questions on the welcome screen (up to 3). They are sent as if the visitor typed them.
const STARTERS = ["How do I report someone?", "What does Premium include?", "How do I delete my account?"];

let busy = false;

// Embedded = shown inside the website's chat widget (see widget.js). The widget passes the
// website's origin so the close signal goes only to that page.
const params = new URLSearchParams(location.search);
const embedded = params.get("embed") === "1" && window.parent !== window;
let parentOrigin = "";
try {
  const url = new URL(params.get("parent") || "");
  if (url.protocol === "https:" || url.protocol === "http:") parentOrigin = url.origin;
} catch {
  /* not embedded by the widget */
}

function closeWidget() {
  if (parentOrigin) window.parent.postMessage({ source: "helloq-chat", type: "close" }, parentOrigin);
}

if (embedded) {
  document.documentElement.classList.add("embedded");
  if (parentOrigin) {
    $("closeChat").hidden = false;
    $("closeChat").addEventListener("click", closeWidget);
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeWidget();
    });
    window.addEventListener("message", (event) => {
      const msg = event.data;
      if (event.source !== window.parent || event.origin !== parentOrigin || !msg) return;
      if (msg.type === "focus") $("message").focus();
      // The website page forwards where the pointer is, so the eyes keep following it outside the panel.
      else if (msg.type === "look" && Number.isFinite(msg.x) && Number.isFinite(msg.y)) lookAt(msg.x, msg.y);
    });
  }
}

trackEyes();

const notify = (message) => {
  clearActions();
  addBotMessage(message, { error: true });
};
const speaker = createSpeaker(notify);

// The microphone shows while the box is empty; Send replaces it as soon as there is text.
function syncComposer() {
  const box = $("message");
  const hasText = box.value.trim().length > 0;
  $("send").hidden = !hasText;
  $("mic").hidden = hasText;
  box.style.height = "auto";
  box.style.height = `${Math.min(box.scrollHeight, 120)}px`;
}

async function refreshStatus() {
  const ready = await checkReady();
  setStatus(ready === null ? "offline" : ready ? "ready" : "notReady");
}

function submit(event) {
  event.preventDefault();
  send($("message").value.trim());
}

async function send(text) {
  if (!text || busy) return;

  busy = true;
  $("send").disabled = true;
  clearActions();
  addUserMessage(text);
  $("message").value = "";
  syncComposer();
  const imageData = getImageData();
  const removeTyping = showTyping();

  try {
    const data = await sendChat(text, imageData);
    removeTyping();
    const article = addBotMessage(data.answer, { video: data.recommended_video });
    showActions(article, data.answer, speaker, notify);
    clearImage();
  } catch (error) {
    removeTyping();
    const message = error instanceof ApiError ? error.message : "I couldn't reach the server. Please check your connection.";
    addBotMessage(message, { error: true });
  } finally {
    busy = false;
    $("send").disabled = false;
    $("message").focus();
  }
}

async function newChat() {
  try {
    await resetChat();
  } catch {
    /* clearing the screen is still useful if the server call fails */
  }
  speaker.stop();
  clearConversation();
  clearImage();
  $("message").value = "";
  syncComposer();
  enterWelcome();
}

function buildStarters() {
  $("heroNotice").textContent = document.querySelector(".notice").textContent.trim().replace(/\s+/g, " ");
  for (const question of STARTERS.slice(0, 3)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "starter";
    const label = document.createElement("span");
    label.textContent = question;
    button.append(label, icon("arrow", 16));
    button.addEventListener("click", () => send(question));
    $("starters").append(button);
  }
}

$("chatForm").addEventListener("submit", submit);
$("message").addEventListener("input", syncComposer);
$("message").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("chatForm").requestSubmit();
  }
});
$("newChat").addEventListener("click", newChat);

initImage(notify);
initCamera(notify);
initMic((text) => { $("message").value = text; syncComposer(); $("message").focus(); }, notify);

setIcon($("attach"), "clip");
setIcon($("camera"), "camera");
setIcon($("mic"), "mic");
setIcon($("send"), "send");
syncComposer();
buildStarters();
refreshStatus();
