import { useEffect, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { CaseHeader } from "../components/Layout.jsx";
import { ActionButton, Category, Empty, Loading, Pill, Platform, useApp, useLoad } from "../components/ui.jsx";
import { CATEGORY_LABELS, fmtTime, short } from "../format.js";

const STATUSES = ["pending", "confirmed", "escalated", "dismissed", "all"];

export default function Review() {
  const { cn, stats } = useOutletContext();
  const { examiner, notify } = useApp();
  const [status, setStatus] = useState("pending");
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const flags = useLoad(() => api.flags(cn, { status, severity, limit: 500 }), [cn, status, severity]);
  const [selected, setSelected] = useState(null);
  const [note, setNote] = useState("");
  const sealed = stats.data?.case?.status === "sealed";

  const list = (flags.data || []).filter((f) => !category || f.categories.includes(category));
  const current = list.find((f) => f.flag_id === selected) || list[0];
  useEffect(() => { setNote(""); }, [current?.flag_id]);

  const decide = (decision) => async () => {
    await api.review(cn, current.flag_id, examiner, decision, note);
    notify(`Flag #${current.flag_id} marked ${decision}. Recorded in the custody log.`);
    const idx = list.findIndex((f) => f.flag_id === current.flag_id);
    setSelected(list[idx + 1]?.flag_id ?? null);
    flags.reload(); stats.reload();
  };

  return (
    <>
      <CaseHeader title="Review queue" case={stats.data?.case} />
      <p className="muted" style={{ margin: 0 }}>
        The system only flags. You decide: confirm, escalate to a supervisor, or dismiss as a false positive.
      </p>

      <div className="header" style={{ gap: 10 }}>
        <div className="segmented" role="group" aria-label="Status">
          {STATUSES.map((s) => (
            <button key={s} className={status === s ? "on" : ""} onClick={() => { setStatus(s); setSelected(null); }}>{s}</button>
          ))}
        </div>
        <select value={severity} onChange={(e) => setSeverity(e.target.value)} style={{ width: 160 }} aria-label="Severity">
          <option value="">All severities</option>
          {["Critical", "High", "Medium"].map((s) => <option key={s}>{s}</option>)}
        </select>
        <select value={category} onChange={(e) => setCategory(e.target.value)} style={{ width: 220 }} aria-label="Category">
          <option value="">All categories</option>
          {Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <span className="muted">{list.length} item(s)</span>
      </div>

      <div className="row">
        <section className="panel flush col-1" aria-label="Queue" style={{ maxHeight: "75vh", overflowY: "auto" }}>
          <Loading state={flags}>
            {list.length === 0 && <Empty>Nothing here. Change the filters, or run Analyse / Correlate on the Overview.</Empty>}
            {list.map((f) => (
              <button key={f.flag_id} className={`list-item${current?.flag_id === f.flag_id ? " on" : ""}`}
                onClick={() => setSelected(f.flag_id)}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                  <span style={{ display: "flex", gap: 6, alignItems: "center" }}><Pill value={f.severity} /><Platform name={f.post.platform} /></span>
                  <span className="mono muted">{f.risk_score}</span>
                </div>
                <div style={{ marginTop: 8, lineHeight: 1.4 }}>{short(f.post.title || f.post.text, 110)}</div>
                <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
                  #{f.flag_id} · {f.categories.map((c) => CATEGORY_LABELS[c] || c).join(", ")}
                </div>
              </button>
            ))}
          </Loading>
        </section>

        <section className="col-2 stack" aria-label="Selected item">
          {!current ? <div className="panel"><Empty>Select an item from the queue.</Empty></div> : (
            <>
              <div className="panel stack">
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
                  <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <Pill value={current.severity} /><Pill value={current.status} kind="status" />
                    <span className="mono muted">flag #{current.flag_id}</span>
                  </span>
                  <span className="muted">Risk score <b style={{ color: "var(--text)", fontSize: 18 }}>{current.risk_score}</b> / 100</span>
                </div>
                <div className="muted" style={{ display: "flex", flexWrap: "wrap", gap: 12, fontSize: 13 }}>
                  <Platform name={current.post.platform} />
                  <span>posted {fmtTime(current.post.published_at)}</span>
                  <span className="mono">author {current.post.author_hash}</span>
                  {current.post.source_type === "manual" && <span className="chip">manual intake</span>}
                </div>
                <div className="quote">{current.post.title && <b>{current.post.title}{"\n"}</b>}{current.post.text}</div>
                <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
                  {current.post.url && <a href={current.post.url} target="_blank" rel="noopener noreferrer">Open original post ↗</a>}
                  {current.post.has_file && (
                    <a href={api.evidenceFileUrl(cn, current.post.id, examiner)} target="_blank" rel="noopener noreferrer">
                      View attached file (access is logged) ↗</a>)}
                </div>
                <div className="chips">{current.categories.map((c) => <Category key={c} name={c} />)}</div>
                <div>
                  <h3>Why it was flagged</h3>
                  <ul className="reasons">{current.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
                </div>
                {current.factcheck && (
                  <div className="banner info">
                    <b>Fact-check match:</b> “{short(current.factcheck.claim, 220)}” — rated <b>{current.factcheck.rating}</b> by{" "}
                    {current.factcheck.publisher}. <a href={current.factcheck.url} target="_blank" rel="noopener noreferrer">Read the fact-check ↗</a>
                  </div>
                )}
              </div>

              <div className="panel stack">
                <h2>Analyst decision</h2>
                {current.status !== "pending" && (
                  <div className="banner info">Already {current.status} by {current.reviewer}{current.review_note ? `: “${current.review_note}”` : ""}.
                    A new decision replaces it and is logged.</div>
                )}
                <label className="field">Review note (saved to the custody log)
                  <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)}
                    placeholder="e.g. Confirmed rumour; matches PIB fact-check. Escalate to cyber cell in-charge." />
                </label>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                  <ActionButton className="danger" onRun={decide("confirmed")} disabled={sealed}>Confirm risk</ActionButton>
                  <ActionButton className="warn" onRun={decide("escalated")} disabled={sealed}>Escalate to supervisor</ActionButton>
                  <ActionButton onRun={decide("dismissed")} disabled={sealed}>Dismiss · false positive</ActionButton>
                </div>
                {sealed && <div className="banner ok">This case is sealed; decisions can no longer change.</div>}
              </div>
            </>
          )}
        </section>
      </div>
    </>
  );
}
