import assert from "node:assert/strict";
import { test } from "node:test";

import { DEFAULT_PAGE_SIZE, PAGE_SIZES, currentPage, lastPageStart, pageCount, rangeText } from "../src/lib/paging.js";

test("sizes are 5, 10 and 20, starting with 5", () => {
  assert.deepEqual(PAGE_SIZES, [5, 10, 20]);
  assert.equal(DEFAULT_PAGE_SIZE, 5);
});

test("page counting", () => {
  assert.equal(pageCount(0, 5), 1);
  assert.equal(pageCount(5, 5), 1);
  assert.equal(pageCount(6, 5), 2);
  assert.equal(pageCount(23, 10), 3);
  assert.equal(currentPage(0, 5), 1);
  assert.equal(currentPage(10, 5), 3);
});

test("range text", () => {
  assert.equal(rangeText(0, 5, 0), "0 of 0");
  assert.equal(rangeText(0, 5, 3), "1–3 of 3");
  assert.equal(rangeText(5, 5, 23), "6–10 of 23");
  assert.equal(rangeText(20, 5, 23), "21–23 of 23");
});

test("last page start after deleting rows", () => {
  assert.equal(lastPageStart(0, 5), 0);
  assert.equal(lastPageStart(5, 5), 0);
  assert.equal(lastPageStart(11, 5), 10);
});
