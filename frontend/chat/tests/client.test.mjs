import assert from "node:assert/strict";
import { test } from "node:test";

import { ApiError, createChatClient } from "../src/client.js";

function fakeFetch(handler) {
  const calls = [];
  const impl = async (url, options = {}) => {
    calls.push({ url, options });
    const { status = 200, body = {} } = handler(url, options, calls);
    return { ok: status >= 200 && status < 300, status, json: async () => body, blob: async () => "blob" };
  };
  return { impl, calls };
}

const session = { token: "v1.t", expires_in: 1800 };

test("creates a session once and sends it with every request", async () => {
  const { impl, calls } = fakeFetch((url) => (url.endsWith("/api/session") ? { body: session } : { body: { answer: "hi" } }));
  const client = createChatClient("https://chat.example.com/", { fetchImpl: impl });
  assert.equal((await client.sendChat("hello")).answer, "hi");
  await client.sendChat("again");
  assert.equal(calls.filter((c) => c.url.endsWith("/api/session")).length, 1);
  const chat = calls.find((c) => c.url === "https://chat.example.com/api/chat");
  assert.equal(chat.options.headers["X-Session-Token"], "v1.t");
  assert.equal(JSON.parse(chat.options.body).message, "hello");
  assert.equal(JSON.parse(chat.options.body).image_data, null);
});

test("same-origin client uses relative paths", async () => {
  const { impl, calls } = fakeFetch((url) => (url === "/api/session" ? { body: session } : { body: {} }));
  await createChatClient("", { fetchImpl: impl }).resetChat();
  assert.deepEqual(calls.map((c) => c.url), ["/api/session", "/api/chat/reset"]);
});

test("a 401 gets a fresh session and one retry", async () => {
  let chats = 0;
  const { impl, calls } = fakeFetch((url) => {
    if (url.endsWith("/api/session")) return { body: session };
    chats += 1;
    return chats === 1 ? { status: 401, body: { detail: "expired" } } : { body: { answer: "ok" } };
  });
  const client = createChatClient("", { fetchImpl: impl });
  assert.equal((await client.sendChat("x")).answer, "ok");
  assert.equal(calls.filter((c) => c.url.endsWith("/api/session")).length, 2);
});

test("errors carry the server message or a friendly default", async () => {
  const { impl } = fakeFetch((url) => {
    if (url.endsWith("/api/session")) return { body: session };
    return { status: 429, body: {} };
  });
  await assert.rejects(createChatClient("", { fetchImpl: impl }).sendChat("x"), (e) => {
    assert.ok(e instanceof ApiError);
    assert.equal(e.status, 429);
    assert.match(e.message, /Too many/);
    return true;
  });
});

test("checkReady is true, false or null", async () => {
  assert.equal(await createChatClient("", { fetchImpl: fakeFetch(() => ({ status: 200 })).impl }).checkReady(), true);
  assert.equal(await createChatClient("", { fetchImpl: fakeFetch(() => ({ status: 503 })).impl }).checkReady(), false);
  const down = async () => { throw new TypeError("network"); };
  assert.equal(await createChatClient("", { fetchImpl: down }).checkReady(), null);
});
