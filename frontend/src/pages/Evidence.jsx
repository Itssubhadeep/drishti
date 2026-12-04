import { useRef, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { CaseHeader } from "../components/Layout.jsx";
import { Empty, Loading, Platform, useApp, useLoad } from "../components/ui.jsx";
import { fmtTime, short } from "../format.js";

const PAGE = 50;

function ManualIntake({ cn, sealed, onAdded }) {
  const { examiner, notify } = useApp();
  const formRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    const fd = new FormData(formRef.current);
    fd.set("submitted_by", examiner);
    if (!fd.get("posted_at")) fd.delete("posted_at");
    const file = fd.get("file");
    if (file && !file.name) fd.delete("file");
    setBusy(true);
    try {
      const r = await api.manual(cn, fd);
      setResult(r);
      formRef.current.reset();
      notify(`Evidence item #${r.post_id} added (${r.platform}). Hashes recorded in the custody log.`);
      onAdded();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form ref={formRef} className="panel stack" onSubmit={submit} aria-label="Manual evidence intake">
      <div>
        <h2>Add evidence manually</h2>
        <p className="muted" style={{ margin: "6px 0 0", lineHeight: 1.5 }}>
          For platforms that cannot be collected automatically: an Instagram / Facebook / X link, a WhatsApp forward,
          or a screenshot from a complainant. The file type is checked, the file is stored read-only under its SHA-256 name.
        </p>
      </div>
      <div className="form-grid">
        <label className="field wide">Link to the post<input name="url" type="url" placeholder="https://www.instagram.com/p/…" /></label>
        <label className="field wide">Post text or forwarded message<textarea name="text" rows={3} /></label>
        <label className="field">Platform (leave empty to detect)<input name="platform" placeholder="instagram / whatsapp_forward" /></label>
        <label className="field">Account name, if known (stored as pseudonym)<input name="author" /></label>
        <label className="field">Posted at<input name="posted_at" type="datetime-local" /></label>
        <label className="field">Source note<input name="notes" placeholder="Complaint ref, who reported it" /></label>
        <label className="field wide">Screenshot / PDF / exported chat (.txt), max 10 MB
          <input name="file" type="file" accept=".png,.jpg,.jpeg,.webp,.pdf,.txt" /></label>
      </div>
      <div><button className="primary" disabled={busy || sealed}>{busy && <span className="spin" />}Add to case</button></div>
      {result && (
        <div className="banner ok mono">
          Item #{result.post_id} · record SHA-256 {result.record_sha256}
          {result.file_sha256 && <><br />file SHA-256 {result.file_sha256}</>}
        </div>
      )}
    </form>
  );
}

export default function Evidence() {
  const { cn, stats } = useOutletContext();
  const { examiner } = useApp();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [platform, setPlatform] = useState("");
  const [page, setPage] = useState(0);
  const posts = useLoad(() => api.posts(cn, { q: query, platform, limit: PAGE, offset: page * PAGE }), [cn, query, platform, page]);
  const platforms = Object.keys(stats.data?.posts_by_platform || {});
  const sealed = stats.data?.case?.status === "sealed";

  return (
    <>
      <CaseHeader title="Evidence & intake" case={stats.data?.case} />
      <ManualIntake cn={cn} sealed={sealed} onAdded={() => { posts.reload(); stats.reload(); }} />

      <section className="panel flush" aria-label="Collected posts">
        <div className="panel-head">
          <h2>Collected posts</h2>
          <form style={{ display: "flex", gap: 8, flexWrap: "wrap" }} onSubmit={(e) => { e.preventDefault(); setPage(0); setQuery(q); }}>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search text…" style={{ width: 220 }} aria-label="Search" />
            <select value={platform} onChange={(e) => { setPage(0); setPlatform(e.target.value); }} style={{ width: 160 }} aria-label="Source">
              <option value="">All sources</option>{platforms.map((p) => <option key={p}>{p}</option>)}
            </select>
            <button>Search</button>
          </form>
        </div>
        <Loading state={posts}>
          {posts.data?.length === 0 && <Empty>No posts match.</Empty>}
          {posts.data?.length > 0 && (
            <div className="table-wrap"><table>
              <thead><tr><th>Posted</th><th>Source</th><th>Content</th><th>Author</th><th>Evidence SHA-256</th></tr></thead>
              <tbody>{posts.data.map((p) => (
                <tr key={p.id}>
                  <td className="mono muted">{fmtTime(p.published_at)}</td>
                  <td><Platform name={p.platform} />{p.source_type === "manual" && <div className="muted" style={{ fontSize: 11, marginTop: 4 }}>manual</div>}</td>
                  <td style={{ maxWidth: 420 }}>
                    {p.url ? <a href={p.url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--text)" }}>{short(p.title || p.text, 160)}</a>
                      : short(p.title || p.text, 160)}
                    {p.evidence_file_sha256 && (
                      <div><a href={api.evidenceFileUrl(cn, p.id, examiner)} target="_blank" rel="noopener noreferrer" style={{ fontSize: 12 }}>
                        View attached file (access is logged) ↗</a></div>)}
                  </td>
                  <td className="mono">{p.author_hash}</td>
                  <td className="mono muted" title={p.content_sha256}>{p.content_sha256.slice(0, 12)}…</td>
                </tr>))}
              </tbody>
            </table></div>
          )}
        </Loading>
        <div className="panel-head" style={{ borderTop: "1px solid var(--border)", borderBottom: 0 }}>
          <span className="muted">Page {page + 1}</span>
          <span style={{ display: "flex", gap: 8 }}>
            <button className="small" disabled={page === 0} onClick={() => setPage(page - 1)}>← Previous</button>
            <button className="small" disabled={(posts.data?.length || 0) < PAGE} onClick={() => setPage(page + 1)}>Next →</button>
          </span>
        </div>
      </section>
    </>
  );
}
