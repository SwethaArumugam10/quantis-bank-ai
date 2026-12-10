import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { describe } from "../errors";
import type { Approval, Trade } from "../types";

export default function Approvals() {
  const [items, setItems] = useState<{ a: Approval; t: Trade | null }[]>([]);
  const [comment, setComment] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try {
      const approvals = await api.get<Approval[]>("/api/v1/approvals?status=PENDING");
      const rows = await Promise.all(approvals.map(async (a) => ({
        a, t: await api.get<Trade>(`/api/v1/trades/${a.trade_id}`).catch(() => null),
      })));
      setItems(rows);
    } catch (e) { setError(describe(e)); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const decide = async (tradeId: string, decision: "APPROVE" | "REJECT") => {
    setError(""); setMsg("");
    try {
      await api.post(`/api/v1/trades/${tradeId}/decision`, { decision, comment: comment[tradeId] || null });
      setMsg(`Trade ${decision === "APPROVE" ? "approved" : "rejected"}.`);
      load();
    } catch (e) { setError(describe(e)); }   // e.g. maker-checker 403 is shown as-is
  };

  return (
    <>
      <h2>Approval inbox</h2>
      {msg && <div className="ok">{msg}</div>}
      {error && <div className="err">{error}</div>}
      {items.length === 0 && <p className="muted">Nothing waiting for approval.</p>}
      {items.map(({ a, t }) => (
        <div className="card" key={a.id}>
          <div>
            <Link to={`/trades/${a.trade_id}`}>{t?.trade_ref ?? a.trade_id}</Link>{" "}
            {t && <>: {Number(t.notional).toLocaleString()} {t.currency} with {t.counterparty}</>}
          </div>
          <div className="muted">Requested by {a.requested_by} at {new Date(a.requested_at).toLocaleString()}</div>
          <p className="row">
            <input placeholder="comment (optional)" value={comment[a.trade_id] ?? ""}
              onChange={(e) => setComment({ ...comment, [a.trade_id]: e.target.value })} />
            <button className="primary" onClick={() => decide(a.trade_id, "APPROVE")}>Approve</button>
            <button onClick={() => decide(a.trade_id, "REJECT")}>Reject</button>
          </p>
        </div>
      ))}
    </>
  );
}