import { useState, type FormEvent } from "react";
import { account as accountApi, type PlanLimits } from "../api";

/** The signed-in user's own account: plan, download all data (GDPR Art. 15/20), delete the account (Art. 17). */
export default function Account({ email, limits, onDeleted }: { email: string; limits?: PlanLimits; onDeleted: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const remove = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await accountApi.remove(password);
      onDeleted();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="account-page">
      <section className="card" aria-label="Your account">
        <div className="card-title">
          <h2>Your account</h2>
          {limits && <span className="badge plan">{limits.label}</span>}
        </div>
        <p>
          Signed in as <strong>{email}</strong>.
          {limits && ` Your plan allows ${limits.symbols} symbols${limits.crypto ? ", crypto included" : ", no crypto"}.`}
        </p>
      </section>
      <section className="card" aria-label="Your data">
        <div className="card-title">
          <h2>Your data</h2>
        </div>
        <p>Everything Traderz stores about you, as one file: account, accepted terms, watchlist, positions, drawings,
          practice trades and alerts.</p>
        <a className="legal-button" href={accountApi.exportUrl} download>
          Download my data
        </a>
      </section>
      <section className="card" aria-label="Delete account">
        <div className="card-title">
          <h2>Delete account</h2>
        </div>
        <p>
          Deletes your account and everything that belongs to it. This cannot be undone. A paid plan is not cancelled by
          this: use <a href="/cancel">Verträge hier kündigen</a> first.
        </p>
        {!confirming ? (
          <button onClick={() => setConfirming(true)}>Delete account…</button>
        ) : (
          <form className="delete-form" onSubmit={remove}>
            <label>
              Enter your password to confirm
              <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password" aria-label="Password to confirm" />
            </label>
            {error && (
              <p className="auth-error" role="alert">
                {error}
              </p>
            )}
            <div className="row-actions">
              <button type="button" onClick={() => setConfirming(false)}>
                Keep my account
              </button>
              <button className="danger" type="submit" disabled={busy}>
                Delete my account for good
              </button>
            </div>
          </form>
        )}
      </section>
    </main>
  );
}
