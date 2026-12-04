import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { CATEGORY_LABELS, platformColor } from "../format.js";

/* ---------- app-wide state: who is working, and short notifications ---------- */
export const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);

export function AppProvider({ children }) {
  const [examiner, setExaminerState] = useState(() => localStorage.getItem("drishti.examiner") || "Analyst-01");
  const [toast, setToast] = useState(null);
  const setExaminer = (v) => {
    setExaminerState(v);
    try { localStorage.setItem("drishti.examiner", v); } catch { /* storage may be blocked */ }
  };
  const notify = useCallback((message, kind = "info") => setToast({ message, kind, at: Date.now() }), []);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), toast.kind === "error" ? 9000 : 5000);
    return () => clearTimeout(t);
  }, [toast]);
  return (
    <AppContext.Provider value={{ examiner, setExaminer, notify }}>
      {children}
      {toast && (
        <div className={`toast ${toast.kind}`} role="status" onClick={() => setToast(null)}>{toast.message}</div>
      )}
    </AppContext.Provider>
  );
}

/* ---------- data loading helper ---------- */
export function useLoad(fn, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setState((s) => ({ ...s, loading: true }));
    fn().then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((error) => alive && setState({ data: null, error, loading: false }));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { ...state, reload: () => setTick((t) => t + 1) };
}

/* ---------- small building blocks ---------- */
export const Pill = ({ value, kind }) => <span className={`pill ${kind ? `${kind}-${value}` : value}`}>{value}</span>;

export const Platform = ({ name }) => (
  <span className="platform" style={{ color: platformColor(name) }}>
    <span className="dot" style={{ background: platformColor(name) }} />{name}
  </span>
);

export const Category = ({ name }) => <span className="chip">{CATEGORY_LABELS[name] || name}</span>;

export function Kpi({ label, value, sub, alert }) {
  return (
    <div className={`panel kpi${alert ? " alert" : ""}`}>
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {sub && <div className="sub">{sub}</div>}
    </div>
  );
}

export function ActionButton({ onRun, children, className = "", disabled, confirm }) {
  const [busy, setBusy] = useState(false);
  const { notify } = useApp();
  const run = async () => {
    if (confirm && !window.confirm(confirm)) return;
    setBusy(true);
    try { await onRun(); } catch (e) { notify(e.message, "error"); } finally { setBusy(false); }
  };
  return (
    <button className={className} onClick={run} disabled={busy || disabled}>
      {busy && <span className="spin" aria-hidden="true" />}{children}
    </button>
  );
}

export const Empty = ({ children }) => <div className="empty">{children}</div>;

export function Loading({ state, children }) {
  if (state.loading && !state.data) return <div className="empty"><span className="spin" /> Loading…</div>;
  if (state.error) return <div className="banner bad">Could not load: {state.error.message}</div>;
  return children;
}

export function Bars({ rows, total }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <div className="stack">
      {rows.map((r) => (
        <div key={r.label}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
            <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="dot" style={{ background: r.color }} />{r.label}
            </span>
            <span className="mono muted">{r.value.toLocaleString("en-IN")}{total ? ` · ${Math.round((r.value / total) * 100)}%` : ""}</span>
          </div>
          <div className="bar-track"><div className="bar-fill" style={{ width: `${(r.value / max) * 100}%`, background: r.color }} /></div>
        </div>
      ))}
    </div>
  );
}
