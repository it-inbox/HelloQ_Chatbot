// Talks to the HelloQ backend as an anonymous website visitor. The visitor session token is
// handled here, so components only call sendChat / resetChat / transcribe / speak / checkReady.
//
// apiBase is "" when the chat is served from the same site as the backend (the dashboard), or
// the backend address (https://chat.example.com) when it runs on another site. The other site
// must be listed in the backend's ALLOWED_ORIGINS.

import { normalizeBase } from "./util.js";

const SESSION_KEY = "helloq.session";
const REFRESH_MARGIN_MS = 5 * 60 * 1000;

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function toError(response) {
  let detail = "";
  try {
    const body = await response.json();
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    /* not JSON */
  }
  if (!detail) {
    detail =
      response.status === 429
        ? "Too many requests. Please wait a moment."
        : response.status === 413
          ? "That file is too large for the server."
          : `Something went wrong (${response.status}).`;
  }
  return new ApiError(detail, response.status);
}

function storage() {
  try {
    return globalThis.sessionStorage ?? null;
  } catch {
    return null; // blocked (private mode, third-party frames)
  }
}

export function createChatClient(apiBase = "", { fetchImpl, now = Date.now } = {}) {
  const base = normalizeBase(apiBase);
  const key = `${SESSION_KEY}:${base || "same-origin"}`;
  const doFetch = (...args) => (fetchImpl ?? globalThis.fetch)(...args);

  let session = null;
  try {
    session = JSON.parse(storage()?.getItem(key) || "null");
  } catch {
    session = null;
  }

  async function ensureSession(force = false) {
    if (!force && session && session.expiresAt - now() > REFRESH_MARGIN_MS) return session.token;
    const response = await doFetch(`${base}/api/session`, { method: "POST" });
    if (!response.ok) throw await toError(response);
    const data = await response.json();
    session = { token: data.token, expiresAt: now() + data.expires_in * 1000 };
    try {
      storage()?.setItem(key, JSON.stringify(session));
    } catch {
      /* the session then lasts until the page closes */
    }
    return session.token;
  }

  async function request(path, options = {}, retry = true) {
    const token = await ensureSession();
    const response = await doFetch(`${base}${path}`, {
      ...options,
      headers: { ...(options.headers || {}), "X-Session-Token": token },
    });
    if (response.status === 401 && retry) {
      await ensureSession(true);
      return request(path, options, false);
    }
    if (!response.ok) throw await toError(response);
    return response;
  }

  const json = (body) => ({
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  return {
    base,
    async sendChat(message, imageData) {
      return (await request("/api/chat", json({ message, image_data: imageData || null }))).json();
    },
    async resetChat() {
      await request("/api/chat/reset", { method: "POST" });
    },
    async transcribe(blob) {
      const form = new FormData();
      form.append("file", blob, "voice.webm");
      return (await (await request("/api/transcribe", { method: "POST", body: form })).json()).text;
    },
    async speak(text) {
      return (await request("/api/speak", json({ text }))).blob();
    },
    /** true = ready, false = reachable but not configured, null = cannot reach the server */
    async checkReady() {
      try {
        return (await doFetch(`${base}/ready`)).ok;
      } catch {
        return null;
      }
    },
  };
}
