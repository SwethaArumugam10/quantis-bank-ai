import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import { describe } from "../errors";
import type { AskResponse } from "../types";

export default function Ask() {
  const [question, setQuestion] = useState("");
  const [res, setRes] = useState<AskResponse | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(""); setRes(null);
    try { setRes(await api.post<AskResponse>("/api/v1/rag/ask", { question })); }
    catch (err) { setError(describe(err)); }
    finally { setBusy(false); }
  };

  return (
    <>
      <h2>Ask the policies</h2>
      <form className="card" onSubmit={submit}>
        <div className="row">
          <input style={{ flex: 1, minWidth: 300 }} placeholder="e.g. What is the settlement cycle for USD/CAD?"
            value={question} onChange={(e) => setQuestion(e.target.value)} />
          <button className="primary" disabled={busy || question.trim().length < 3}>{busy ? "Thinking…" : "Ask"}</button>
        </div>
      </form>
      {error && <div className="err">{error}</div>}
      {res && (
        <div className="card">
          {res.grounded ? <p>{res.answer}</p> : <div className="err">{res.answer}</div>}
          {res.citations.map((c) => (
            <details key={c.n}>
              <summary>[{c.n}] {c.title} (chunk {c.chunk_index}, score {c.score.toFixed(2)})</summary>
              <p className="muted">{c.snippet}</p>
            </details>
          ))}
        </div>
      )}
    </>
  );
}