import assert from "node:assert/strict";
import { test } from "node:test";

import {
  fileSize,
  outcomeLabel,
  outcomeTone,
  percent,
  seconds,
  timeAgo,
  truncate,
} from "../src/lib/format.js";

test("percent and seconds handle missing values", () => {
  assert.equal(percent(0.8567), "86%");
  assert.equal(percent(null), "–");
  assert.equal(percent(undefined), "–");
  assert.equal(seconds(850), "850 ms");
  assert.equal(seconds(1840), "1.8 s");
  assert.equal(seconds(null), "–");
});

test("fileSize", () => {
  assert.equal(fileSize(512), "512 B");
  assert.equal(fileSize(2048), "2 KB");
  assert.equal(fileSize(5 * 1024 * 1024), "5.0 MB");
  assert.equal(fileSize(-1), "–");
  assert.equal(fileSize(undefined), "–");
});

test("truncate collapses whitespace and shortens", () => {
  assert.equal(truncate("a   b\n c"), "a b c");
  assert.equal(truncate("x".repeat(200), 10).length, 10);
  assert.ok(truncate("x".repeat(200), 10).endsWith("…"));
  assert.equal(truncate(null), "");
});

test("timeAgo", () => {
  const now = Date.parse("2026-11-03T12:00:00Z");
  assert.equal(timeAgo("2026-11-03T11:59:40Z", now), "just now");
  assert.equal(timeAgo("2026-11-03T11:30:00Z", now), "30 min ago");
  assert.equal(timeAgo("2026-11-03T09:00:00Z", now), "3 h ago");
  assert.equal(timeAgo("2026-10-30T12:00:00Z", now), "4 d ago");
  assert.equal(timeAgo("nonsense", now), "–");
  assert.equal(timeAgo("2026-11-04T12:00:00Z", now), "just now"); // clock skew never goes negative
});

test("outcomes have labels and tones, with safe fallbacks", () => {
  assert.equal(outcomeLabel("no_info"), "No answer found");
  assert.equal(outcomeTone("no_info"), "warn");
  assert.equal(outcomeLabel("sensitive"), "Needs a human");
  assert.equal(outcomeTone("sensitive"), "bad");
  assert.equal(outcomeLabel("off_topic"), "Out of scope");
  assert.equal(outcomeTone("blocked"), "bad");
  assert.equal(outcomeLabel("something_new"), "something_new");
  assert.equal(outcomeTone("something_new"), "neutral");
});
