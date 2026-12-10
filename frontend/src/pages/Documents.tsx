import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth-context";
import { describe } from "../errors";
import type { DocumentRow } from "../types";

const TYPES = ["fx_policy", "fi_policy", "settlement_procedure", "trade_document"];

export default function Documents() {
  const { can } = useAuth();
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState(TYPES[0]);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.get<DocumentRow[]>("/api/v1/documents?limit=100").then(setDocs).catch((e) => setError(describe(e)));
  }, []);
  useEffect(load, [load]);

  const upload = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true); setError(""); setMsg("");
    const form = new FormData();
    form.append("file", file); form.append("title", title); form.append("doc_type", docType);
    try {
      const d = await api.upload<DocumentRow>("/api/v1/documents", form);
      setMsg(`Indexed ${d.title}: ${d.chunk_count} chunk(s)`);
      setTitle(""); setFile(null); load();
    } catch (err) { setError(describe(err)); }
    finally { setBusy(false); }
  };

  return (
    <>
      <h2>Policy documents</h2>
      {can("ops", "admin") && (
        <form className="card" onSubmit={upload}>
          <div className="row">
            <label>Title<br /><input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
            <label>Type<br /><select value={docType} onChange={(e) => setDocType(e.target.value)}>
              {TYPES.map((t) => <option key={t}>{t}</option>)}</select></label>
            <label>File (.pdf, .txt, .md)<br />
              <input type="file" accept=".pdf,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
            <button className="primary" disabled={busy || !file || title.trim().length < 3}>
              {busy ? "Indexing…" : "Upload"}</button>
          </div>
          <p className="muted">Uploading the same title and type replaces the earlier version.</p>
        </form>
      )}
      {msg && <div className="ok">{msg}</div>}
      {error && <div className="err">{error}</div>}
      <table>
        <thead><tr><th>Title</th><th>Type</th><th>Chunks</th><th>Uploaded by</th><th>Updated</th></tr></thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id}><td>{d.title}</td><td>{d.doc_type}</td><td>{d.chunk_count}</td>
              <td>{d.uploaded_by}</td><td>{new Date(d.updated_at).toLocaleString()}</td></tr>))}
          {docs.length === 0 && <tr><td colSpan={5} className="muted">No documents uploaded through the API yet.</td></tr>}
        </tbody>
      </table>
    </>
  );
}