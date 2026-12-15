import { useEffect, useState } from "react";

import { ChatWidget } from "@helloq/chat";
import Conversations from "./components/Conversations.jsx";
import DailyChart from "./components/DailyChart.jsx";
import Documents from "./components/Documents.jsx";
import KpiCards from "./components/KpiCards.jsx";
import Login from "./components/Login.jsx";
import Unanswered from "./components/Unanswered.jsx";
import { getStats, isSignedIn, logout, setExpiredHandler } from "./lib/api.js";
import { useAsync } from "./lib/useAsync.js";

const RANGES = [
  { days: 7, label: "Last 7 days" },
  { days: 30, label: "Last 30 days" },
  { days: 90, label: "Last 90 days" },
];

export default function App() {
  const [signedIn, setSignedIn] = useState(isSignedIn());

  useEffect(() => {
    setExpiredHandler(() => setSignedIn(false));
  }, []);

  if (!signedIn) return <Login onSuccess={() => setSignedIn(true)} />;
  return (
    <Dashboard
      onSignOut={() => {
        logout();
        setSignedIn(false);
      }}
    />
  );
}

function Dashboard({ onSignOut }) {
  const [days, setDays] = useState(7);
  const stats = useAsync(() => getStats(days), [days]);

  // Keep the numbers fresh without the user pressing anything.
  useEffect(() => {
    const timer = setInterval(stats.reload, 60_000);
    return () => clearInterval(timer);
  }, [stats.reload]);

  const ready = stats.data?.ready;

  return (
    <div className="page">
      <header className="topbar">
        <div className="brand">
          <img src="/helloq-logo.png" alt="" width="36" height="36" />
          <div>
            <h1>HelloQ Support Dashboard</h1>
            <p className={`status ${ready === undefined ? "" : ready ? "online" : "offline"}`}>
              {ready === undefined
                ? "Checking assistant…"
                : ready
                  ? "Assistant online"
                  : "Assistant offline: check API keys"}
            </p>
          </div>
        </div>
        <div className="topbar-actions">
          <label className="visually-hidden" htmlFor="range">
            Time range
          </label>
          <select id="range" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {RANGES.map((r) => (
              <option key={r.days} value={r.days}>
                {r.label}
              </option>
            ))}
          </select>
          <button type="button" className="btn" onClick={stats.reload}>
            Refresh
          </button>
          <button type="button" className="btn ghost" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </header>

      <main className="main-column">
        {stats.error && <p className="notice error">Could not load statistics: {stats.error.message}</p>}
        <KpiCards stats={stats.data} loading={stats.loading && !stats.data} />
        <DailyChart rows={stats.data?.per_day} />
        <Unanswered days={days} />
        <Conversations />
        <Documents maxUploadMb={stats.data?.max_upload_mb} />
      </main>

      {/* The same chat button your website shows (shared code in frontend/chat): click to test the bot. */}
      <ChatWidget
        subtitle="Test chat · acts like a website visitor"
        welcome="Test the chat exactly as a visitor would. It uses the same server as your website, and test chats appear in the conversation list too."
        notice={false}
      />
    </div>
  );
}
