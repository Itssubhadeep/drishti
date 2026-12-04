import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { CaseHeader } from "../components/Layout.jsx";
import { ActionButton, Empty, Kpi, Loading, useApp, useLoad } from "../components/ui.jsx";
import { fmtTime, num } from "../format.js";

export default function Report() {
  const { cn, stats } = useOutletContext();
  const { examiner, notify } = useApp();
  const custody = useLoad(() => api.custody(cn), [cn]);
  const [verify, setVerify] = useState(null);
  const [sealResult, setSealResult] = useState(null);
  const [allowPending, setAllowPending] = useState(false);
  const s = stats.data;
  const c = s?.case;
  const sealed = c?.status === "sealed";
  const st = s?.flags_by_status || {};

  const runVerify = async () => { setVerify(await api.verify(cn)); custody.reload(); };
  const seal = async () => {
    const r = await api.seal(cn, examiner, allowPending);
    setSealResult(r);
    notify("Case sealed. No further collection, analysis or decisions are possible.");
    stats.reload(); custody.reload();
  };

  return (
    <>
      <CaseHeader title="Report & custody" case={c} />
      <Loading state={stats}>
        {c && (
          <>
            <section className="panel" style={{ display: "flex", flexWrap: "wrap", gap: 20, justifyContent: "space-between" }}>
              <div style={{ flex: "1 1 380px" }}>
                <span className="case-chip">{c.case_number}</span>
                <h2 style={{ marginTop: 8, fontSize: 22 }}>{c.title}</h2>
                <div className="muted" style={{ marginTop: 6 }}>
                  {[c.agency, c.case_type?.replaceAll("_", " "), c.region].filter(Boolean).join(" · ")}<br />
                  Scope: {c.keywords} · {fmtTime(c.date_from)} – {fmtTime(c.date_to)}
                </div>
              </div>
              <dl style={{ flex: "1 1 320px", margin: 0, display: "grid", gridTemplateColumns: "repeat(2, minmax(0,1fr))", gap: "10px 20px", fontSize: 13 }}>
                <div><dt className="muted">Investigating officer</dt><dd style={{ margin: "2px 0 0", fontWeight: 600 }}>{c.investigating_officer || "—"}</dd></div>
                <div><dt className="muted">Examiner</dt><dd style={{ margin: "2px 0 0", fontWeight: 600 }}>{c.examiner}</dd></div>
                <div><dt className="muted">Opened</dt><dd className="mono" style={{ margin: "2px 0 0" }}>{fmtTime(c.opened_at)}</dd></div>
                <div><dt className="muted">Status</dt><dd style={{ margin: "2px 0 0" }}><span className={`pill ${c.status}`}>{c.status}</span>
                  {c.sealed_at && <span className="mono muted"> {fmtTime(c.sealed_at)}</span>}</dd></div>
              </dl>
            </section>

            <section className="kpis">
              <Kpi label="Posts collected" value={num(s.posts_total)} />
              <Kpi label="Confirmed by analyst" value={num(st.confirmed || 0)} />
              <Kpi label="Escalated" value={num(st.escalated || 0)} />
              <Kpi label="Dismissed (false positives)" value={num(st.dismissed || 0)} />
              <Kpi label="Still pending" value={num(st.pending || 0)} alert={(st.pending || 0) > 0} />
            </section>
          </>
        )}
      </Loading>

      <div className="row">
        <section className="col-1 stack">
          <div className="panel stack">
            <h2>Integrity check</h2>
            <p className="muted" style={{ margin: 0, lineHeight: 1.5 }}>Re-computes the SHA-256 of every stored record and file,
              and checks the hash-chained custody log. Run it before sealing and before producing evidence.</p>
            <div><ActionButton className="primary" onRun={runVerify}>Verify integrity now</ActionButton></div>
            {verify && (
              <div className={`banner ${verify.valid ? "ok" : "bad"}`}>
                {verify.valid ? "✓ All evidence intact." : "✗ Integrity problem found."} {verify.records_checked} records,{" "}
                {verify.files_checked} files checked · custody chain {verify.custody_chain.valid ? "valid" : `broken at entry ${verify.custody_chain.broken_at_seq}`}
                {!verify.valid && <div className="mono">modified records: {verify.modified_records.join(", ") || "none"} ·
                  modified files: {verify.modified_files.join(", ") || "none"} · missing files: {verify.missing_files.join(", ") || "none"}</div>}
              </div>
            )}
          </div>

          <div className="panel stack">
            <h2>Seal the case</h2>
            <p className="muted" style={{ margin: 0, lineHeight: 1.5 }}>
              Sealing runs the integrity check, records one manifest hash over all evidence, and makes the case read-only.
            </p>
            {!sealed && (st.pending || 0) > 0 && (
              <label style={{ display: "flex", gap: 10, alignItems: "flex-start", fontSize: 13 }}>
                <input type="checkbox" checked={allowPending} onChange={(e) => setAllowPending(e.target.checked)} style={{ width: 18, minHeight: 18 }} />
                Seal even though {st.pending} flag(s) are still pending (recorded in the custody log)
              </label>
            )}
            <div><ActionButton className="danger" onRun={seal} disabled={sealed}
              confirm="Seal this case? This cannot be undone.">{sealed ? "Case sealed" : "Seal case & save copy"}</ActionButton></div>
            {sealResult && <div className="banner ok mono">Manifest SHA-256 {sealResult.manifest_sha256}<br />
              {sealResult.evidence_items} evidence items · custody head {sealResult.custody_head.slice(0, 16)}…</div>}
            <div className="muted" style={{ fontSize: 12 }}>PDF case report and evidence bundle export: Phase 6.</div>
          </div>
        </section>

        <section className="panel flush col-2" aria-label="Chain of custody">
          <div className="panel-head">
            <h2>Chain of custody</h2>
            {custody.data && (
              <span className={`banner ${custody.data.verification.valid ? "ok" : "bad"}`} style={{ padding: "4px 10px" }}>
                {custody.data.verification.valid ? `✓ chain valid · ${custody.data.verification.entries} entries` : "✗ chain broken"}
              </span>
            )}
          </div>
          <Loading state={custody}>
            {custody.data?.entries.length === 0 && <Empty>No entries.</Empty>}
            {custody.data?.entries.length > 0 && (
              <div className="table-wrap" style={{ maxHeight: "70vh", overflowY: "auto" }}><table>
                <thead><tr><th>#</th><th>Time</th><th>Actor</th><th>Action</th><th>Details</th><th>Entry hash</th></tr></thead>
                <tbody>{[...custody.data.entries].reverse().map((e) => {
                  const d = JSON.parse(e.details_json || "{}");
                  const summary = Object.entries(d).filter(([, v]) => typeof v !== "object").slice(0, 4)
                    .map(([k, v]) => `${k}: ${v}`).join(" · ");
                  return (
                    <tr key={e.id}>
                      <td className="mono muted">{e.seq}</td>
                      <td className="mono muted nowrap">{fmtTime(e.timestamp)}</td>
                      <td className="nowrap">{e.actor}</td>
                      <td><span className="chip">{e.action.replaceAll("_", " ")}</span></td>
                      <td className="muted wrap-any" style={{ fontSize: 12, maxWidth: 360 }}>{summary}</td>
                      <td className="mono muted" title={e.entry_hash}>{e.entry_hash.slice(0, 10)}…</td>
                    </tr>);
                })}</tbody>
              </table></div>
            )}
          </Loading>
        </section>
      </div>
    </>
  );
}
