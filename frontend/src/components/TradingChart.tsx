import {
  CandlestickSeries,
  ColorType,
  createChart,
  HistogramSeries,
  LineStyle,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { api, type SignalRecord } from "../api";

interface Props {
  symbol: string;
  record: SignalRecord | null;
}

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

export default function TradingChart({ symbol, record }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candles = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volume = useRef<ISeriesApi<"Histogram"> | null>(null);
  const lines = useRef<IPriceLine[]>([]);
  const [loaded, setLoaded] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const c = createChart(container.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#0f172a" }, textColor: "#cbd5e1" },
      grid: { vertLines: { color: "#1e293b" }, horzLines: { color: "#1e293b" } },
      timeScale: { timeVisible: true },
    });
    candles.current = c.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#ef4444",
      wickUpColor: "#22c55e",
      wickDownColor: "#ef4444",
      borderVisible: false,
    });
    volume.current = c.addSeries(HistogramSeries, { priceScaleId: "", color: "#334155", priceFormat: { type: "volume" } });
    volume.current.priceScale().applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
    chart.current = c;
    return () => c.remove();
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoaded(0);
    api
      .candles(symbol)
      .then((data) => {
        if (cancelled || !candles.current || !volume.current) return;
        candles.current.setData(data.map((d) => ({ ...d, time: d.time as UTCTimestamp })));
        volume.current.setData(data.map((d) => ({ time: d.time as UTCTimestamp, value: d.volume })));
        chart.current?.timeScale().fitContent();
        setLoaded(data.length);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, record?.id]);

  const levels = levelsOf(record);
  useEffect(() => {
    const series = candles.current;
    if (!series) return;
    lines.current.forEach((l) => series.removePriceLine(l));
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

  return (
    <div className="card chart-card">
      <h2>
        {symbol} <span className="muted">1h</span>
      </h2>
      {error && <p className="error">{error}</p>}
      <div ref={container} className="chart" data-testid="chart" data-candles={loaded} />
      {levels.length > 0 && (
        <ul className="legend" aria-label="Chart levels">
          {levels.map((l) => (
            <li key={l.name} style={{ color: l.color }}>
              {l.name}: <strong>{l.price.toFixed(2)}</strong>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
