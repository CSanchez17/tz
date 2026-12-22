import { useEffect, useState } from "react";
import { api, type MarketRegime as Data } from "../api";
import { price } from "../format";

const LABEL: Record<Data["regime"], string> = {
  TAILWIND: "Tailwind",
  MIXED: "Mixed",
  HEADWIND: "Headwind",
  UNKNOWN: "Unknown",
};

const pct = (n: number) => `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`;

/** The broad market right now: does it support new buys? S&P 500 trend, momentum, breadth, VIX and EUR/USD. */
export default function MarketRegime({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .regime()
      .then((d) => !cancelled && (setData(d), setError(null)))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  return (
    <section className="card wide-card" aria-label="Market regime">
      <div className="card-title">
        <h2>Market regime</h2>
        {data && (
          <span className={`badge regime-${data.regime.toLowerCase()}`} data-testid="regime">
            {LABEL[data.regime]}
          </span>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading the market regime…</p>}
      {data && (
        <>
          <p>
            <b>{data.text}</b>
          </p>
          <div className="regime-stats">
            {data.index && (
              <div>
                <span className="muted small">S&P 500</span>
                <b>{price(data.index.close)}</b>
                <span className={data.index.change_pct >= 0 ? "up" : "down"}>{pct(data.index.change_pct)}</span>
                <span className="muted small">
                  {pct(data.index.drawdown_pct)} from the 52-week high {price(data.index.high_52w)}
                </span>
              </div>
            )}
            {data.vix && (
              <div>
                <span className="muted small">VIX (fear gauge)</span>
                <b>{data.vix.value.toFixed(1)}</b>
                <span className="muted small">{data.vix.label}</span>
              </div>
            )}
            {data.eurusd && (
              <div>
                <span className="muted small">EUR/USD</span>
                <b>{data.eurusd.rate.toFixed(4)}</b>
                <span className="muted small">{pct(data.eurusd.change_1y_pct)} in a year</span>
              </div>
            )}
          </div>
          <ul className="regime-checks">
            {data.checks.map((c) => (
              <li key={c.name} className={c.ok ? "ok" : "bad"}>
                <b>{c.name}</b> {c.text}
              </li>
            ))}
          </ul>
          {data.light && (
            <p data-testid="market-light">
              <span className={`badge ${data.light.green ? "light-green" : "light-red"}`}>
                10/20-day light {data.light.green ? "green" : "red"}
              </span>{" "}
              <span className="muted small">
                For breakout trades only, not part of the regime or the advice. Green while the Nasdaq Composite closes
                above its 20-day average and the 10-day average is above it too. In our test breakouts lost less when it was
                green, but they still lost.
              </span>
            </p>
          )}
          <p className="muted small">
            Breadth compares the equal-weight S&P 500 fund (RSP) with the cap-weight one (SPY). Daily closes; rules-based
            information, not investment advice.
          </p>
        </>
      )}
    </section>
  );
}
