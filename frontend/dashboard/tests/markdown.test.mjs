import assert from "node:assert/strict";
import { test } from "node:test";

import { isSafeUrl, parseInline, parseMarkdown } from "../src/lib/markdown.js";

test("safe URL protocols only", () => {
  assert.ok(isSafeUrl("https://thehelloq.com"));
  assert.ok(isSafeUrl("mailto:help@thehelloq.com"));
  assert.ok(!isSafeUrl("javascript:alert(1)"));
  assert.ok(!isSafeUrl("data:text/html,<script>1</script>"));
  assert.ok(!isSafeUrl("not a url"));
});

test("inline formatting", () => {
  const nodes = parseInline("Use **Settings** then `Privacy` and *save*.");
  assert.deepEqual(nodes.map((n) => n.type), ["text", "strong", "text", "code", "text", "em", "text"]);
});

test("javascript links become plain text", () => {
  const [node] = parseInline("[click](javascript:alert(1))");
  assert.equal(node.type, "text");
  assert.equal(node.value, "click");
});

test("bare urls become links without trailing punctuation", () => {
  const nodes = parseInline("See https://thehelloq.com/faq.");
  const link = nodes.find((n) => n.type === "link");
  assert.equal(link.href, "https://thehelloq.com/faq");
  assert.equal(nodes.at(-1).value, ".");
});

test("raw HTML and images stay as text", () => {
  const blocks = parseMarkdown('<img src=x onerror=alert(1)>\n![a](https://evil.example/p.png)');
  assert.equal(blocks.length, 1);
  assert.equal(blocks[0].type, "paragraph");
  const types = blocks[0].lines.flat().map((n) => n.type);
  assert.ok(!types.includes("image"));
});

test("blocks: headings, lists, code, quotes", () => {
  const blocks = parseMarkdown(
    "## Steps\n1. Open the app\n2. Tap **Settings**\n\n- one\n- two\n\n```\ncode here\n```\n> note",
  );
  assert.deepEqual(blocks.map((b) => b.type), ["heading", "list", "list", "code", "quote"]);
  assert.equal(blocks[1].ordered, true);
  assert.equal(blocks[1].items.length, 2);
  assert.equal(blocks[2].ordered, false);
  assert.equal(blocks[3].value, "code here");
});

test("empty and odd input does not throw", () => {
  assert.deepEqual(parseMarkdown(""), []);
  assert.deepEqual(parseMarkdown(null), []);
  assert.ok(parseMarkdown("**unclosed and `tick").length === 1);
});
