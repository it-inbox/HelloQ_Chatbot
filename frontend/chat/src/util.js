// Small checks shared by the chat components. Covered by tests/util.test.mjs.

const YOUTUBE_ID = /^[A-Za-z0-9_-]{11}$/;
export const isYoutubeId = (value) => YOUTUBE_ID.test(value || "");
export const isHttpsUrl = (value) => typeof value === "string" && value.startsWith("https://");

export const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp"];
export const MAX_IMAGE_BYTES = 5_000_000;

/** Why an image cannot be attached, or "" if it can. */
export function imageProblem(file) {
  if (!IMAGE_TYPES.includes(file.type) || file.size > MAX_IMAGE_BYTES) {
    return "Please use a PNG, JPEG or WebP image under 5 MB.";
  }
  return "";
}

/** "https://chat.example.com/" -> "https://chat.example.com"; "" stays "" (same origin). */
export function normalizeBase(apiBase) {
  return String(apiBase || "").trim().replace(/\/+$/, "");
}

/** "11:28am": the time shown next to each message. */
export function formatTime(date) {
  const d = date instanceof Date ? date : new Date(date);
  if (Number.isNaN(d.getTime())) return "";
  const hours = d.getHours();
  const minutes = String(d.getMinutes()).padStart(2, "0");
  return `${hours % 12 || 12}:${minutes}${hours < 12 ? "am" : "pm"}`;
}

/** Splits "Your **Smart Assistant** for HelloQ" into [{text, accent}] so the bold part can be coloured. */
export function titleParts(title) {
  return String(title || "")
    .split(/\*\*(.+?)\*\*/g)
    .map((text, index) => ({ text, accent: index % 2 === 1 }))
    .filter((part) => part.text);
}
