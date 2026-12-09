import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth-context";
import { describe } from "../errors";
import type { Trade } from "../types";

const STATUSES = ["", "PENDING_VERIFICATION", "VERIFIED", "PENDING_APPROVAL", "APPROVED",
  "PAYMENT_VALIDATED", "SETTLED", "EXCEPTION", "REJECTED", "CANCELLED"];
const iso = (d: Date) => d.toISOString().slice(0, 10);

export default function Trades() {
  const { can } = useAuth();
  const [trades, setTrades] = useState<Trade[]>([]);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const today = new Date();
  const [form, setForm] = useState({
    trade_type: "FX_SPOT", counterparty: "Barclays", currency: "EUR",
    notional: "1000000.00", price: "1.085000",
    trade_date: iso(today), settlement_date: iso(new Date(today.getTime() + 2 * 86400000)),
  });

  const load = useCallback(() => {
    api.get<Trade[]>(`/api/v1/trades?limit=50${status ? `&status=${status}` : ""}`)
      .then(setTrades).catch((e) => setError(describe(e)));
  }, [status]);
  useEffect(load, [load]);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setError(""); setMsg("");
    try {
      const t = await api.post<Trade>("/api/v1/trades", form);
      setMsg(`Created ${t.trade_ref}`);
      load();
    } catch (err) { setError(describe(err)); }
  };

  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [k]: e.target.value });

  return (
    <>
      {can("trader", "ops", "admin") && (
        <form className="card" onSubmit={create}>
          <h3>New trade</h3>
          <div className="row">
            <label>Type<br /><select value={form.trade_type} onChange={set("trade_type")}>
              <option>FX_SPOT</option><option>FX_FORWARD</option><option>BOND</option></select></label>
            <label>Counterparty<br /><input value={form.counterparty} onChange={set("counterparty")} /></label>
            <label>Currency<br /><input size={4} value={form.currency} onChange={set("currency")} /></label>
            <label>Notional<br /><input value={form.notional} onChange={set("notional")} /></label>
            <label>Price<br /><input value={form.price} onChange={set("price")} /></label>
            <label>Trade date<br /><input type="date" value={form.trade_date} onChange={set("trade_date")} /></label>
            <label>Settlement<br /><input type="date" value={form.settlement_date} onChange={set("settlement_date")} /></label>
            <button className="primary">Create</button>
          </div>
          <p className="muted">Approved counterparties: Barclays, HSBC, JPMorgan, Deutsche Bank, BNP Paribas.</p>
        </form>
      )}
      {msg && <div className="ok">{msg}</div>}
      {error && <div className="err">{error}</div>}

      <div className="row" style={{ marginBottom: 8 }}>
        <label>Status filter <select value={status} onChange={(e) => setStatus(e.target.value)}>
          {STATUSES.map((s) => <option key={s} value={s}>{s || "All"}</option>)}</select></label>
        <button onClick={load}>Refresh</button>
      </div>
      <table>
        <thead><tr><th>Ref</th><th>Type</th><th>Counterparty</th><th>Ccy</th><th>Notional</th><th>Settles</th><th>Status</th><th>By</th></tr></thead>
        <tbody>
          {trades.map((t) => (
            <tr key={t.id}>
              <td><Link to={`/trades/${t.id}`}>{t.trade_ref}</Link></td>
              <td>{t.trade_type}</td><td>{t.counterparty}</td><td>{t.currency}</td>
              <td>{Number(t.notional).toLocaleString()}</td><td>{t.settlement_date}</td>
              <td><span className={`badge ${t.status}`}>{t.status}</span></td><td>{t.created_by}</td>
            </tr>
          ))}
          {trades.length === 0 && <tr><td colSpan={8} className="muted">No trades.</td></tr>}
        </tbody>
      </table>
    </>
  );
}