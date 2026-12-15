// Page-size choices and wording for the tables' "show 5 / 10 / 20" control. Covered by tests.

export const PAGE_SIZES = [5, 10, 20];
export const DEFAULT_PAGE_SIZE = PAGE_SIZES[0];

export function pageCount(total, limit) {
  return Math.max(1, Math.ceil(Math.max(0, total) / Math.max(1, limit)));
}

export function currentPage(skip, limit) {
  return Math.floor(Math.max(0, skip) / Math.max(1, limit)) + 1;
}

/** "6–10 of 23", or "0 of 0" when empty. */
export function rangeText(skip, limit, total) {
  if (!total) return "0 of 0";
  const from = Math.min(skip + 1, total);
  const to = Math.min(skip + limit, total);
  return `${from.toLocaleString()}–${to.toLocaleString()} of ${total.toLocaleString()}`;
}

/** Start of the last page, used when rows were deleted and the current page no longer exists. */
export function lastPageStart(total, limit) {
  return (pageCount(total, limit) - 1) * limit;
}
