import { useState } from "react";
import { getJSON, store } from "../api.js";

export default function Login({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const session = await getJSON(`/auth/${mode}`, { method: "POST", json: { email, password } });
      store.token = session.token;
      onLogin(session.user);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card narrow" onSubmit={submit}>
      <h2>{mode === "login" ? "Log in" : "Create an account"}</h2>
      <label className="field"><span>Email</span>
        <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label className="field"><span>Password</span>
        <input type="password" required minLength={8} maxLength={72}
               autoComplete={mode === "login" ? "current-password" : "new-password"}
               value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {mode === "register" && <p className="muted small">At least 8 characters. Passwords are stored only as bcrypt hashes.</p>}
      {error && <div className="alert">{error}</div>}
      <button className="primary" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Log in" : "Register"}</button>
      <p className="muted small">
        {mode === "login" ? "No account yet? " : "Already registered? "}
        <button type="button" className="link" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(""); }}>
          {mode === "login" ? "Register" : "Log in"}
        </button>
      </p>
    </form>
  );
}
