import { useEffect, useState } from "react";

import { getConversations } from "../lib/api.js";
import { OUTCOME_LABELS, outcomeLabel, outcomeTone, timeAgo, truncate } from "../lib/format.js";
import { DEFAULT_PAGE_SIZE } from "../lib/paging.js";
import { useAsync } from "../lib/useAsync.js";
import Pager from "./Pager.jsx";
import TranscriptModal from "./TranscriptModal.jsx";

export default function Conversations() {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [outcome, setOutcome] = useState("");
  const [view, setView] = useState({ skip: 0, limit: DEFAULT_PAGE_SIZE });
  const [openId, setOpenId] = useState(null);

  // Wait until the user stops typing before searching.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search.trim());
      setView((v) => ({ ...v, skip: 0 }));
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const { data, loading, error, reload } = useAsync(
    () => getConversations({ skip: view.skip, limit: view.limit, outcome, q: query }),
    [view.skip, view.limit, outcome, query],
  );

  return (
    <section className="card">
      <div className="card-head">
        <h2>Conversations</h2>
        <button type="button" className="btn small" onClick={reload}>
          Refresh
        </button>
      </div>

      <div className="filters">
        <label className="visually-hidden" htmlFor="conv-search">
          Search questions
        </label>
        <input
          id="conv-search"
          type="search"
          placeholder="Search what visitors asked…"
          value={search}
          maxLength={100}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label className="visually-hidden" htmlFor="conv-outcome">
          Filter by result
        </label>
        <select
          id="conv-outcome"
          value={outcome}
          onChange={(e) => {
            setOutcome(e.target.value);
            setView((v) => ({ ...v, skip: 0 }));
          }}
        >
          <option value="">All results</option>
          {Object.entries(OUTCOME_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="notice error">{error.message}</p>}
      {loading && !data && <p className="muted">Loading…</p>}
      {data && data.items.length === 0 && <p className="empty">No conversations match.</p>}

      {data && data.items.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>First question</th>
                <th className="num">Messages</th>
                <th>Results</th>
                <th>Last activity</th>
                <th>
                  <span className="visually-hidden">Open</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((conv) => (
                <tr key={conv.conv_id}>
                  <td>{truncate(conv.first_question, 100)}</td>
                  <td className="num">{conv.turns}</td>
                  <td>
                    {Object.entries(conv.outcomes || {}).map(([name, count]) => (
                      <span key={name} className={`badge ${outcomeTone(name)}`}>
                        {outcomeLabel(name)}
                        {count > 1 ? ` ×${count}` : ""}
                      </span>
                    ))}
                  </td>
                  <td>{timeAgo(conv.last_at)}</td>
                  <td>
                    <button type="button" className="btn small" onClick={() => setOpenId(conv.conv_id)}>
                      View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && data.total > 0 && <Pager id="conversations" {...view} total={data.total} onChange={setView} />}

      {openId && <TranscriptModal convId={openId} onClose={() => setOpenId(null)} />}
    </section>
  );
}
