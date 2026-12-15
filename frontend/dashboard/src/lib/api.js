// Calls to the backend as the admin (Authorization: Bearer <admin token>).
// The test chat is not here: it comes from @helloq/chat, the same code the website uses.

const ADMIN_KEY = "helloq.admin";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function load(key) {
  try {
    return JSON.parse(window.sessionStorage.getItem(key) || "null");
  } catch {
    return null;
  }
}

function save(key, value) {
  try {
    if (value === null) window.sessionStorage.removeItem(key);
    else window.sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* storage can be blocked: the sign-in then lasts until the tab closes */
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

// ------------------------------------------------------------------ admin
let adminToken = load(ADMIN_KEY)?.token ?? null;
let onExpired = () => {};

export const setExpiredHandler = (handler) => {
  onExpired = handler;
};
export const isSignedIn = () => Boolean(adminToken);

export async function login(username, password) {
  const response = await fetch("/api/admin/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) throw await toError(response);
  adminToken = (await response.json()).token;
  save(ADMIN_KEY, { token: adminToken });
}

export function logout() {
  adminToken = null;
  save(ADMIN_KEY, null);
}

async function admin(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { ...(options.headers || {}), Authorization: `Bearer ${adminToken}` },
  });
  if (response.status === 401) {
    logout();
    onExpired();
    throw new ApiError("Please sign in again.", 401);
  }
  if (!response.ok) throw await toError(response);
  return response.status === 204 ? null : response.json();
}

export const getStats = (days) => admin(`/api/admin/stats?days=${days}`);
export function getUnanswered({ days, skip = 0, limit = 5 }) {
  return admin(`/api/admin/unanswered?days=${days}&skip=${skip}&limit=${limit}`);
}

/** Everything the bot knows: uploaded PDFs, website pages and command-line PDFs, in one list. */
export function getKnowledge({ skip = 0, limit = 5, kind = "", q = "" }) {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  if (kind) params.set("kind", kind);
  if (q) params.set("q", q);
  return admin(`/api/admin/knowledge?${params}`);
}

export const deleteSource = (prefix) =>
  admin(`/api/admin/knowledge/sources/${encodeURIComponent(prefix)}`, { method: "DELETE" });
export const getConversation = (id) => admin(`/api/admin/conversations/${encodeURIComponent(id)}`);

export function getConversations({ skip = 0, limit = 5, outcome = "", q = "" }) {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  if (outcome) params.set("outcome", outcome);
  if (q) params.set("q", q);
  return admin(`/api/admin/conversations?${params}`);
}

export function uploadDocument(file, title) {
  const form = new FormData();
  form.append("file", file);
  form.append("title", title || "");
  return admin("/api/admin/documents", { method: "POST", body: form });
}

export const deleteDocument = (id) =>
  admin(`/api/admin/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
