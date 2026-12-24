import { useEffect, useRef, useState } from "react";
import { api, type NewsSignal, type PositionRow, type Strategies, type YoungListing } from "../api";
import { day, price } from "../format";
import AdviceBar from "./AdviceBar";
import { NewsSignalBox } from "./NewsMark";
import SpokenSummary from "./SpokenSummary";
import VerdictBox from "./VerdictBox";

interface Props {
  symbol: string;
  refreshKey: number | undefined;
  currency?: string;
  holdings?: PositionRow[];
  /** Changes when the user marks a headline. */
  newsKey?: number;
}

/** A recent IPO: what its short history shows, and when each daily rule gets enough data. */
function NewListing({ y }: { y: YoungListing }) {
  const pct = (x: number) => `${x >= 0 ? "+" : ""}${x.toFixed(1)}%`;
  return (
    <div className="new-listing num" aria-label="New listing" data-testid="new-listing">
      <p>
        <b>New listing</b> since {day(y.listed)} · {y.sessions} sessions. First day: open {price(y.first_day.open)}, close{" "}
        {price(y.first_day.close)} (range {price(y.first_day.low)} – {price(y.first_day.high)}). Since the first close:{" "}
        <span className={y.change_from_first_close_pct >= 0 ? "up" : "down"}>{pct(y.change_from_first_close_pct)}</span>.
      </p>
      <p>
        Range since listing {price(y.low)} ({day(y.low_date)}) – {price(y.high)} ({day(y.high_date)})
        {y.position_pct !== null && `, now at ${Math.round(y.position_pct)}% of it`}.
        {y.ema10 !== null && ` EMA 10 ${price(y.ema10)}`}
        {y.ema20 !== null && `, EMA 20 ${price(y.ema20)}`}
        {y.extension_atr !== null && ` (close ${y.extension_atr.toFixed(1)} ATR above it)`}. Daily range (ATR){" "}
        {y.atr_pct.toFixed(1)}% of the price.
      </p>
      <p className="muted small" data-testid="rules-ready">
        Daily rules get enough history on:{" "}
        {y.rules_ready.map((r) => `${r.name.split(" (")[0]} ${r.date ? day(r.date) : `after ${r.bars} sessions`}`).join(" · ")}.
        Until then the verdict above uses the new-listing checks (first-day range, high since listing, EMA 10/20),
        which have no backtest behind them.
      </p>
    </div>
  );
}

export default function TechnicalAnalysis({ symbol, refreshKey, currency, holdings = [], newsKey }: Props) {
  const [data, setData] = useState<Strategies | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [news, setNews] = useState<NewsSignal | null>();
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    api
      .strategies(symbol)
      .then((res) => {
        if (cancelled) return;
        setData(res);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, refreshKey]);

  useEffect(() => setNews(undefined), [symbol]);
  useEffect(() => {
    let cancelled = false;
    api
      .newsSignals(symbol)
      .then((r) => !cancelled && setNews(r[symbol]))
      .catch(() => !cancelled && setNews(null));
    return () => {
      cancelled = true;
    };
  }, [symbol, refreshKey, newsKey]);

  return (
    <>
      <section className="card ta-card" aria-label="Technical analysis" data-tour="ta">
        <div className="card-title">
          <h2>
            Technical analysis · {symbol}{" "}
            {data && data.ready_count > 0 && (
              <span className="num muted">
                · {data.long_count}/{data.ready_count} long
              </span>
            )}
          </h2>
          <span className="muted small">daily, last close</span>
        </div>
        <SpokenSummary symbol={symbol} />
        {error && <p className="error">{error}</p>}
        {!data && !error && <p className="muted">Loading…</p>}
        {data && (
          <div ref={box}>
            <VerdictBox verdict={data.verdict} holdingTimes={data.holding_times} currency={currency} asOf={`${day(data.bar_ts)} close`} saved={data.stale} estimated={data.estimated_days} />
          </div>
        )}
        <NewsSignalBox signal={news} />
        {data?.vertical_rise && (
          <p className="news-note" data-testid="vertical-rise">
            <b>Vertical rise.</b> {data.vertical_rise}
          </p>
        )}
        {data?.young && <NewListing y={data.young} />}
        {holdings.map((h) => (
          <p key={h.id} className="holding num" data-testid="holding">
            You own <b>{h.quantity}</b> at {price(h.entry_price)}
            {h.pnl_pct !== null && (
              <span className={h.pnl_pct >= 0 ? "up" : "down"}>
                {" "}
                ({h.pnl_pct >= 0 ? "+" : ""}
                {h.pnl_pct.toFixed(1)}%)
              </span>
            )}
            {h.advice && `: ${h.advice}`}
            {h.plan && (
              <>
                {" "}
                <b>Exit plan:</b> {h.plan.text}
              </>
            )}
          </p>
        ))}
        {data && (
          <ul className="strategies ta-grid">
            {data.strategies.map((s) => (
              <li key={s.id} data-testid={`strategy-${s.id}`}>
                <div className="strategy-head">
                  <strong>{s.name}</strong>
                  <span className={`badge action-${s.action.toLowerCase()}`}>{s.action}</span>
                </div>
                <p className="num clamp" title={s.guidance}>
                  {s.guidance}
                </p>
                <details>
                  <summary>Rules and evidence</summary>
                  <p>
                    <b>{s.kind}.</b> {s.rules}
                  </p>
                  <p className="muted">{s.evidence}</p>
                  <a href={s.source} target="_blank" rel="noreferrer">
                    Source
                  </a>
                </details>
              </li>
            ))}
          </ul>
        )}
      </section>
      {data && (
        <AdviceBar
          symbol={symbol}
          verdict={data.verdict}
          saved={data.stale}
          estimated={data.estimated_days.length > 0}
          box={box}
        />
      )}
    </>
  );
}
