// Talks to the backend. Handles the anonymous session token transparently.

const STORAGE_KEY = "helloq.session";
const REFRESH_MARGIN_MS = 5 * 60 * 1000;

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

let session = readStoredSession();

function readStoredSession() {
  try {
    const parsed = JSON.parse(window.sessionStorage.getItem(STORAGE_KEY) || "null");
    return parsed && typeof parsed.token === "string" ? parsed : null;
  } catch {
    return null;
  }
}

function storeSession(value) {
  try {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(value));
  } catch {
    /* storage can be blocked; the session then lasts until the page closes */
  }
}

async function toApiError(response) {
  let detail = "";
  try {
    const body = await response.json();
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    /* not JSON */
  }
  if (!detail) {
    detail = response.status === 429
      ? "You're sending messages too quickly. Please wait a moment."
      : `Something went wrong (${response.status}). Please try again.`;
  }
  return new ApiError(detail, response.status);
}

export async function ensureSession(force = false) {
  const fresh = session && session.expiresAt - Date.now() > REFRESH_MARGIN_MS;
  if (!force && fresh) return session.token;

  const response = await fetch("/api/session", { method: "POST" });
  if (!response.ok) throw await toApiError(response);
  const data = await response.json();
  session = { token: data.token, expiresAt: Date.now() + data.expires_in * 1000 };
  storeSession(session);
  return session.token;
}

async function request(path, options = {}, retry = true) {
  const token = await ensureSession();
  const response = await fetch(path, {
    ...options,
    headers: { ...(options.headers || {}), "X-Session-Token": token },
  });
  if (response.status === 401 && retry) {
    await ensureSession(true);
    return request(path, options, false);
  }
  if (!response.ok) throw await toApiError(response);
  return response;
}

export async function sendChat(message, imageData) {
  const response = await request("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, image_data: imageData || null }),
  });
  return response.json();
}

export async function resetChat() {
  await request("/api/chat/reset", { method: "POST" });
}

export async function transcribe(blob) {
  const form = new FormData();
  form.append("file", blob, "voice.webm");
  const response = await request("/api/transcribe", { method: "POST", body: form });
  return (await response.json()).text;
}

export async function speak(text) {
  const response = await request("/api/speak", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  return response.blob();
}

export async function checkReady() {
  try {
    const response = await fetch("/ready");
    return response.ok;
  } catch {
    return null; // server unreachable
  }
}
