import { useEffect, useState } from "react";

import { getUnanswered } from "../lib/api.js";
import { timeAgo, truncate } from "../lib/format.js";
import { DEFAULT_PAGE_SIZE } from "../lib/paging.js";
import { useAsync } from "../lib/useAsync.js";
import Pager from "./Pager.jsx";

export default function Unanswered({ days }) {
  const [view, setView] = useState({ skip: 0, limit: DEFAULT_PAGE_SIZE });
  useEffect(() => setView((v) => ({ ...v, skip: 0 })), [days]);

  const { data, loading, error, reload } = useAsync(
    () => getUnanswered({ days, skip: view.skip, limit: view.limit }),
    [days, view.skip, view.limit],
  );

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>Questions the bot could not answer</h2>
          <p className="muted">
            The fastest way to improve the bot: write or upload content that answers these, most asked first.
          </p>
        </div>
        <button type="button" className="btn small" onClick={reload}>
          Refresh
        </button>
      </div>

      {error && <p className="notice error">{error.message}</p>}
      {loading && !data && <p className="muted">Loading…</p>}
      {data && data.total === 0 && <p className="empty">Nothing unanswered in this period.</p>}

      {data && data.items.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Question</th>
                <th className="num">Times asked</th>
                <th className="num" title="Similarity of the closest content we have. Higher means closer to an answer.">
                  Closest match
                </th>
                <th>Last asked</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((row) => (
                <tr key={`${row.question}-${row.last_seen}`}>
                  <td>{truncate(row.question, 140)}</td>
                  <td className="num">{row.count}</td>
                  <td className="num">{row.avg_top_score.toFixed(2)}</td>
                  <td>{timeAgo(row.last_seen)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && data.total > 0 && <Pager id="unanswered" {...view} total={data.total} onChange={setView} />}
    </section>
  );
}
