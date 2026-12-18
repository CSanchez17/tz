import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type AutoscaleInfo,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type SignalRecord, type Strategies, type Timeframe } from "../api";
import { price, toLocalChartTime } from "../format";

interface Props {
  symbol: string;
  name?: string;
  record: SignalRecord | null;
}

const EMAS = [
  { key: "ema20", name: "EMA 20", color: "#f59e0b" },
  { key: "ema200", name: "EMA 200", color: "#a78bfa" },
] as const;

// One rule's arrows at a time: all four together hide the candles.
const RULES = [
  { id: "trend_sma200", label: "Trend" },
  { id: "tsmom_12m", label: "Momentum" },
  { id: "donchian_55_20", label: "Breakout" },
  { id: "rsi2_meanrev", label: "RSI2" },
] as const;

interface Level {
  name: string;
  price: number;
  color: string;
  dashed?: boolean;
}

function levelsOf(record: SignalRecord | null, info: Strategies | null): Level[] {
  const out: Level[] = [];
  const v = info?.verdict;
  // Daily rules: the closes that would change "What to do now".
  if (v?.next_buy) out.push({ name: "Buy signal above", price: v.next_buy.price, color: "#22c55e", dashed: true });
  if (v?.next_sell) out.push({ name: "Sell signal below", price: v.next_sell.price, color: "#ef4444", dashed: true });
  const s = record?.signal;
  if (s && ["LONG", "SHORT", "VETOED"].includes(record.status)) {
    out.push(
      { name: "Entry zone top", price: s.entry_zone[1], color: "#3b82f6", dashed: true },
      { name: "Entry zone bottom", price: s.entry_zone[0], color: "#3b82f6", dashed: true },
      { name: "Stop loss", price: s.stop_loss, color: "#f97316" },
      { name: "Target 1", price: s.take_profit_1, color: "#4ade80" },
      { name: "Target 2", price: s.take_profit_2, color: "#16a34a" },
    );
  }
  return out;
}

export default function TradingChart({ symbol, name, record }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candles = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volume = useRef<ISeriesApi<"Histogram"> | null>(null);
  const emaSeries = useRef<ISeriesApi<"Line">[]>([]);
  const markers = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  // Daily by default: the buy/sell rules and "What to do now" are decided on daily closes.
  const [timeframe, setTimeframe] = useState<Timeframe>("1d");
  const [info, setInfo] = useState<Strategies | null>(null);
  const [rule, setRule] = useState<string>(RULES[0].id);
  const lines = useRef<IPriceLine[]>([]);
  const [loaded, setLoaded] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const c = createChart(container.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#0f1623" }, textColor: "#8b97ab", fontSize: 12 },
      grid: { vertLines: { color: "#172033" }, horzLines: { color: "#172033" } },
      rightPriceScale: { borderColor: "#1f2a3c", scaleMargins: { top: 0.08, bottom: 0.22 } },
      timeScale: { timeVisible: true, borderColor: "#1f2a3c", rightOffset: 8 },
      crosshair: { mode: 0 },
    });
    candles.current = c.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#ef4444",
      wickUpColor: "#22c55e",
      wickDownColor: "#ef4444",
      borderVisible: false,
    });
    volume.current = c.addSeries(HistogramSeries, {
      priceScaleId: "",
      color: "#26324a",
      priceFormat: { type: "volume" },
      lastValueVisible: false,
      priceLineVisible: false,
    });
    emaSeries.current = EMAS.map((e) =>
      c.addSeries(LineSeries, {
        color: e.color,
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
      }),
    );
    markers.current = createSeriesMarkers(candles.current, []);
    volume.current.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    chart.current = c;
    return () => c.remove();
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoaded(0);
    setError(null);
    // Clear the previous symbol right away so its candles are never shown under the new title.
    candles.current?.setData([]);
    volume.current?.setData([]);
    emaSeries.current.forEach((s) => s?.setData([]));
    api
      .candles(symbol, timeframe)
      .then((data) => {
        if (cancelled || !candles.current || !volume.current) return;
        const local = (t: number) => toLocalChartTime(t) as UTCTimestamp;
        candles.current.setData(data.map((d) => ({ ...d, time: local(d.time) })));
        volume.current.setData(data.map((d) => ({ time: local(d.time), value: d.volume })));
        EMAS.forEach((e, i) =>
          emaSeries.current[i]?.setData(
            data.flatMap((d) => (d[e.key] == null ? [] : [{ time: local(d.time), value: d[e.key] as number }])),
          ),
        );
        // Show the most recent ~120 bars; older ones stay reachable by scrolling.
        chart.current?.timeScale().setVisibleLogicalRange({ from: Math.max(0, data.length - 120), to: data.length + 8 });
        setLoaded(data.length);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, record?.id, timeframe]);

  useEffect(() => {
    let cancelled = false;
    setInfo(null);
    api
      .strategies(symbol)
      .then((d) => !cancelled && setInfo(d))
      .catch(() => undefined); // the chart works without the rule overlay
    return () => {
      cancelled = true;
    };
  }, [symbol, record?.id]);

  // Arrows where a daily rule bought or sold; daily bars only, hourly bars would not line up.
  const events = useMemo(
    () => (timeframe === "1d" && loaded > 0 ? (info?.events ?? []).filter((e) => e.strategy === rule) : []),
    [timeframe, loaded, info, rule],
  );
  useEffect(() => {
    markers.current?.setMarkers(
      events.map((e) => ({
        time: toLocalChartTime(e.time) as UTCTimestamp,
        position: e.side === "BUY" ? ("belowBar" as const) : ("aboveBar" as const),
        color: e.side === "BUY" ? "#22c55e" : "#ef4444",
        shape: e.side === "BUY" ? ("arrowUp" as const) : ("arrowDown" as const),
        text: e.side === "BUY" ? "Buy" : "Sell",
      })),
    );
  }, [events]);

  const levels = levelsOf(record, info);
  useEffect(() => {
    const series = candles.current;
    if (!series) return;
    lines.current.forEach((l) => series.removePriceLine(l));
    // Keep entry, stop and targets inside the visible price range.
    const prices = levels.map((l) => l.price);
    series.applyOptions({
      autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
        const res = original();
        if (!res?.priceRange || prices.length === 0) return res;
        return {
          ...res,
          priceRange: {
            minValue: Math.min(res.priceRange.minValue, ...prices),
            maxValue: Math.max(res.priceRange.maxValue, ...prices),
          },
        };
      },
    });
    lines.current = levels.map((l) =>
      series.createPriceLine({
        price: l.price,
        color: l.color,
        lineWidth: 2,
        lineStyle: l.dashed ? LineStyle.Dashed : LineStyle.Solid,
        axisLabelVisible: true,
        title: l.name,
      }),
    );
  }, [record?.id, record?.status, info]); // levels derive from record and info

  const last = record?.signal;
  return (
    <div className="card chart-card grow" data-tour="chart">
      <div className="card-title">
        <div className="title-group">
          <h2>
            {symbol}
            {name && name !== symbol && <span className="chart-name"> · {name}</span>}
          </h2>
          <div className="tabs small" role="group" aria-label="Timeframe">
            {(["1h", "1d"] as const).map((tf) => (
              <button
                key={tf}
                className={tf === timeframe ? "active" : ""}
                aria-pressed={tf === timeframe}
                onClick={() => setTimeframe(tf)}
              >
                {tf}
              </button>
            ))}
          </div>
        </div>
        {last && <span className="muted num">{last.action} setup · R:R {record?.risk?.reward_risk ?? "–"}</span>}
        {timeframe === "1h" && <span className="muted chart-hint">Buy/sell arrows show on the 1d chart</span>}
      </div>
      <div className="chart-wrap">
        <div ref={container} className="chart" data-testid="chart" data-candles={loaded} />
        {loaded === 0 && (
          <div className={`chart-overlay ${error ? "error" : ""}`} role="status">
            {error ? `Could not load ${symbol}: ${error}` : `Loading ${symbol} ${timeframe} chart…`}
          </div>
        )}
      </div>
      <ul className="legend num" aria-label="Chart levels">
        {timeframe === "1d" && (
          <>
            <li className="rule-picker">
              <div className="tabs small" role="group" aria-label="Arrows for rule">
                {RULES.map((r) => (
                  <button key={r.id} className={r.id === rule ? "active" : ""} aria-pressed={r.id === rule} onClick={() => setRule(r.id)}>
                    {r.label}
                  </button>
                ))}
              </div>
            </li>
            <li data-testid="marker-legend">
              <span className="up">▲ Buy</span> / <span className="down">▼ Sell</span> signal at the day's close
              {info && ` (${events.length} on this chart)`}
            </li>
          </>
        )}
        {levels.map((l) => (
          <li key={l.name}>
            <i style={{ background: l.color }} />
            {l.name}: <strong>{price(l.price)}</strong>
          </li>
        ))}
        {EMAS.map((e) => (
          <li key={e.key}>
            <i style={{ background: e.color }} />
            {e.name}
          </li>
        ))}
      </ul>
    </div>
  );
}
