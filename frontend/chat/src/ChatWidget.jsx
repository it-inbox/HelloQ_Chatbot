import { useEffect, useState } from "react";

import ChatPanel from "./ChatPanel.jsx";
import Orb from "./Orb.jsx";

const STORE_KEY = "helloq-chat-open";

function readSaved() {
  try {
    const saved = window.sessionStorage.getItem(STORE_KEY);
    return saved === null ? null : saved === "1";
  } catch {
    return null;
  }
}

function save(open) {
  try {
    window.sessionStorage.setItem(STORE_KEY, open ? "1" : "0");
  } catch {
    /* private mode: it just forgets */
  }
}

/**
 * Floating chat button for a website. Click to open the chat, click again (or × or Esc) to close.
 * Closing only hides it, so the conversation is kept. Every ChatPanel prop works here too
 * (apiBase, logoUrl, title, subtitle, welcome, notice).
 *
 * Extra props: position ("right" | "left"), defaultOpen, zIndex.
 */
export default function ChatWidget({ position = "right", defaultOpen = false, zIndex, ...panelProps }) {
  const [open, setOpen] = useState(() => readSaved() ?? defaultOpen);
  const [mounted, setMounted] = useState(open); // build the chat on first open, then keep it
  const [focusKey, setFocusKey] = useState(0);

  function change(next) {
    setOpen(next);
    save(next);
    if (next) {
      setMounted(true);
      setFocusKey((k) => k + 1);
    }
  }

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key === "Escape") change(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const style = zIndex ? { zIndex } : undefined;
  return (
    <div className={`hq-widget${position === "left" ? " hq-left" : ""}`} data-open={open}>
      <div
        id="helloq-chat-panel"
        className="hq-widget-panel"
        role="dialog"
        aria-label="Qbot, HelloQ support chat"
        aria-hidden={!open}
        style={style}
      >
        {mounted && <ChatPanel {...panelProps} autoFocusKey={focusKey} onClose={() => change(false)} />}
      </div>
      <button
        type="button"
        className={`hq-launcher${open ? " hq-launcher-open" : ""}`}
        style={style}
        aria-controls="helloq-chat-panel"
        aria-expanded={open}
        aria-label={open ? "Close Qbot chat" : "Open Qbot chat"}
        onClick={() => change(!open)}
      >
        {open ? (
          <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        ) : (
          <Orb size={60} />
        )}
      </button>
    </div>
  );
}
