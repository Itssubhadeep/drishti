// Small SVG charts written by hand (no chart library), so each one is easy to explain.
import { platformColor } from "../format.js";

/* Activity over time: all posts (blue area) and flagged posts (orange line). */
export function ActivityChart({ data, bucket }) {
  if (!data || data.length === 0) return <div className="empty">No dated posts yet.</div>;
  const W = 700, H = 220, L = 40, R = 10, T = 14, B = 34;
  const max = Math.max(1, ...data.map((d) => d.posts));
  const x = (i) => L + (data.length === 1 ? (W - L - R) / 2 : (i * (W - L - R)) / (data.length - 1));
  const y = (v) => T + (H - T - B) * (1 - v / max);
  const line = (key) => data.map((d, i) => `${x(i)},${y(d[key])}`).join(" ");
  const ticks = [0, Math.round(max / 2), max];
  const every = Math.max(1, Math.ceil(data.length / 6));
  const label = (t) => (bucket === "day" ? t.slice(5) : t.slice(5, 13).replace(" ", " ") + "h");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img"
      aria-label={`Posts and flagged posts per ${bucket}`}>
      {ticks.map((v) => (
        <g key={v}>
          <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="#1E2943" />
          <text x={L - 8} y={y(v) + 4} fill="#93A0B8" fontSize="11" textAnchor="end">{v}</text>
        </g>
      ))}
      <polygon points={`${x(0)},${y(0)} ${line("posts")} ${x(data.length - 1)},${y(0)}`} fill="#38BDF8" fillOpacity="0.1" />
      <polyline points={line("posts")} fill="none" stroke="#38BDF8" strokeWidth="2" />
      <polyline points={line("flagged")} fill="none" stroke="#FB923C" strokeWidth="2.5" />
      {data.map((d, i) => d.flagged > 0 && <circle key={i} cx={x(i)} cy={y(d.flagged)} r="3.5" fill="#FB923C" />)}
      {data.map((d, i) => i % every === 0 && (
        <text key={d.t} x={x(i)} y={H - 10} fill="#93A0B8" fontSize="11" textAnchor="middle">{label(d.t)}</text>
      ))}
    </svg>
  );
}

/* Coordination cluster: accounts on a circle, a line for every coordinated link. */
export function ClusterGraph({ nodes, edges }) {
  const S = 320, C = S / 2, Rr = nodes.length > 1 ? 120 : 0;
  const pos = Object.fromEntries(nodes.map((n, i) => {
    const a = (2 * Math.PI * i) / nodes.length - Math.PI / 2;
    return [n, [C + Rr * Math.cos(a), C + Rr * Math.sin(a)]];
  }));
  const degree = Object.fromEntries(nodes.map((n) => [n, 0]));
  edges.forEach((e) => { degree[e.source] += e.weight; degree[e.target] += e.weight; });
  const maxDeg = Math.max(1, ...Object.values(degree));
  return (
    <svg viewBox={`0 0 ${S} ${S}`} style={{ width: "100%", maxWidth: 360, height: "auto" }} role="img"
      aria-label={`${nodes.length} accounts with ${edges.length} coordinated links`}>
      {edges.map((e, i) => (
        <line key={i} x1={pos[e.source][0]} y1={pos[e.source][1]} x2={pos[e.target][0]} y2={pos[e.target][1]}
          stroke="#FB923C" strokeOpacity="0.45" strokeWidth={1 + Math.min(e.weight, 4)} />
      ))}
      {nodes.map((n) => (
        <g key={n}>
          <circle cx={pos[n][0]} cy={pos[n][1]} r={7 + (8 * degree[n]) / maxDeg} fill="#FB923C" stroke="#070B16" strokeWidth="2" />
          <title>{n}</title>
        </g>
      ))}
    </svg>
  );
}

/* Narrative spread: one lane per platform, a dot per post, earliest post ringed. */
export function SpreadTimeline({ timeline, originId }) {
  const dated = timeline.filter((p) => p.published_at);
  if (dated.length === 0) return <div className="empty">No dated posts in this narrative.</div>;
  const lanes = [...new Set(dated.map((p) => p.platform))];
  const ts = dated.map((p) => new Date(p.published_at + (/[zZ]|[+-]\d\d:\d\d$/.test(p.published_at) ? "" : "Z")).getTime());
  const t0 = Math.min(...ts), t1 = Math.max(...ts), span = Math.max(t1 - t0, 1);
  const W = 760, L = 110, R = 20, laneH = 50, H = lanes.length * laneH + 36;
  const x = (t) => L + ((t - t0) / span) * (W - L - R);
  const fmt = (t) => new Date(t).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
  return (
    <div className="table-wrap">
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", minWidth: 560, height: "auto" }} role="img"
        aria-label={`Spread of the narrative across ${lanes.join(", ")}`}>
        {lanes.map((l, i) => (
          <g key={l}>
            <text x="0" y={i * laneH + 30} fill="#B6C0D4" fontSize="13">{l}</text>
            <line x1={L} x2={W - R} y1={i * laneH + 26} y2={i * laneH + 26} stroke="#1E2943" />
          </g>
        ))}
        {dated.map((p, k) => {
          const cx = x(ts[k]), cy = lanes.indexOf(p.platform) * laneH + 26;
          return (
            <g key={p.id}>
              {p.id === originId && <circle cx={cx} cy={cy} r="13" fill="none" stroke="#FDA4AF" strokeWidth="2" />}
              <circle cx={cx} cy={cy} r={(p.risk_score || 0) >= 20 ? 7 : 5} fill={platformColor(p.platform)}
                fillOpacity={(p.risk_score || 0) >= 20 ? 1 : 0.55} />
              <title>{`${p.platform} · ${fmt(ts[k])}\n${p.text}`}</title>
            </g>
          );
        })}
        <text x={L} y={H - 6} fill="#6B7894" fontSize="11">{fmt(t0)}</text>
        <text x={W - R} y={H - 6} fill="#6B7894" fontSize="11" textAnchor="end">{fmt(t1)}</text>
      </svg>
    </div>
  );
}
