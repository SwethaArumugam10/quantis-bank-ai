import { useState } from "react";
import type { FormEvent } from "react";
import { useAuth } from "../auth-context";
import { describe } from "../errors";

export default function Login() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try { await login(username, password); }
    catch (err) { setError(describe(err)); }
    finally { setBusy(false); }
  };

  return (
    <form className="card" onSubmit={submit} style={{ maxWidth: 320, margin: "80px auto" }}>
      <h2>Quantis Bank</h2>
      <p><input placeholder="username" value={username} onChange={(e) => setUsername(e.target.value)} autoFocus /></p>
      <p><input placeholder="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></p>
      {error && <div className="err">{error}</div>}
      <button className="primary" disabled={busy || !username || !password}>Log in</button>
    </form>
  );
}