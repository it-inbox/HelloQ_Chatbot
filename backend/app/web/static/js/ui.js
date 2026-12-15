// Builds the chat DOM. Everything is created with textContent/createElement (no innerHTML).

import { icon, setIcon } from "./icons.js";
import { renderMarkdown } from "./markdown.js";

const messages = () => document.getElementById("messages");
export const ASSISTANT_NAME = "Qbot";

/** "11:28am": the time shown next to each message. */
export function formatTime(date = new Date()) {
  const hours = date.getHours();
  const minutes = String(date.getMinutes()).padStart(2, "0");
  return `${hours % 12 || 12}:${minutes}${hours < 12 ? "am" : "pm"}`;
}

/** The assistant's face: a gradient ball with two eyes (all drawn by CSS). */
export function orb(extraClass = "") {
  const el = document.createElement("span");
  el.className = `orb ${extraClass}`.trim();
  el.setAttribute("aria-hidden", "true");
  el.append(document.createElement("i"), document.createElement("i"));
  return el;
}

/** Leave the welcome screen: the first message turns the page into the normal chat. */
export function leaveWelcome() {
  const app = document.getElementById("app");
  if (!app.classList.contains("is-welcome")) return;
  const welcome = document.getElementById("welcome");
  const reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (welcome && !reduce) {
    // A copy of the welcome screen stays on top for a moment and fades up and away.
    const from = welcome.getBoundingClientRect();
    const into = app.getBoundingClientRect();
    const ghost = welcome.cloneNode(true);
    ghost.removeAttribute("id");
    ghost.querySelectorAll("[id]").forEach((el) => el.removeAttribute("id"));
    ghost.setAttribute("aria-hidden", "true");
    ghost.className = "welcome-ghost";
    Object.assign(ghost.style, {
      top: `${from.top - into.top}px`,
      left: `${from.left - into.left}px`,
      width: `${from.width}px`,
      height: `${from.height}px`,
    });
    ghost.addEventListener("animationend", () => ghost.remove());
    app.append(ghost);
  }
  app.classList.remove("is-welcome");
}

export function enterWelcome() {
  document.getElementById("app").classList.add("is-welcome");
}
const YOUTUBE_ID = /^[A-Za-z0-9_-]{11}$/;

function scrollToEnd() {
  const el = messages();
  el.scrollTop = el.scrollHeight;
}

function videoCard(video) {
  if (!video || !video.url || !video.title || !YOUTUBE_ID.test(video.video_id || "")) return null;
  if (!video.url.startsWith("https://")) return null;

  const card = document.createElement("a");
  card.className = "video-recommendation";
  card.href = video.url;
  card.target = "_blank";
  card.rel = "noopener noreferrer";
  card.setAttribute("aria-label", `Watch "${video.title}" on YouTube`);

  const label = document.createElement("div");
  label.className = "video-recommendation-label";
  label.textContent = "▶ Recommended video";

  const thumb = document.createElement("div");
  thumb.className = "video-thumbnail-link";
  const image = document.createElement("img");
  image.className = "video-thumbnail";
  image.src = `https://img.youtube.com/vi/${video.video_id}/hqdefault.jpg`;
  image.alt = "";
  image.loading = "lazy";
  const play = document.createElement("span");
  play.className = "video-play-icon";
  play.setAttribute("aria-hidden", "true");
  play.textContent = "▶";
  thumb.append(image, play);

  const details = document.createElement("div");
  details.className = "video-recommendation-details";
  const title = document.createElement("h3");
  title.textContent = video.title;
  const description = document.createElement("p");
  description.textContent = video.description || "Learn more about this HelloQ feature.";
  details.append(title, description);

  const layout = document.createElement("div");
  layout.className = "video-recommendation-layout";
  layout.append(thumb, details);
  card.append(label, layout);
  return card;
}

function createBubble(kind, { meta = true } = {}) {
  leaveWelcome();
  const isBot = kind.startsWith("bot");
  const row = document.createElement("div");
  row.className = `row ${isBot ? "row-bot" : "row-user"}`;
  const article = document.createElement("article");
  article.className = kind;
  if (meta) {
    const line = document.createElement("div");
    line.className = "meta";
    if (isBot) {
      const name = document.createElement("strong");
      name.textContent = ASSISTANT_NAME;
      line.append(name);
    }
    const time = document.createElement("time");
    time.textContent = formatTime();
    line.append(time);
    article.append(line);
  }
  const content = document.createElement("div");
  content.className = "message-content";
  article.append(content);
  if (isBot) row.append(orb("orb-avatar"));
  row.append(article);
  messages().append(row);
  return { article, content, row };
}

export function addUserMessage(text) {
  const { content } = createBubble("user");
  content.textContent = text;
  scrollToEnd();
}

// Sources are not shown to visitors. The server still sends them (they are kept in the logs).
export function addBotMessage(text, { video = null, error = false } = {}) {
  const { article, content } = createBubble(error ? "bot error" : "bot");
  renderMarkdown(content, text);
  const card = videoCard(video);
  if (card) article.append(card);
  scrollToEnd();
  return article;
}

/** Copy and read-aloud buttons under the newest answer (they move to the next answer). */
export function showActions(article, text, onSpeak, notify) {
  clearActions();
  const row = document.createElement("div");
  row.className = "msg-actions";

  const speakBtn = document.createElement("button");
  speakBtn.type = "button";
  speakBtn.className = "act";
  const setSpeech = (state) => {
    // state: "" (idle) | "loading" | "playing"
    setIcon(speakBtn, state === "loading" ? "spinner" : state === "playing" ? "stop" : "speaker", 16);
    const label = state ? "Stop reading" : "Read this answer aloud";
    speakBtn.setAttribute("aria-label", label);
    speakBtn.title = state ? "Stop" : "Read aloud";
    speakBtn.classList.toggle("on", Boolean(state));
  };
  setSpeech("");
  speakBtn.addEventListener("click", () => onSpeak(text, setSpeech));

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "act";
  copyBtn.setAttribute("aria-label", "Copy this answer");
  copyBtn.title = "Copy";
  copyBtn.append(icon("copy", 16));
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      setIcon(copyBtn, "check", 16);
      copyBtn.title = "Copied";
      setTimeout(() => {
        setIcon(copyBtn, "copy", 16);
        copyBtn.title = "Copy";
      }, 1500);
    } catch {
      notify("Copy is not available in this browser.");
    }
  });

  row.append(speakBtn, copyBtn);
  article.append(row);
}

export function clearActions() {
  document.querySelectorAll(".msg-actions").forEach((row) => row.remove());
}

export function showTyping() {
  const { article, content, row } = createBubble("bot", { meta: false });
  article.setAttribute("aria-busy", "true");
  const dots = document.createElement("span");
  dots.className = "typing";
  dots.setAttribute("aria-label", "Assistant is typing");
  dots.append(...[0, 1, 2].map(() => document.createElement("span")));
  content.append(dots);
  scrollToEnd();
  return () => row.remove();
}

export function clearConversation() {
  messages().replaceChildren();
}

export function setStatus(state) {
  const el = document.getElementById("status");
  const label = { ready: "● Connected", notReady: "⚠ Not configured", offline: "● Offline" }[state];
  el.textContent = label;
  el.title = label.slice(2); // shown as a tooltip when the status is only a dot (embedded)
  el.dataset.state = state;
}
