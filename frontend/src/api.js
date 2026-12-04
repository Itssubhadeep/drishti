// Thin client for the DRISHTI REST API. Every function returns parsed JSON or throws an Error
// whose message is the backend's explanation (FastAPI "detail").

// Case numbers contain "/" (CC/2026/0147). The backend route accepts slashes, so each
// segment is encoded separately and the slashes are kept.
const casePath = (cn) => "/cases/" + cn.split("/").map(encodeURIComponent).join("/");

async function request(method, path, body, isForm = false) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    if (isForm) opts.body = body;
    else {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
  }
  const res = await fetch(path, opts);
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const d = data && data.detail;
    const msg = typeof d === "string" ? d : d && d.message ? d.message : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : res.statusText;
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return data;
}

const qs = (params) => {
  const p = Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return p.length ? "?" + new URLSearchParams(p).toString() : "";
};

export const api = {
  health: () => request("GET", "/health"),
  cases: () => request("GET", "/cases"),
  createCase: (body) => request("POST", "/cases", body),
  stats: (cn) => request("GET", `${casePath(cn)}/stats`),
  search: (cn, actor) => request("POST", `${casePath(cn)}/search`, { actor }),
  analyze: (cn, actor, reanalyse = false) => request("POST", `${casePath(cn)}/analyze`, { actor, reanalyse }),
  correlate: (cn, actor) => request("POST", `${casePath(cn)}/correlate`, { actor }),
  flags: (cn, params) => request("GET", `${casePath(cn)}/flags${qs(params)}`),
  review: (cn, flagId, actor, decision, note) =>
    request("POST", `${casePath(cn)}/flags/${flagId}/review`, { actor, decision, note }),
  narratives: (cn) => request("GET", `${casePath(cn)}/narratives`),
  narrative: (cn, label) => request("GET", `${casePath(cn)}/narratives/${encodeURIComponent(label)}`),
  clusters: (cn) => request("GET", `${casePath(cn)}/clusters`),
  posts: (cn, params) => request("GET", `${casePath(cn)}/posts${qs(params)}`),
  manual: (cn, form) => request("POST", `${casePath(cn)}/manual`, form, true),
  verify: (cn) => request("GET", `${casePath(cn)}/verify`),
  custody: (cn) => request("GET", `${casePath(cn)}/custody`),
  seal: (cn, actor, allowPending) => request("POST", `${casePath(cn)}/seal${qs({ actor, allow_pending: allowPending })}`),
  importFactchecks: (cn, actor) => request("POST", "/factchecks/import", { actor, case_number: cn }),
  evidenceFileUrl: (cn, postId, actor) => `${casePath(cn)}/evidence/${postId}/file${qs({ actor })}`,
};

// Routes carry the case number as one URL-safe segment.
export const toId = (cn) => encodeURIComponent(cn);
export const fromId = (id) => decodeURIComponent(id);
