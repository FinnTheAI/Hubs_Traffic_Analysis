import { type FormEvent, useState } from "react";

import { api } from "./api";

export default function LoginPage({ onLoggedIn }: { onLoggedIn: () => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.login(username, password);
      onLoggedIn();
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="login-page">
      <form className="login-card" onSubmit={submit}>
        <span className="brand-mark">枢</span>
        <span className="eyebrow">INTERNAL RESEARCH SYSTEM</span>
        <h1>枢纽路况研究台</h1>
        <p>仅限课题组内部使用</p>
        <label>
          用户名
          <input value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" />
        </label>
        <label>
          密码
          <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" />
        </label>
        <button disabled={busy || !username || !password}>{busy ? "登录中…" : "登录"}</button>
        {error && <div className="global-error">{error}</div>}
      </form>
    </main>
  );
}
