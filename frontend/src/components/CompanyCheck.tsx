import { useEffect, useState } from "react";
import { api, type CompanyQuality } from "../api";
import { day } from "../format";

/** Health of a US company from its own yearly filing. Nothing is shown for funds, crypto and foreign companies. */
export default function CompanyCheck({ symbol }: { symbol: string }) {
  const [c, setC] = useState<CompanyQuality | null>(null);
  useEffect(() => {
    let cancelled = false;
    setC(null);
    api
      .quality(symbol)
      .then((r) => !cancelled && setC(r.company))
      .catch(() => {}); // extra information only
    return () => {
      cancelled = true;
    };
  }, [symbol]);
  if (!c) return null;
  return (
    <section className="card company-card" aria-label="Company check">
      <div className="card-title">
        <h2>Company check · {symbol}</h2>
        {c.known > 0 && (
          <span className="chip" data-testid="company-score">
            {c.passed} of {c.known} passed
          </span>
        )}
      </div>
      <dl className="company-numbers">
        {c.return_on_capital_pct !== null && (
          <div>
            <dt>Profit on the money invested in it</dt>
            <dd>
              <b>{c.return_on_capital_pct}%</b> <small className="muted">half of US companies: above 12%</small>
            </dd>
          </div>
        )}
        {c.debt_pct !== null && (
          <div>
            <dt>Long-term debt, share of what it owns</dt>
            <dd>
              <b>{c.debt_pct}%</b> <small className="muted">a quarter of US companies: above 30%</small>
            </dd>
          </div>
        )}
        {(c.price_to_profit !== null || c.loss) && (
          <div>
            <dt>Price against a year of profit</dt>
            <dd>
              <b>{c.loss ? "makes a loss" : `${c.price_to_profit} times`}</b>{" "}
              <small className="muted">half of US companies: above 31 times</small>
            </dd>
          </div>
        )}
      </dl>
      {c.known > 0 ? (
        <details>
          <summary>The {c.known} checks</summary>
          <ul className="regime-checks small">
            {c.checks.map((x) => (
              <li key={x.text} className={x.ok ? "ok" : "bad"}>
                {x.text}
              </li>
            ))}
          </ul>
        </details>
      ) : (
        <p className="small">It reports its balance sheet like a bank or an insurer. The health checks don't fit those.</p>
      )}
      <p className="muted small">
        Background, not a signal: in our test, companies with a high score did not clearly do better. From the company's own
        filing for the year to {day(c.year_end)}, {c.year_end.slice(0, 4)}.
      </p>
    </section>
  );
}
