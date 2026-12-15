// A small stacked bar chart drawn with SVG (no chart library): purple = messages that were
// answered or handled, pink = messages the bot could not answer.

const W = 720;
const H = 180;
const PAD = { top: 12, right: 8, bottom: 28, left: 32 };

function niceMax(value) {
  if (value <= 5) return 5;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  return Math.ceil(value / magnitude) * magnitude;
}

export default function DailyChart({ rows }) {
  if (!rows) return <section className="card chart skeleton-block" aria-busy="true" />;

  const max = niceMax(Math.max(0, ...rows.map((r) => r.turns)));
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const slot = plotW / rows.length;
  const barW = Math.max(2, Math.min(28, slot * 0.7));
  const y = (v) => PAD.top + plotH - (v / max) * plotH;
  const total = rows.reduce((sum, r) => sum + r.turns, 0);
  const labelEvery = Math.max(1, Math.ceil(rows.length / 8));

  return (
    <section className="card chart">
      <div className="card-head">
        <h2>Messages per day</h2>
        <div className="legend">
          <span className="dot ok" /> Handled <span className="dot miss" /> Not answered
        </div>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Messages per day, ${total} in total over ${rows.length} days`}
        preserveAspectRatio="none"
      >
        {[0, 0.5, 1].map((fraction) => (
          <g key={fraction}>
            <line
              x1={PAD.left}
              x2={W - PAD.right}
              y1={y(max * fraction)}
              y2={y(max * fraction)}
              className="grid-line"
            />
            <text x={PAD.left - 6} y={y(max * fraction) + 4} textAnchor="end" className="axis">
              {Math.round(max * fraction)}
            </text>
          </g>
        ))}
        {rows.map((row, i) => {
          const x = PAD.left + slot * i + (slot - barW) / 2;
          const handled = row.turns - row.no_info;
          return (
            <g key={row.date}>
              <title>{`${row.date}: ${row.turns} messages, ${row.no_info} not answered`}</title>
              <rect x={x} y={y(handled)} width={barW} height={y(0) - y(handled)} className="bar ok" />
              <rect
                x={x}
                y={y(row.turns)}
                width={barW}
                height={y(handled) - y(row.turns)}
                className="bar miss"
              />
              {i % labelEvery === 0 && (
                <text x={x + barW / 2} y={H - 8} textAnchor="middle" className="axis">
                  {row.date.slice(5)}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {total === 0 && <p className="muted center">No messages in this period yet.</p>}
    </section>
  );
}
