import { NavLink, Outlet, useParams } from "react-router-dom";
import { api, fromId } from "../api.js";
import { useApp, useLoad } from "./ui.jsx";

const Icon = ({ d }) => (
  <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round">{d}</svg>
);
const ICONS = {
  cases: <><path d="M3 7h18v13H3z" /><path d="M8 7V4h8v3" /></>,
  overview: <><rect x="3" y="3" width="7" height="9" rx="1" /><rect x="14" y="3" width="7" height="5" rx="1" /><rect x="14" y="12" width="7" height="9" rx="1" /><rect x="3" y="16" width="7" height="5" rx="1" /></>,
  review: <><path d="M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6l8-4z" /><path d="M12 8v4M12 16h.01" /></>,
  narratives: <><circle cx="6" cy="6" r="3" /><circle cx="18" cy="8" r="3" /><circle cx="10" cy="18" r="3" /><path d="M8.5 7.5l6.7.4M7.4 8.7l1.6 6.6M12.6 16.6l3.8-6.2" /></>,
  evidence: <><path d="M4 4h16v16H4z" /><path d="M8 9h8M8 13h8M8 17h5" /></>,
  report: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6M9 15l2 2 4-4" /></>,
};

export function Brand() {
  return (
    <NavLink to="/" className="brand">
      <span className="brand-logo">
        <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#38BDF8" strokeWidth="2">
          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />
        </svg>
      </span>
      <span>
        <span className="brand-name">DRISHTI</span><br />
        <span className="muted" style={{ fontSize: 11 }}>Social Media Correlation</span>
      </span>
    </NavLink>
  );
}

function ExaminerBox() {
  const { examiner, setExaminer } = useApp();
  return (
    <label className="field" style={{ padding: "0 4px" }}>
      Signed in as (examiner)
      <input value={examiner} onChange={(e) => setExaminer(e.target.value)} maxLength={60} />
      <span className="muted" style={{ fontSize: 11 }}>Recorded in the custody log for every action. Real login: Phase 6.</span>
    </label>
  );
}

export function CaseLayout() {
  const { cid } = useParams();
  const cn = fromId(cid);
  const stats = useLoad(() => api.stats(cn), [cn]);
  const pending = stats.data?.flags_by_status?.pending || 0;
  const items = [
    ["overview", "Overview"], ["review", "Review queue"], ["narratives", "Narratives & coordination"],
    ["evidence", "Evidence & intake"], ["report", "Report & custody"],
  ];
  return (
    <div className="shell">
      <aside className="side">
        <Brand />
        <nav className="nav" aria-label="Case">
          <NavLink to="/" end><Icon d={ICONS.cases} />All cases</NavLink>
          {items.map(([path, label]) => (
            <NavLink key={path} to={`/case/${cid}/${path}`}>
              <Icon d={ICONS[path]} /><span>{label}</span>
              {path === "review" && pending > 0 && <span className="count">{pending}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="side-foot">
          <div className="passive"><b>Passive mode · read-only</b><br />
            <span className="muted">No posting or engagement. Public data only. Identities pseudonymised.</span></div>
          <ExaminerBox />
        </div>
      </aside>
      <main className="main">
        <Outlet context={{ cn, cid, stats }} />
      </main>
    </div>
  );
}

export function CaseHeader({ title, case: c, children }) {
  return (
    <header className="header">
      <div className="grow">
        <h1>{title}</h1>
        {c && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginTop: 6 }} className="muted">
            <span className="case-chip">{c.case_number}</span>
            <span>{c.title}</span>
            <span className={`pill ${c.status}`}>{c.status}</span>
          </div>
        )}
      </div>
      {children}
    </header>
  );
}
