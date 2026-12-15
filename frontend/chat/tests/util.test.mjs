import assert from "node:assert/strict";
import { test } from "node:test";

import { formatTime, imageProblem, isHttpsUrl, isYoutubeId, normalizeBase, titleParts } from "../src/util.js";

test("youtube ids and https urls", () => {
  assert.ok(isYoutubeId("3qPbNs_jVpA"));
  assert.ok(!isYoutubeId("short") && !isYoutubeId(undefined) && !isYoutubeId('"><script>'));
  assert.ok(isHttpsUrl("https://youtu.be/3qPbNs_jVpA"));
  assert.ok(!isHttpsUrl("http://x.io") && !isHttpsUrl("javascript:alert(1)") && !isHttpsUrl(null));
});

test("image rules", () => {
  assert.equal(imageProblem({ type: "image/png", size: 1000 }), "");
  assert.ok(imageProblem({ type: "image/gif", size: 1000 }));
  assert.ok(imageProblem({ type: "image/jpeg", size: 5_000_001 }));
});

test("api base is normalised", () => {
  assert.equal(normalizeBase("https://chat.example.com///"), "https://chat.example.com");
  assert.equal(normalizeBase(""), "");
  assert.equal(normalizeBase(undefined), "");
});

test("message time is short and lower-case", () => {
  assert.equal(formatTime(new Date(2026, 10, 18, 11, 28)), "11:28am");
  assert.equal(formatTime(new Date(2026, 10, 18, 0, 5)), "12:05am");
  assert.equal(formatTime(new Date(2026, 10, 18, 13, 7)), "1:07pm");
  assert.equal(formatTime("not a date"), "");
});

test("the hero title marks the **bold** words as the accent", () => {
  assert.deepEqual(titleParts("Your **Smart Assistant** for HelloQ"), [
    { text: "Your ", accent: false },
    { text: "Smart Assistant", accent: true },
    { text: " for HelloQ", accent: false },
  ]);
  assert.deepEqual(titleParts("Plain"), [{ text: "Plain", accent: false }]);
});
