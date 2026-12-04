import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { CaseHeader } from "../components/Layout.jsx";
import { ActivityChart } from "../components/charts.jsx";
import { ActionButton, Bars, Category, Empty, Kpi, Loading, Pill, Platform, useApp, useLoad } from "../components/ui.jsx";
import { fmtTime, num, platformColor, short } from "../format.js";

export default function Overview() {
  const { cn, cid, stats } = useOutletContext();
  const { examiner, notify } = useApp();
  const flags = useLoad(() => api.flags(cn, { limit: 8 }), [cn]);
  const narr = useLoad(() => api.narratives(cn), [cn]);
  const refresh = () => { stats.reload(); flags.reload(); narr.reload(); };
  const s = stats.data;
  const sealed = s?.case?.status === "sealed";

  const collect = async () => {
    const r = await api.search(cn, examiner);
    const errs = Object.entries(r.errors || {}).filter(([, v]) => !v.startsWith("skipped"));
    notify(`Collected ${r.new_posts} new posts (${r.duplicates_skipped} duplicates skipped)` +
      (errs.length ? `. Problems: ${errs.map(([k, v]) => `${k}: ${v}`).join("; ")}` : "."), errs.length ? "error" : "info");
    refresh();
  };
  const analyse = async () => {
    const r = await api.analyze(cn, examiner);
    notify(`Analysed ${r.posts_analysed} posts, ${r.flagged} flagged for review.`);
    refresh();
  };
  const correlate = async () => {
    const r = await api.correlate(cn, examiner);
    notify(`${r.coordination_clusters} coordination cluster(s), ${r.narratives} narrative(s); ${r.flagged_after_rescoring} posts flagged.`);
    refresh();
  };

  const pending = s?.flags_by_status?.pending || 0;
  const sev = s?.pending_by_severity || {};
  const total = s?.posts_total || 0;
  const sources = Object.entries(s?.posts_by_platform || {}).sort((a, b) => b[1] - a[1])
    .map(([label, value]) => ({ label, value, color: platformColor(label) }));

  return (
    <>
      <CaseHeader title="Overview" case={s?.case}>
        <ActionButton onRun={collect} disabled={sealed}>Collect now</ActionButton>
        <ActionButton onRun={analyse} disabled={sealed}>Analyse</ActionButton>
        <ActionButton onRun={correlate} className="primary" disabled={sealed}>Correlate</ActionButton>
      </CaseHeader>
      <p className="muted" style={{ margin: 0 }}>
        <span className="live" /> Collect pulls public posts from every source for the case keywords and dates ·
        Analyse scores new posts · Correlate finds coordinated clusters and narratives, then re-scores everything.
      </p>

      <Loading state={stats}>
        {s && (
          <>
            <section className="kpis" aria-label="Key figures">
              <Kpi label="Posts collected" value={num(total)} sub={`${Object.keys(s.posts_by_platform).length} sources`} />
              <Kpi label="Awaiting review" value={num(pending)} alert={pending > 0}
                sub={pending ? ["Critical", "High", "Medium"].filter((k) => sev[k]).map((k) => `${sev[k]} ${k.toLowerCase()}`).join(" · ") : "Nothing pending"} />
              <Kpi label="Coordination clusters" value={num(s.clusters)} sub="Accounts posting together" />
              <Kpi label="Narratives" value={num(s.narratives)} sub={`${s.factcheck_claims} known false claims in knowledge base`} />
              <Kpi label="OPSEC flags" value={num(s.flags_by_category.opsec || 0)} sub="Possible disclosures" />
            </section>

            <section className="row">
              <div className="panel col-2">
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                  <h2>Activity per {s.timeline_bucket}</h2>
                  <span className="muted" style={{ fontSize: 12, display: "flex", gap: 14 }}>
                    <span><span className="dot" style={{ background: "#38BDF8" }} /> all posts</span>
                    <span><span className="dot" style={{ background: "#FB923C" }} /> flagged posts</span>
                  </span>
                </div>
                <div style={{ marginTop: 12 }}><ActivityChart data={s.timeline} bucket={s.timeline_bucket} /></div>
              </div>
              <div className="panel col-1 stack">
                <h2>Posts by source</h2>
                {sources.length ? <Bars rows={sources} total={total} /> : <Empty>No posts yet. Press “Collect now”.</Empty>}
              </div>
            </section>
          </>
        )}
      </Loading>

      <section className="row">
        <div className="panel flush col-3">
          <div className="panel-head">
            <h2>Highest-risk items awaiting review</h2>
            <Link to={`/case/${cid}/review`}>Open review queue →</Link>
          </div>
          <Loading state={flags}>
            {flags.data?.length === 0 && <Empty>No pending flags. Run Analyse or Correlate after collecting.</Empty>}
            {flags.data?.length > 0 && (
              <div className="table-wrap"><table>
                <thead><tr><th>Source</th><th>Content</th><th>Signal</th><th>Posted</th></tr></thead>
                <tbody>{flags.data.map((f) => (
                  <tr key={f.flag_id}>
                    <td><Platform name={f.post.platform} /></td>
                    <td style={{ maxWidth: 380 }}>{short(f.post.title || f.post.text, 150)}
                      <div className="chips" style={{ marginTop: 6 }}>{f.categories.map((c) => <Category key={c} name={c} />)}</div></td>
                    <td><Pill value={f.severity} /><div className="mono muted" style={{ marginTop: 4 }}>{f.risk_score}</div></td>
                    <td className="mono muted">{fmtTime(f.post.published_at)}</td>
                  </tr>))}
                </tbody>
              </table></div>
            )}
          </Loading>
        </div>

        <div className="panel col-1 stack">
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <h2>Top narratives</h2><Link to={`/case/${cid}/narratives`}>Explore →</Link>
          </div>
          <Loading state={narr}>
            {narr.data?.length === 0 && <Empty>Run Correlate to group posts into narratives.</Empty>}
            {narr.data?.slice(0, 4).map((n) => (
              <Link key={n.label} to={`/case/${cid}/narratives?n=${n.label}`} className="panel"
                style={{ background: "var(--panel-2)", color: "var(--text)", padding: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <b style={{ lineHeight: 1.4 }}>{short(n.title, 90)}</b>
                  {n.flagged_posts > 0 && <span className="pill High">{n.flagged_posts} flagged</span>}
                </div>
                <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
                  {n.n_posts} posts · {n.platforms.map((p) => p.platform).join(" → ")}
                </div>
              </Link>
            ))}
          </Loading>
        </div>
      </section>

      <footer className="muted" style={{ fontSize: 12, borderTop: "1px solid var(--border)", paddingTop: 14 }}>
        Every flag requires human review · no automated action is taken · all actions are recorded in the chain of custody
      </footer>
    </>
  );
}
