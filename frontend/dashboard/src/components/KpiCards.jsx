import { percent, seconds } from "../lib/format.js";

function Card({ label, value, hint, tone }) {
  return (
    <div className={`kpi ${tone || ""}`}>
      <span className="kpi-label">{label}</span>
      <strong className="kpi-value">{value}</strong>
      {hint && <span className="kpi-hint">{hint}</span>}
    </div>
  );
}

export default function KpiCards({ stats, loading }) {
  if (loading || !stats) {
    return (
      <section className="kpis" aria-busy="true" aria-label="Key numbers">
        {[...Array(6)].map((_, i) => (
          <div key={i} className="kpi skeleton" />
        ))}
      </section>
    );
  }

  const { used, cap } = stats.budget || { used: 0, cap: 0 };
  const limited = cap > 0;
  const budgetTone = limited && used / cap >= 0.8 ? "warn" : "";
  const noInfo = stats.outcomes?.no_info ?? 0;

  return (
    <section className="kpis" aria-label="Key numbers">
      <Card label="Messages" value={stats.turns.toLocaleString()} hint={`${stats.days} days`} />
      <Card label="Conversations" value={stats.conversations.toLocaleString()} />
      <Card
        label="Answer rate"
        value={percent(stats.answer_rate)}
        hint={`${noInfo} unanswered`}
        tone={stats.answer_rate !== null && stats.answer_rate < 0.7 ? "warn" : ""}
      />
      <Card label="Avg response" value={seconds(stats.avg_latency_ms)} hint="excluding cached" />
      <Card label="Served from cache" value={percent(stats.cache_rate)} />
      <Card
        label="AI calls today"
        value={limited ? `${used} / ${cap}` : String(used)}
        hint={limited ? "daily cap" : "no cap set"}
        tone={budgetTone}
      />
    </section>
  );
}
