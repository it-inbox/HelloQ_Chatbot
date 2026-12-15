import { useEffect } from "react";

import { PAGE_SIZES, currentPage, lastPageStart, pageCount, rangeText } from "../lib/paging.js";

/**
 * "Show 5 / 10 / 20" + Previous / Next, shared by the three tables.
 * `onChange({ skip, limit })` is called for every change. Changing the size goes back to page 1.
 */
export default function Pager({ id, skip, limit, total, onChange }) {
  const pages = pageCount(total, limit);
  const page = currentPage(skip, limit);

  // Rows were deleted and this page no longer exists: step back to the last one.
  useEffect(() => {
    if (total > 0 && skip >= total) onChange({ skip: lastPageStart(total, limit), limit });
  }, [total, skip, limit, onChange]);

  return (
    <div className="pager">
      <label className="pager-size muted" htmlFor={`${id}-size`}>
        Show
        <select
          id={`${id}-size`}
          value={limit}
          onChange={(e) => onChange({ skip: 0, limit: Number(e.target.value) })}
        >
          {PAGE_SIZES.map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>
        rows
      </label>
      <span className="muted" aria-live="polite">
        {rangeText(skip, limit, total)}
      </span>
      <div>
        <button
          type="button"
          className="btn small"
          disabled={page <= 1}
          onClick={() => onChange({ skip: Math.max(0, skip - limit), limit })}
        >
          Previous
        </button>
        <span className="pager-page">
          {page} / {pages}
        </span>
        <button
          type="button"
          className="btn small"
          disabled={page >= pages}
          onClick={() => onChange({ skip: skip + limit, limit })}
        >
          Next
        </button>
      </div>
    </div>
  );
}
