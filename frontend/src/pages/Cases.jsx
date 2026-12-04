import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, toId } from "../api.js";
import { Brand } from "../components/Layout.jsx";
import { Empty, Loading, useApp, useLoad } from "../components/ui.jsx";
import { fmtTime } from "../format.js";

const today = () => new Date().toISOString().slice(0, 10);
const daysAgo = (n) => new Date(Date.now() - n * 86400000).toISOString().slice(0, 10);

export default function Cases() {
  const cases = useLoad(() => api.cases(), []);
  const { examiner, setExaminer, notify } = useApp();
  const nav = useNavigate();
  const [f, setF] = useState({
    case_number: "", title: "", reference: "", agency: "", case_type: "event_monitoring", description: "",
    investigating_officer: "", officer_id: "", keywords: "", region: "", date_from: daysAgo(30), date_to: today(),
  });
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const body = {
        ...f, examiner, public_data_declaration: agreed,
        keywords: f.keywords.split(",").map((k) => k.trim()).filter(Boolean),
        date_from: `${f.date_from}T00:00:00Z`, date_to: `${f.date_to}T23:59:59Z`,
      };
      const c = await api.createCase(body);
      notify(`Case ${c.case_number} opened and logged in the chain of custody.`);
      nav(`/case/${toId(c.case_number)}/overview`);
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh" }}>
      <header className="header" style={{ padding: "16px 32px", borderBottom: "1px solid var(--border)", background: "var(--side)" }}>
        <div className="grow"><Brand /></div>
        <label className="field" style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
          <span>Examiner</span>
          <input value={examiner} onChange={(e) => setExaminer(e.target.value)} style={{ width: 200 }} />
        </label>
      </header>

      <main className="main" style={{ maxWidth: 1320, margin: "0 auto" }}>
        <div className="row">
          <form className="col-2 stack" onSubmit={submit} aria-label="Open a new case">
            <div>
              <h1>Open a new case</h1>
              <p className="muted" style={{ margin: "6px 0 0" }}>
                Case details are recorded first and stamped on every piece of evidence collected under this case.
              </p>
            </div>

            <fieldset className="panel form-grid" style={{ margin: 0 }}>
              <legend className="muted" style={{ padding: "0 6px" }}>Case information</legend>
              <label className="field">Case number *<input required value={f.case_number} onChange={set("case_number")}
                placeholder="CC/2026/0147" pattern={"[A-Za-z0-9_\\/\\-]+"} /></label>
              <label className="field">Reference (complaint / FIR / order no.)<input value={f.reference} onChange={set("reference")} /></label>
              <label className="field wide">Case title *<input required minLength={3} value={f.title} onChange={set("title")}
                placeholder="Kanwar Yatra 2026 — misinformation and abusive content monitoring" /></label>
              <label className="field">Agency / unit<input value={f.agency} onChange={set("agency")} placeholder="District Cyber Cell" /></label>
              <label className="field">Case type
                <select value={f.case_type} onChange={set("case_type")}>
                  <option value="event_monitoring">Event monitoring</option>
                  <option value="misinformation_complaint">Misinformation complaint</option>
                  <option value="abusive_content">Abusive / hate content</option>
                  <option value="opsec_review">OPSEC review</option>
                </select>
              </label>
              <label className="field wide">Description<textarea rows={2} value={f.description} onChange={set("description")} /></label>
            </fieldset>

            <fieldset className="panel form-grid" style={{ margin: 0 }}>
              <legend className="muted" style={{ padding: "0 6px" }}>Investigator</legend>
              <label className="field">Investigating officer<input value={f.investigating_officer} onChange={set("investigating_officer")} /></label>
              <label className="field">Officer ID / badge no.<input value={f.officer_id} onChange={set("officer_id")} /></label>
              <label className="field">Examiner (you)<input value={examiner} readOnly className="muted" /></label>
            </fieldset>

            <fieldset className="panel form-grid" style={{ margin: 0 }}>
              <legend className="muted" style={{ padding: "0 6px" }}>Scope of search</legend>
              <label className="field wide">Keywords * (comma separated; spelling variants and Hindi forms are added automatically)
                <input required value={f.keywords} onChange={set("keywords")} placeholder="Kanwar Yatra" /></label>
              <label className="field">From *<input type="date" required value={f.date_from} onChange={set("date_from")} /></label>
              <label className="field">To *<input type="date" required value={f.date_to} onChange={set("date_to")} /></label>
              <label className="field">Region<input value={f.region} onChange={set("region")} placeholder="Uttar Pradesh, Uttarakhand" /></label>
            </fieldset>

            <div className="panel stack" style={{ background: "var(--ok-bg)", borderColor: "var(--ok-border)" }}>
              <label style={{ display: "flex", gap: 12, alignItems: "flex-start", lineHeight: 1.55, cursor: "pointer" }}>
                <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)}
                  style={{ width: 20, minHeight: 20, marginTop: 2 }} />
                <span>I confirm this case collects <b>public data only</b>, under a lawful request, for the period and scope above.
                  All actions are logged in the chain of custody.</span>
              </label>
              <div><button className="primary" disabled={!agreed || busy}>
                {busy && <span className="spin" />}Create case &amp; start investigation →</button></div>
            </div>
          </form>

          <aside className="col-1 panel flush" aria-label="Existing cases">
            <div className="panel-head"><h2>Open an existing case</h2></div>
            <Loading state={cases}>
              {cases.data && cases.data.length === 0 && <Empty>No cases yet. Open the first one on the left.</Empty>}
              {cases.data && cases.data.map((c) => (
                <Link key={c.id} to={`/case/${toId(c.case_number)}/overview`} className="list-item" style={{ display: "block" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <span className="mono" style={{ color: "var(--accent-2)" }}>{c.case_number}</span>
                    <span className={`pill ${c.status}`}>{c.status}</span>
                  </div>
                  <div style={{ fontWeight: 600, marginTop: 4 }}>{c.title}</div>
                  <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                    {c.keywords} · opened {fmtTime(c.opened_at)} · {c.examiner}
                  </div>
                </Link>
              ))}
            </Loading>
          </aside>
        </div>
      </main>
    </div>
  );
}
