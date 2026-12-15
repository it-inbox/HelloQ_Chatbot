// Small display helpers. Pure functions, covered by tests/format.test.mjs.

export const OUTCOME_LABELS = {
  answered: "Answered",
  web_answered: "Answered (web)",
  contextual_answered: "Answered (follow-up / screenshot)",
  no_info: "No answer found",
  off_topic: "Out of scope",
  sensitive: "Needs a human",
  smalltalk: "Small talk",
  blocked: "Blocked",
  budget: "Daily limit",
  error: "Error",
};

// Which outcomes need attention (used for badge colour).
export const OUTCOME_TONE = {
  answered: "good",
  web_answered: "good",
  contextual_answered: "good",
  smalltalk: "neutral",
  no_info: "warn",
  off_topic: "neutral",
  sensitive: "bad",
  budget: "warn",
  blocked: "bad",
  error: "bad",
};

export const outcomeLabel = (outcome) => OUTCOME_LABELS[outcome] ?? outcome;
export const outcomeTone = (outcome) => OUTCOME_TONE[outcome] ?? "neutral";

export function percent(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return "–";
  return `${Math.round(value * 100)}%`;
}

export function seconds(ms) {
  if (ms === null || ms === undefined || Number.isNaN(ms)) return "–";
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function fileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "–";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function truncate(text, max = 90) {
  const clean = String(text ?? "").replace(/\s+/g, " ").trim();
  return clean.length > max ? `${clean.slice(0, max - 1).trimEnd()}…` : clean;
}

export function timeAgo(iso, now = Date.now()) {
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return "–";
  const diff = Math.max(0, Math.round((now - then) / 1000));
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} h ago`;
  if (diff < 86400 * 30) return `${Math.floor(diff / 86400)} d ago`;
  return new Date(then).toLocaleDateString();
}

export function dateTime(iso) {
  const then = new Date(iso);
  return Number.isNaN(then.getTime()) ? "–" : then.toLocaleString();
}
