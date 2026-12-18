import {
  CandlestickSeries,
  ColorType,
  createChart,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type AutoscaleInfo,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { api, type SignalRecord, type Timeframe } from "../api";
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

interface Level {
  name: string;
  price: number;
  color: string;
}

function levelsOf(record: SignalRecord | null): Level[] {
  const s = record?.signal;
  if (!s || !["LONG", "SHORT", "VETOED"].includes(record.status)) return [];
  return [
    { name: "Entry high", price: s.entry_zone[1], color: "#3b82f6" },
    { name: "Entry low", price: s.entry_zone[0], color: "#3b82f6" },
    { name: "Stop loss", price: s.stop_loss, color: "#ef4444" },
    { name: "TP1", price: s.take_profit_1, color: "#22c55e" },
    { name: "TP2", price: s.take_profit_2, color: "#16a34a" },
  ];
}

export default function TradingChart({ symbol, name, record }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candles = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volume = useRef<ISeriesApi<"Histogram"> | null>(null);
  const emaSeries = useRef<ISeriesApi<"Line">[]>([]);
  const [timeframe, setTimeframe] = useState<Timeframe>("1h");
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

  const levels = levelsOf(record);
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
        lineStyle: l.name.startsWith("Entry") ? LineStyle.Dashed : LineStyle.Solid,
        axisLabelVisible: true,
        title: l.name,
      }),
    );
  }, [record?.id, record?.status]); // levels derive from record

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
        {EMAS.map((e) => (
          <li key={e.key}>
            <i style={{ background: e.color }} />
            {e.name}
          </li>
        ))}
        {levels.map((l) => (
          <li key={l.name}>
            <i style={{ background: l.color }} />
            {l.name}: <strong>{price(l.price)}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}
