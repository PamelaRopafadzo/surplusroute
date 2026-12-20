import { useState } from "react";
import { api } from "../api.js";

// Same look as FoodLoop: soft green gradient, logo on top, one white card.

const ROLES = [
  { value: "manager", icon: "🏪", label: "Store manager", hint: "Publish surplus offers" },
  { value: "staff", icon: "🧺", label: "Store staff", hint: "Log stock and sales" },
  { value: "charity_coordinator", icon: "🤝", label: "Charity", hint: "Claim food nearby" },
];

export default function Login({ onSignedIn }) {
  const [mode, setMode] = useState("login");
  const switchTo = (next) => () => setMode(next);

  return (
    <div className="auth-page">
      <div className={mode === "login" ? "auth-box" : "auth-box wide"}>
        <div className="auth-brand">
          <div className="auth-logo">🌱</div>
          <h1>SurplusRoute</h1>
          <p>Real-time food surplus, matched and collected.</p>
        </div>
        {mode === "login"
          ? <SignInForm onSignedIn={onSignedIn} />
          : <RegisterForm onSignedIn={onSignedIn} />}
        <p className="auth-switch">
          {mode === "login" ? (
            <>New to SurplusRoute? <button className="link" onClick={switchTo("register")}>Create an account</button></>
          ) : (
            <>Already have an account? <button className="link" onClick={switchTo("login")}>Sign in</button></>
          )}
        </p>
      </div>
    </div>
  );
}

async function signIn(email, password) {
  const { access_token } = await api("/auth/login", { method: "POST", body: { email, password } });
  return access_token;
}

function Field({ label, hint, children }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

function SignInForm({ onSignedIn }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      onSignedIn(await signIn(email, password));
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <form className="card auth-card" onSubmit={submit}>
      <h2>Sign in</h2>
      <Field label="Email">
        <input className="input" type="email" placeholder="you@example.com" autoFocus required
          value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Field label="Password">
        <input className="input" type="password" placeholder="••••••••" required
          value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      {error && <p className="alert">{error}</p>}
      <button className="btn-primary full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
    </form>
  );
}

function RegisterForm({ onSignedIn }) {
  const [form, setForm] = useState({
    role: "manager", full_name: "", organisation_name: "", email: "", password: "", confirm: "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const isCharity = form.role === "charity_coordinator";

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (form.password !== form.confirm) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const { confirm, ...body } = form;
      await api("/auth/register", {
        method: "POST",
        body: { ...body, organisation_type: isCharity ? "charity" : "store" },
      });
      onSignedIn(await signIn(form.email, form.password));
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <form className="card auth-card" onSubmit={submit}>
      <h2>Create an account</h2>

      <span className="field-label">I am a…</span>
      <div className="role-picker" role="radiogroup">
        {ROLES.map((r) => (
          <button type="button" key={r.value} role="radio" aria-checked={form.role === r.value}
            className={form.role === r.value ? "role-tile selected" : "role-tile"}
            onClick={() => setForm({ ...form, role: r.value })}>
            <span className="role-icon">{r.icon}</span>
            <span className="role-name">{r.label}</span>
            <span className="role-hint">{r.hint}</span>
          </button>
        ))}
      </div>

      <div className="grid-2">
        <Field label="Full name">
          <input className="input" placeholder="Anna Kowalska" required
            value={form.full_name} onChange={set("full_name")} />
        </Field>
        <Field label={isCharity ? "Charity name" : "Store name"}>
          <input className="input" placeholder={isCharity ? "Warsaw Food Bank" : "MK Café Mokotów"} required
            value={form.organisation_name} onChange={set("organisation_name")} />
        </Field>
      </div>
      <Field label="Email">
        <input className="input" type="email" placeholder="you@example.com" required
          value={form.email} onChange={set("email")} />
      </Field>
      <div className="grid-2">
        <Field label="Password" hint="At least 8 characters">
          <input className="input" type="password" placeholder="••••••••" minLength={8} required
            value={form.password} onChange={set("password")} />
        </Field>
        <Field label="Confirm password">
          <input className="input" type="password" placeholder="••••••••" minLength={8} required
            value={form.confirm} onChange={set("confirm")} />
        </Field>
      </div>
      {error && <p className="alert">{error}</p>}
      <button className="btn-primary full" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
    </form>
  );
}
