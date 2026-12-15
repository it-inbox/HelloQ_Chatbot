import { Markdown } from "@helloq/chat";
import { useEffect, useRef } from "react";

import { getConversation } from "../lib/api.js";
import { dateTime, outcomeLabel, outcomeTone, seconds } from "../lib/format.js";
import { useAsync } from "../lib/useAsync.js";

export default function TranscriptModal({ convId, onClose }) {
  const { data, loading, error } = useAsync(() => getConversation(convId), [convId]);
  const closeRef = useRef(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose; // the parent passes a new function on every render

  // Close with Escape, focus the close button on open, and give focus back on close.
  useEffect(() => {
    const previous = document.activeElement;
    closeRef.current?.focus();
    const onKey = (event) => event.key === "Escape" && onCloseRef.current();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previous?.focus?.();
    };
  }, []);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Conversation transcript">
        <div className="card-head">
          <h2>Conversation</h2>
          <button ref={closeRef} type="button" className="btn small" onClick={onClose}>
            Close
          </button>
        </div>

        {loading && <p className="muted">Loading…</p>}
        {error && <p className="notice error">{error.message}</p>}

        {data && (
          <>
            <p className="muted">
              Started {dateTime(data.conversation.started_at)}. Personal details such as emails and phone numbers are
              masked.
            </p>
            <ol className="transcript">
              {data.turns.map((turn) => (
                <li key={turn.turn_id}>
                  <div className="bubble user">{turn.question}</div>
                  <div className="bubble bot">
                    <Markdown text={turn.answer} />
                  </div>
                  <div className="turn-meta">
                    <span className={`badge ${outcomeTone(turn.outcome)}`}>{outcomeLabel(turn.outcome)}</span>
                    <span>match {Number(turn.top_score).toFixed(2)}</span>
                    <span>{turn.cached ? "from cache" : seconds(turn.latency_ms)}</span>
                    {turn.has_image && <span>screenshot attached</span>}
                    {turn.sources?.length > 0 && (
                      <span>
                        sources:{" "}
                        {turn.sources
                          .map((s) => s.title || s.url || s.type)
                          .slice(0, 3)
                          .join(", ")}
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </div>
  );
}
