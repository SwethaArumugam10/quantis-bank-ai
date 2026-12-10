import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { describe } from "../errors";
import type { ExceptionTicket } from "../types";

export default function Exceptions() {
  const [status, setStatus] = useState("OPEN");
  const [items, setItems] = useState<ExceptionTicket[]>([]);
  const [note, setNote] = useState<Record<string, string>>({});
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.get<ExceptionTicket[]>(`/api/v1/exceptions?status=${status}&limit=50`)
      .then(setItems).catch((e) => setError(describe(e)));
  }, [status]);
  useEffect(load, [load]);

  const resolve = async (id: string, action: "RETRY" | "CANCEL") => {
    setError("");
    try {
      await api.post(`/api/v1/exceptions/${id}/resolve`, { action, note: note[id] ?? "" });
      load();
    } catch (e) { setError(describe(e)); }
  };

  return (
    <>
      <h2>Exception queue</h2>
      <div className="row" style={{ marginBottom: 8 }}>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option>OPEN</option><option>RESOLVED</option></select>
        <button onClick={load}>Refresh</button>
      </div>
      {error && <div className="err">{error}</div>}
      {items.length === 0 && <p className="muted">No {status.toLowerCase()} exceptions.</p>}
      {items.map((x) => (
        <div className="card" key={x.id}>
          <b>{x.category}</b> <span className={`badge ${x.severity === "HIGH" ? "EXCEPTION" : ""}`}>{x.severity}</span>{" "}
          <span className="muted">stage: {x.stage} · <Link to={`/trades/${x.trade_id}`}>open trade</Link></span>
          <p>{x.detail}</p>
          <p><b>Suggested action:</b> {x.suggested_action}</p>
          {x.explanation && <p className="muted">{x.explanation}</p>}
          {x.status === "OPEN" ? (
            <p className="row">
              <input placeholder="resolution note (min 3 chars)" value={note[x.id] ?? ""}
                onChange={(e) => setNote({ ...note, [x.id]: e.target.value })} />
              {x.stage !== "settlement" && <button onClick={() => resolve(x.id, "RETRY")}>Retry</button>}
              <button onClick={() => resolve(x.id, "CANCEL")}>Cancel trade</button>
            </p>
          ) : (
            <div className="muted">Resolved by {x.resolved_by} ({x.resolution_action}): {x.resolution_note}</div>
          )}
        </div>
      ))}
    </>
  );
}