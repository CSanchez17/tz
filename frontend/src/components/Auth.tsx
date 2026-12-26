import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { auth, SIGNED_OUT_EVENT, type Account } from "../api";
import { LegalLinks } from "./Legal";

type Mode = "signin" | "register" | "forgot" | "reset";

const MIN_PASSWORD = 12;

/** Shows the app when no sign-in is needed (AUTH_MODE=off) or the user is signed in; otherwise the sign-in page. */
export default function AuthGate({ children }: { children: (account: Account, signOut: () => void) => ReactNode }) {
  const [account, setAccount] = useState<Account | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    auth
      .me()
      .then(setAccount)
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    load();
    const onSignedOut = () => setAccount(null);
    window.addEventListener(SIGNED_OUT_EVENT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT_EVENT, onSignedOut);
  }, [load]);

  const signOut = useCallback(() => {
    auth
      .logout()
      .catch(() => undefined)
      .finally(() => setAccount(null));
  }, []);

  if (error) return <div className="error" role="alert">{error}</div>;
  if (account === undefined) return null;
  if (account === null) return <AuthPage onSignedIn={load} />;
  return <>{children(account, signOut)}</>;
}

function AuthPage({ onSignedIn }: { onSignedIn: () => void }) {
  const params = new URLSearchParams(location.search);
  const [resetToken] = useState(params.get("reset"));
  const [mode, setMode] = useState<Mode>(resetToken ? "reset" : "signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [terms, setTerms] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Links from emails: /?verify=<token> confirms at once, /?reset=<token> opens the new-password form.
  useEffect(() => {
    const verifyToken = params.get("verify");
    if (verifyToken || resetToken) history.replaceState(null, "", "/");
    if (verifyToken) {
      auth
        .verify(verifyToken)
        .then(setNotice)
        .catch((e: Error) => setError(e.message));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const go = (next: Mode) => {
    setMode(next);
    setError(null);
    setNotice(null);
    setPassword("");
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if ((mode === "register" || mode === "reset") && password.length < MIN_PASSWORD) {
      setError(`The password needs at least ${MIN_PASSWORD} characters.`);
      return;
    }
    setBusy(true);
    try {
      if (mode === "signin") {
        await auth.login(email, password);
        onSignedIn();
        return;
      }
      if (mode === "register") setNotice(await auth.register(email, password, terms));
      if (mode === "forgot") setNotice(await auth.resetRequest(email));
      if (mode === "reset") {
        setNotice(await auth.reset(resetToken ?? "", password));
        setMode("signin");
        setPassword("");
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const title = { signin: "Sign in", register: "Create account", forgot: "Reset password", reset: "New password" }[mode];

  return (
    <div className="auth-page">
      <form className="card auth-card" onSubmit={submit}>
        <div className="brand">
          Trader<span>z</span>
        </div>
        <h1>{title}</h1>
        {notice && (
          <p className="auth-notice" role="status">
            {notice}
          </p>
        )}
        {error && (
          <p className="auth-error" role="alert">
            {error}
          </p>
        )}
        {mode !== "reset" && (
          <label>
            Email
            <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
        )}
        {mode !== "forgot" && (
          <label>
            {mode === "reset" ? "New password" : "Password"}
            <input
              aria-label={mode === "reset" ? "New password" : "Password"}
              type="password"
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {mode !== "signin" && <span className="muted">At least {MIN_PASSWORD} characters</span>}
          </label>
        )}
        {mode === "register" && (
          <label className="auth-check">
            <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
            <span>
              I accept the <a href="/legal/terms" target="_blank">terms of use</a> and the{" "}
              <a href="/legal/privacy" target="_blank">privacy policy</a> and have read the{" "}
              <a href="/legal/risk" target="_blank">risk notice</a>
            </span>
          </label>
        )}
        <button className="primary" type="submit" disabled={busy}>
          {{ signin: "Sign in", register: "Create account", forgot: "Send reset link", reset: "Save password" }[mode]}
        </button>
        <div className="auth-links">
          {mode === "signin" ? (
            <>
              <button type="button" className="link" onClick={() => go("register")}>
                Create an account
              </button>
              <button type="button" className="link" onClick={() => go("forgot")}>
                Forgot password?
              </button>
            </>
          ) : (
            <button type="button" className="link" onClick={() => go("signin")}>
              Back to sign in
            </button>
          )}
        </div>
        <p className="muted auth-foot">
          Research software, not investment advice. You can lose money. <a href="/legal/risk">Risk notice</a>
        </p>
      </form>
      <LegalLinks />
    </div>
  );
}
