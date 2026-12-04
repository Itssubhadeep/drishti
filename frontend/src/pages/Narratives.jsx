import { useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { CaseHeader } from "../components/Layout.jsx";
import { ClusterGraph, SpreadTimeline } from "../components/charts.jsx";
import { Empty, Loading, Platform, useLoad } from "../components/ui.jsx";
import { fmtTime, short } from "../format.js";

function NarrativeDetail({ cn, label }) {
  const d = useLoad(() => api.narrative(cn, label), [cn, label]);
  return (
    <Loading state={d}>
      {d.data && (
        <div className="panel stack">
          <div>
            <span className="mono muted">{d.data.label}</span>
            <h2 style={{ marginTop: 4, lineHeight: 1.4 }}>{d.data.title}</h2>
            <div className="muted" style={{ marginTop: 6 }}>Key terms: {d.data.key_terms || "—"}</div>
          </div>
          <div className="chips" aria-label="Spread path">
            {d.data.platforms.map((p, i) => (
              <span key={p.platform} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                {i > 0 && <span className="muted">→</span>}
                <Platform name={p.platform} /><span className="muted" style={{ fontSize: 12 }}>
                  {p.count} · first {fmtTime(p.first_seen)}</span>
              </span>
            ))}
          </div>
          <SpreadTimeline timeline={d.data.timeline} originId={d.data.origin_post_id} />
          <div className="muted" style={{ fontSize: 12 }}>
            Ringed dot = earliest collected post. Large dots = flagged posts. {d.data.note}
          </div>
          <div className="table-wrap"><table>
            <thead><tr><th>Posted</th><th>Source</th><th>Content</th><th>Risk</th></tr></thead>
            <tbody>{d.data.timeline.map((p) => (
              <tr key={p.id}>
                <td className="mono muted">{fmtTime(p.published_at)}{p.id === d.data.origin_post_id && <div style={{ color: "var(--crit)" }}>origin?</div>}</td>
                <td><Platform name={p.platform} /></td>
                <td><a href={p.url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--text)" }}>{short(p.text, 160)}</a></td>
                <td className="mono">{p.risk_score ?? "—"}</td>
              </tr>))}
            </tbody>
          </table></div>
        </div>
      )}
    </Loading>
  );
}

export default function Narratives() {
  const { cn, stats } = useOutletContext();
  const [params, setParams] = useSearchParams();
  const narr = useLoad(() => api.narratives(cn), [cn]);
  const clusters = useLoad(() => api.clusters(cn), [cn]);
  const chosen = params.get("n") || narr.data?.[0]?.label;

  return (
    <>
      <CaseHeader title="Narratives & coordination" case={stats.data?.case} />
      <p className="muted" style={{ margin: 0 }}>
        Where a story started, how it moved across platforms, and which accounts pushed it together.
        Results come from the last Correlate run (Overview).
      </p>

      <h2 style={{ marginTop: 6 }}>Narratives</h2>
      <Loading state={narr}>
        {narr.data?.length === 0 ? <div className="panel"><Empty>No narratives yet. Run Correlate on the Overview.</Empty></div> : (
          <div className="row">
            <section className="panel flush col-1" style={{ maxHeight: "80vh", overflowY: "auto" }} aria-label="Narratives">
              {narr.data?.map((n) => (
                <button key={n.label} className={`list-item${chosen === n.label ? " on" : ""}`}
                  onClick={() => setParams({ n: n.label })}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <span className="mono muted">{n.label}</span>
                    {n.flagged_posts > 0 ? <span className="pill High">{n.flagged_posts} flagged</span> : <span className="pill Low">0 flagged</span>}
                  </div>
                  <div style={{ fontWeight: 600, marginTop: 6, lineHeight: 1.4 }}>{short(n.title, 100)}</div>
                  <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
                    {n.n_posts} posts · {n.platforms.map((p) => p.platform).join(" → ")}
                  </div>
                </button>
              ))}
            </section>
            <section className="col-2">{chosen && <NarrativeDetail cn={cn} label={chosen} />}</section>
          </div>
        )}
      </Loading>

      <h2 style={{ marginTop: 10 }}>Coordination clusters</h2>
      <Loading state={clusters}>
        {clusters.data?.length === 0 && (
          <div className="panel"><Empty>No coordinated clusters found. Organic activity rarely forms clusters; this is a normal result.</Empty></div>
        )}
        {clusters.data?.map((c) => (
          <div key={c.label} className="panel row" style={{ alignItems: "center" }}>
            <div style={{ flex: "0 1 360px" }}><ClusterGraph nodes={c.graph.nodes} edges={c.graph.edges} /></div>
            <div className="col-2 stack">
              <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <h2>Cluster {c.label}</h2>
                <span className="pill High">score {c.score.toFixed(2)}</span>
                <span className="muted">{c.n_accounts} accounts · {c.n_posts} posts</span>
              </div>
              <ul className="reasons">{c.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
              <details>
                <summary style={{ cursor: "pointer" }}>Show the {c.posts.length} posts</summary>
                <div className="table-wrap" style={{ marginTop: 8 }}><table>
                  <thead><tr><th>Posted</th><th>Source</th><th>Account</th><th>Content</th></tr></thead>
                  <tbody>{c.posts.map((p) => (
                    <tr key={p.id}><td className="mono muted">{fmtTime(p.published_at)}</td><td><Platform name={p.platform} /></td>
                      <td className="mono">{p.author_hash}</td>
                      <td><a href={p.url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--text)" }}>{short(p.text, 120)}</a></td></tr>))}
                  </tbody>
                </table></div>
              </details>
              <div className="muted" style={{ fontSize: 12 }}>A cluster is a lead, not proof of a bot network: real people also copy viral messages.</div>
            </div>
          </div>
        ))}
      </Loading>
    </>
  );
}
