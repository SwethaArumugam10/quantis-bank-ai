import { Link, Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth-context";
import Login from "./pages/Login";
import Trades from "./pages/Trades";
import TradeDetail from "./pages/TradeDetail";

export default function App() {
  const { user, loading, logout } = useAuth();
  if (loading) return <p className="pad">Loading…</p>;
  if (!user) return <Login />;

  return (
    <>
      <header className="nav">
        <strong>Quantis Bank</strong>
        <Link to="/trades">Trades</Link>
        {/* Part 2 adds: Approvals, Exceptions, Documents, Ask */}
        <span className="spacer" />
        <span>{user.full_name} ({user.role})</span>
        <button onClick={logout}>Log out</button>
      </header>
      <main className="pad">
        <Routes>
          <Route path="/trades" element={<Trades />} />
          <Route path="/trades/:id" element={<TradeDetail />} />
          <Route path="*" element={<Navigate to="/trades" replace />} />
        </Routes>
      </main>
    </>
  );
}