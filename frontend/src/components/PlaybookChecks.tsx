import { useEffect, useState } from "react";
import { api, type Check } from "../api";

interface Props {
  symbol: string;
  refreshKey: number | undefined;
}

export default function PlaybookChecks({ symbol, refreshKey }: Props) {
  const [checks, setChecks] = useState<Check[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setChecks(null);
    api
      .checks(symbol)
      .then((res) => {
        if (cancelled) return;
        setChecks(res.checks);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, refreshKey]);

  const passed = checks?.filter((c) => c.ok).length ?? 0;
  return (
    <section className="section" aria-label="Playbook checks" data-tour="checks">
      <h3>
        Playbook checks {checks && <span className="num">({passed}/{checks.length} passed)</span>}
      </h3>
      {error && <p className="error">{error}</p>}
      {!checks && !error && <p className="muted">Loading…</p>}
      {checks && (
        <ul className="checks">
          {checks.map((c) => (
            <li key={c.rule} className={c.ok ? "ok" : "fail"}>
              <span className="mark" aria-label={c.ok ? "passed" : "failed"}>
                {c.ok ? "✓" : "✗"}
              </span>
              <span>
                <strong>{c.rule}</strong>
                <small className="num">{c.detail}</small>
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="muted small">
        All gates must pass, then the pullback must touch a value area (EMA20/EMA50/VWAP/swing level) and the risk engine
        must approve R:R and size.
      </p>
    </section>
  );
}
