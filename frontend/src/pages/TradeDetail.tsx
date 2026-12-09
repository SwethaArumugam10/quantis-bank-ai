import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, optional } from "../api";
import { useAuth } from "../auth-context";
import { describe } from "../errors";
import type { AuditEvent, Payment, Settlement, Trade, WorkflowResult } from "../types";

export default function TradeDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const [trade, setTrade] = useState<Trade | null>(null);
  const [payment, setPayment] = useState<Payment | null>(null);
  const [settlement, setSettlement] = useState<Settlement | null>(null);
  const [audit, setAudit] = useState<AuditEvent[] | null>(null);
  const [result, setResult] = useState<WorkflowResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const fetchData = useCallback(async () => {
    const base = `/api/v1/trades/${id}`;
    const [trade, payment, settlement, audit] = await Promise.all([
      api.get<Trade>(base),
      optional(api.get<Payment>(`${base}/payment`)),
      optional(api.get<Settlement>(`${base}/settlement`)),
      optional(api.get<AuditEvent[]>(`${base}/audit`)),
    ]);
    return { trade, payment, settlement, audit };
  }, [id]);

  const applyData = useCallback(({ trade, payment, settlement, audit }: Awaited<ReturnType<typeof fetchData>>) => {
    setTrade(trade);
    setPayment(payment);
    setSettlement(settlement);
    setAudit(audit);
  }, []);

  const load = useCallback(async () => {
    try { applyData(await fetchData()); } catch (e) { setError(describe(e)); }
  }, [applyData, fetchData]);

  useEffect(() => {
    let active = true;
    fetchData().then((data) => {
      if (active) applyData(data);
    }).catch((e: unknown) => {
      if (active) setError(describe(e));
    });
    return () => { active = false; };
  }, [applyData, fetchData]);

  const act = async (fn: () => Promise<void>) => {
    setBusy(true); setError("");
    try { await fn(); await load(); } catch (e) { setError(describe(e)); } finally { setBusy(false); }
  };

  if (!trade) return error ? <div className="err">{error}</div> : <p>Loading…</p>;
  return (
    <>
      <h2>{trade.trade_ref} <span className={`badge ${trade.status}`}>{trade.status}</span></h2>
      {error && <div className="err">{error}</div>}

      <div className="card">
        <div>{trade.trade_type} with <b>{trade.counterparty}</b>: {Number(trade.notional).toLocaleString()} {trade.currency} @ {trade.price}</div>
        <div className="muted">Trade date {trade.trade_date}, settles {trade.settlement_date}, booked by {trade.created_by}</div>
        {can("ops", "admin") && (
          <p className="row">
            <button className="primary" disabled={busy}
              onClick={() => act(async () => setResult(await api.post<WorkflowResult>(`/api/v1/trades/${id}/run`)))}>
              Run workflow</button>
            <button disabled={busy}
              onClick={() => act(async () => { await api.post(`/api/v1/trades/${id}/cancel`); })}>Cancel trade</button>
          </p>
        )}
      </div>

      {result && (
        <div className="card">
          <b>Workflow outcome: {result.outcome}</b>
          {result.issues.map((i) => <div key={i.name} className="err">{i.name}: {i.detail}</div>)}
          {result.explanation && <p>{result.explanation}</p>}
          <details><summary>Events</summary><ul>{result.events.map((e, n) => <li key={n}>{e}</li>)}</ul></details>
        </div>
      )}

      <div className="card">
        <h3>Payment</h3>
        {payment ? <div>{payment.payment_ref}: {payment.status}, {Number(payment.amount).toLocaleString()} {payment.currency} to {payment.beneficiary} ({payment.beneficiary_account}), value {payment.value_date}
          {payment.reject_reason && <div className="err">{payment.reject_reason}</div>}</div>
          : <span className="muted">No payment yet.</span>}
        <h3>Settlement</h3>
        {settlement ? <div>{settlement.status}, expected {settlement.expected_date}
          {settlement.failure_reason && <div className="err">{settlement.failure_reason}</div>}</div>
          : <span className="muted">No settlement record yet.</span>}
      </div>

      {audit && (
        <div className="card">
          <h3>Audit timeline</h3>
          <table>
            <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Change</th><th>Correlation</th></tr></thead>
            <tbody>{audit.map((e) => (
              <tr key={e.id}>
                <td>{new Date(e.occurred_at).toLocaleString()}</td><td>{e.actor}</td><td>{e.action}</td>
                <td>{e.from_status ? `${e.from_status} → ` : ""}{e.to_status ?? ""}</td>
                <td className="muted">{e.correlation_id.slice(0, 8)}</td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
    </>
  );
}