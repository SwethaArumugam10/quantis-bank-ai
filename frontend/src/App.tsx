import { Link, Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth-context";
import Approvals from "./pages/Approvals";
import Ask from "./pages/Ask";
import Documents from "./pages/Documents";
import Exceptions from "./pages/Exceptions";
import Login from "./pages/Login";
import TradeDetail from "./pages/TradeDetail";
import Trades from "./pages/Trades";

export default function App() {
  const { user, loading, logout, can } = useAuth();
  if (loading) return <p className="pad">Loading…</p>;
  if (!user) return <Login />;

  return (
    <>
      <header className="nav">
        <strong>Quantis Bank</strong>
        <Link to="/trades">Trades</Link>
        {can("approver", "ops", "admin") && <Link to="/approvals">Approvals</Link>}
        {can("ops", "admin") && <Link to="/exceptions">Exceptions</Link>}
        <Link to="/documents">Documents</Link>
        <Link to="/ask">Ask</Link>
        <span className="spacer" />
        <span>{user.full_name} ({user.role})</span>
        <button onClick={logout}>Log out</button>
      </header>
      <main className="pad">
        <Routes>
          <Route path="/trades" element={<Trades />} />
          <Route path="/trades/:id" element={<TradeDetail />} />
          <Route path="/approvals" element={<Approvals />} />
          <Route path="/exceptions" element={<Exceptions />} />
          <Route path="/documents" element={<Documents />} />
          <Route path="/ask" element={<Ask />} />
          <Route path="*" element={<Navigate to="/trades" replace />} />
        </Routes>
      </main>
    </>
  );
}