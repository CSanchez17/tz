import {
  CandlestickSeries,
  type MouseEventParams,
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type AutoscaleInfo,
  type IChartApi,
  type IPriceLine,
  type LineWidth,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type AnalysisRow, type DrawingKind, type Candle, type ChartEvent, type ChartRead, type Holding, type MarketEvent, type NewsItem, type Pattern, type PatternPeriod, type SignalRecord, type Strategies, type Timeframe } from "../api";
import { compact, days, fullDay, price, time, toLocalChartTime } from "../format";
import { DRAW_COLORS } from "../chart/drawings";
import NewsDots, { eventRoom } from "../chart/NewsDots";
import { useDrawings } from "../chart/useDrawings";
import { usePatterns } from "../chart/usePatterns";
import { lean, PATTERN_COLOR, patternLevels, patternText, savedNote } from "../chart/patterns";
import { buyVolume, VOLUME_COLORS } from "../chart/volume";
import { PERIOD, sentence, turns, type Holdings } from "../round";

interface Props {
  symbol: string;
  name?: string;
  record: SignalRecord | null;
  currency?: string; // the symbol's own quote currency
  row?: AnalysisRow; // the advice, shared with the Game page
  holdings: Holdings;
  holding: Holding; // the move the chart shows
  saved?: boolean; // the price source does not answer: these are saved bars
  reloadKey?: number; // changes when the price source is back
  newsKey?: number; // changes when the user marks a headline
  openWith?: PatternPeriod; // view to start with, and to switch to when it changes
}

type Key = keyof Candle;
interface Indicator {
  id: string;
  name: string;
  pane: "price" | "rsi" | "macd" | "volume";
  bars?: number; // candles needed before the first value exists
  lines: { key: Key; color: string; histogram?: boolean; dashed?: boolean; width?: LineWidth }[];
}

// Chart indicators the user can switch on; values come warmed up from /api/candles.
const INDICATORS: Indicator[] = [
  { id: "ema20", name: "EMA 20", pane: "price", bars: 20, lines: [{ key: "ema20", color: "#f59e0b" }] },
  { id: "ema50", name: "EMA 50", pane: "price", bars: 50, lines: [{ key: "ema50", color: "#22d3ee" }] },
  { id: "ema200", name: "EMA 200", pane: "price", bars: 200, lines: [{ key: "ema200", color: "#a78bfa", width: 3 }] },
  { id: "sma50", name: "SMA 50", pane: "price", bars: 50, lines: [{ key: "sma50", color: "#38bdf8", dashed: true }] },
  { id: "sma200", name: "SMA 200", pane: "price", bars: 200, lines: [{ key: "sma200", color: "#f472b6", dashed: true }] },
  {
    id: "bb",
    name: "Bollinger Bands (20, 2)",
    pane: "price",
    bars: 20,
    lines: [
      { key: "bb_upper", color: "#94a3b8" },
      { key: "bb_mid", color: "#94a3b8", dashed: true },
      { key: "bb_lower", color: "#94a3b8" },
    ],
  },
  { id: "volume", name: "Volume (buy/sell estimate)", pane: "volume", lines: [] },
  { id: "rsi", name: "RSI 14", pane: "rsi", lines: [{ key: "rsi14", color: "#e879f9" }] },
  {
    id: "macd",
    name: "MACD (12, 26, 9)",
    pane: "macd",
    bars: 26,
    lines: [
      { key: "macd_hist", color: "#64748b", histogram: true },
      { key: "macd", color: "#60a5fa" },
      { key: "macd_signal", color: "#f97316" },
    ],
  },
];
// What the buttons above the chart show: the candles, and how many days of them are in view. 1M and 1Y zoom the
// daily candles that are already loaded; All loads the whole history as weekly candles, only when it is opened.
interface View {
  label: PatternPeriod;
  timeframe: Timeframe;
  days?: number;
  title: string;
}
const VIEWS: View[] = [
  { label: "1h", timeframe: "1h", title: "Hourly candles" },
  { label: "1d", timeframe: "1d", title: "Daily candles" },
  { label: "1M", timeframe: "1d", days: 30, title: "The last month, daily candles" },
  { label: "1Y", timeframe: "1d", days: 365, title: "The last year, daily candles" },
  { label: "All", timeframe: "1w", title: "The whole history, weekly candles" },
];
const BARS: Record<Timeframe, number> = { "1h": 300, "1d": 400, "1w": 5000 }; // 400 days cover a year of crypto
const NO_NEWS: NewsItem[] = [];
const NO_PATTERNS: Pattern[] = [];
const DEFAULT_INDICATORS = ["ema20", "ema200", "volume"];

const stored = <T,>(key: string, fallback: T): T => {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
};

interface Point {
  time: number; // chart time (local-shifted seconds)
  price: number;
}

// One rule's arrows at a time: all four together hide the candles.
const RULES = [
  { id: "trend_sma200", label: "Trend" },
  { id: "tsmom_12m", label: "Momentum" },
  { id: "donchian_55_20", label: "Breakout" },
  { id: "rsi2_meanrev", label: "RSI2" },
  { id: "chart_read", label: "Chart reading" }, // levels, breakouts, sweeps and divergences from /api/chart-read
] as const;

// How each chart-reading event is drawn: above the bar for bearish ones, below for bullish ones.
const READ_MARK: Record<ChartEvent["kind"], { text: string; up: boolean; shape: "arrowUp" | "arrowDown" | "circle" }> = {
  breakout: { text: "Breakout", up: true, shape: "arrowUp" },
  breakdown: { text: "Breakdown", up: false, shape: "arrowDown" },
  false_breakout: { text: "False breakout", up: false, shape: "circle" },
  false_breakdown: { text: "False breakdown", up: true, shape: "circle" },
  sweep_high: { text: "Sweep", up: false, shape: "circle" },
  sweep_low: { text: "Sweep", up: true, shape: "circle" },
  bearish_divergence: { text: "Bear div", up: false, shape: "arrowDown" },
  bullish_divergence: { text: "Bull div", up: true, shape: "arrowUp" },
};

// Labels of marks on nearby days overlap. On each side of the bars, a mark within this many calendar days of the
// last labelled one keeps its arrow but drops its text; the legend explains the colours.
const LABEL_GAP_DAYS = 5;

function declutter<M extends { time: UTCTimestamp; position: "aboveBar" | "belowBar"; text: string }>(marks: M[]): M[] {
  const last: Record<string, number> = {};
  return [...marks]
    .sort((x, y) => x.time - y.time)
    .map((m) => {
      const prev = last[m.position];
      if (prev !== undefined && m.time - prev < LABEL_GAP_DAYS * 86_400) return { ...m, text: "" };
      last[m.position] = m.time;
      return m;
    });
}

// Drawing tools, in toolbar order.
const TOOLS: { kind: DrawingKind; label: string; name: string; hint: string }[] = [
  { kind: "hline", label: "H-line", name: "Horizontal line", hint: "Click or tap where the line goes" },
  { kind: "ray", label: "Ray", name: "Horizontal ray", hint: "Click or tap where the ray starts" },
  { kind: "trend", label: "Trend", name: "Trend line", hint: "Click the start, then the end (or drag)" },
  { kind: "vline", label: "V-line", name: "Vertical line", hint: "Click or tap the bar" },
];

// The day, week or hour a candle stands for.
function barDate(bar: Candle, timeframe: Timeframe): string {
  const iso = new Date(bar.time * 1000).toISOString();
  if (timeframe === "1h") return time(iso);
  return timeframe === "1w" ? `Week from ${fullDay(iso)}` : fullDay(iso);
}

interface Level {
  name: string;
  price: number;
  color: string;
  dashed?: boolean;
}

/** The closes that turn the move to buy or sell. */
function moveLevels(row: AnalysisRow | undefined, holdings: Holdings, holding: Holding): Level[] {
  const { buy, sell } = turns(row, holdings, holding);
  const out: Level[] = [];
  if (buy && !buy.due) out.push({ name: "Buy above", price: buy.price, color: "#22c55e", dashed: true });
  if (sell && !sell.due) out.push({ name: holding === "long" ? "Sell half below" : "Sell below", price: sell.price, color: "#ef4444", dashed: true });
  return out;
}

/** Rule details: the levels of single rules, of the chart reading, or of the hourly setup. */
function detailLevels(record: SignalRecord | null, info: Strategies | null, read: ChartRead | null): Level[] {
  const out: Level[] = [];
  const r = read?.reading;
  if (r) {
    r.resistances.forEach((l, i) => out.push({ name: `Resistance ${i + 1}`, price: l.price, color: "#f87171", dashed: i > 0 }));
    r.supports.forEach((l, i) => out.push({ name: `Support ${i + 1}`, price: l.price, color: "#4ade80", dashed: i > 0 }));
    return out;
  }
  const v = info?.verdict;
  // Each level belongs to one rule. A new listing has its own levels instead.
  const named = (from: string, does: string) => {
    const label = RULES.find((x) => x.id === info?.strategies.find((s) => s.name === from)?.id)?.label;
    return label ? `${label} ${does}` : `${from}: ${does}`;
  };
  if (v?.next_buy) out.push({ name: named(v.next_buy.rule, "buys above"), price: v.next_buy.price, color: "#22c55e", dashed: true });
  if (v?.next_sell) out.push({ name: named(v.next_sell.rule, "sells below"), price: v.next_sell.price, color: "#ef4444", dashed: true });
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

export default function TradingChart({ symbol, name, record, currency: native = "USD", row, holdings, holding, saved, reloadKey, newsKey, openWith = "1d" }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candles = useRef<ISeriesApi<"Candlestick"> | null>(null);
  // Total volume in the sell color with the buying part drawn over it, so each bar reads as buy + sell.
  const volume = useRef<ISeriesApi<"Histogram"> | null>(null);
  const buying = useRef<ISeriesApi<"Histogram"> | null>(null);
  const indicatorSeries = useRef<ISeriesApi<"Line" | "Histogram">[]>([]);
  const measureLine = useRef<ISeriesApi<"Line"> | null>(null);
  const markers = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  // Daily by default: the buy/sell rules and "What to do now" are decided on daily closes.
  const [view, setView] = useState<View>(() => VIEWS.find((v) => v.label === openWith)!);
  useEffect(() => setView(VIEWS.find((v) => v.label === openWith)!), [openWith]);
  const timeframe = view.timeframe;
  const [info, setInfo] = useState<Strategies | null>(null);
  const [read, setRead] = useState<ChartRead | null>(null);
  const [details, setDetails] = useState(false); // single rules instead of the move
  const [rule, setRule] = useState<string>(RULES[0].id);
  const [active, setActive] = useState<string[]>(() => stored("traderz.indicators", DEFAULT_INDICATORS));
  const [choice, setChoice] = useState<string>(() => stored("traderz.currency", ""));
  const [measuring, setMeasuring] = useState(false);
  const [full, setFull] = useState(false);
  const [tool, setTool] = useState<DrawingKind | null>(null);
  const [a, setA] = useState<Point | null>(null);
  const [b, setB] = useState<Point | null>(null);
  const [preview, setPreview] = useState<Point | null>(null);
  const [data, setData] = useState<Candle[]>([]);
  const [hovered, setHovered] = useState<number | null>(null); // chart time of the candle under the cursor
  const lines = useRef<IPriceLine[]>([]);
  const [visible, setVisible] = useState(0); // bars in view when the view opened
  const [error, setError] = useState<string | null>(null);
  const [news, setNews] = useState<NewsItem[]>([]);
  const [showNews, setShowNews] = useState<boolean>(() => stored("traderz.newsDots", true));
  const [coming, setComing] = useState<MarketEvent[]>([]);
  const [showComing, setShowComing] = useState<boolean>(() => stored("traderz.eventDots", true));
  const [showPatterns, setShowPatterns] = useState<boolean>(() => stored("traderz.patterns", true));
  const patternSeries = useRef<ISeriesApi<"Line">[]>([]);
  const patternTitles = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const loaded = data.length;
  const estimated = data.filter((d) => d.estimated).slice(-3).map((d) => new Date(d.time * 1000).toISOString());

  const convertible = native === "USD" || native === "EUR";
  const shown = convertible && choice ? choice : native;
  const fx = data.at(-1)?.fx ?? 1; // native -> shown, today's rate (levels are in the native currency)

  useEffect(() => localStorage.setItem("traderz.indicators", JSON.stringify(active)), [active]);
  useEffect(() => localStorage.setItem("traderz.currency", JSON.stringify(choice)), [choice]);

  useEffect(() => {
    if (!container.current) return;
    const c = createChart(container.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#0f1623" }, textColor: "#8b97ab", fontSize: 12 },
      grid: { vertLines: { color: "#172033" }, horzLines: { color: "#172033" } },
      rightPriceScale: { borderColor: "#1f2a3c", scaleMargins: { top: 0.08, bottom: 0.22 } },
      timeScale: { timeVisible: true, borderColor: "#1f2a3c", rightOffset: 8, minBarSpacing: 0.05 },
      crosshair: { mode: 0 },
    });
    candles.current = c.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#ef4444",
      wickUpColor: "#22c55e",
      wickDownColor: "#ef4444",
      borderVisible: false,
    });
    const volumeOptions = {
      priceScaleId: "volume",
      priceFormat: { type: "volume" as const },
      lastValueVisible: false,
      priceLineVisible: false,
    };
    volume.current = c.addSeries(HistogramSeries, { ...volumeOptions, color: VOLUME_COLORS.sell });
    buying.current = c.addSeries(HistogramSeries, { ...volumeOptions, color: VOLUME_COLORS.buy });
    measureLine.current = c.addSeries(LineSeries, {
      color: "#e2e8f0",
      lineWidth: 2,
      lineStyle: LineStyle.Dashed,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    });
    markers.current = createSeriesMarkers(candles.current, []);
    patternTitles.current = createSeriesMarkers(candles.current, []);
    volume.current.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    chart.current = c;
    return () => {
      c.remove();
      candles.current = null; // tells the drawings that there is nothing left to detach from
    };
  }, []);

  const draw = useDrawings({ chart, series: candles, container, symbol, timeframe, data, fx, tool, setTool });

  useEffect(() => {
    let cancelled = false;
    setData([]);
    setError(null);
    setA(null);
    setB(null);
    // Clear the previous symbol right away so its candles are never shown under the new title.
    candles.current?.setData([]);
    volume.current?.setData([]);
    buying.current?.setData([]);
    api
      .candles(symbol, timeframe, BARS[timeframe], convertible && choice ? choice : undefined)
      .then((rows) => {
        if (cancelled || !candles.current || !volume.current || !buying.current) return;
        const local = (t: number) => toLocalChartTime(t) as UTCTimestamp;
        candles.current.setData(rows.map((d) => ({ ...d, time: local(d.time) })));
        volume.current.setData(rows.map((d) => ({ time: local(d.time), value: d.volume })));
        buying.current.setData(rows.map((d) => ({ time: local(d.time), value: buyVolume(d) })));
        setData(rows);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, record?.id, timeframe, choice, convertible, reloadKey]);

  // 1h and 1d open on the most recent ~120 bars, the other views on their period; older bars stay reachable by scrolling.
  useEffect(() => {
    const n = data.length;
    if (n === 0) return;
    let from = view.timeframe === "1w" ? 0 : Math.max(0, n - 120);
    if (view.days) {
      const start = data[n - 1].time - view.days * 86_400;
      from = data.findIndex((d) => d.time >= start);
    }
    setVisible(n - from);
    // A price axis stretched by hand stays fixed: the next symbol's candles and averages would be out of view.
    chart.current?.priceScale("right").applyOptions({ autoScale: true });
    const width = chart.current?.timeScale().width() ?? 0;
    const room = eventRoom(coming, width);
    // At least 6% free space after the last candle, or enough for the dots of the coming events.
    const free = Math.max(0.06, width > room * 2 ? room / (width - room) : 0);
    chart.current?.timeScale().setVisibleLogicalRange({ from, to: n + (n - from) * free });
  }, [data, view, coming]);

  // Indicator series and their panes are rebuilt when the data or the selection changes.
  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    indicatorSeries.current.forEach((s) => c.removeSeries(s));
    indicatorSeries.current = [];
    while (c.panes().length > 1) c.removePane(c.panes().length - 1);
    [volume, buying].forEach((s) => s.current?.applyOptions({ visible: active.includes("volume") }));
    if (data.length === 0) return;
    const local = (t: number) => toLocalChartTime(t) as UTCTimestamp;
    const panes = ["price"];
    for (const ind of INDICATORS.filter((i) => active.includes(i.id) && i.lines.length)) {
      if (!panes.includes(ind.pane)) panes.push(ind.pane);
      const paneIndex = panes.indexOf(ind.pane);
      for (const l of ind.lines) {
        const points = data.flatMap((d) => (d[l.key] == null ? [] : [{ time: local(d.time), value: d[l.key] as number }]));
        const common = { priceLineVisible: false, lastValueVisible: paneIndex > 0, crosshairMarkerVisible: false };
        const series = l.histogram
          ? c.addSeries(HistogramSeries, { ...common, color: l.color }, paneIndex)
          : c.addSeries(
              LineSeries,
              { ...common, color: l.color, lineWidth: l.width ?? 2, lineStyle: l.dashed ? LineStyle.Dashed : LineStyle.Solid },
              paneIndex,
            );
        series.setData(points);
        if (ind.id === "rsi") {
          [70, 30].forEach((v) =>
            series.createPriceLine({ price: v, color: "#475569", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "" }),
          );
        }
        indicatorSeries.current.push(series);
      }
    }
    c.panes().forEach((p, i) => p.setStretchFactor(i === 0 ? 2.5 : 1)); // oscillator panels get a readable share
  }, [data, active]);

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
  }, [symbol, record?.id, reloadKey]);

  useEffect(() => localStorage.setItem("traderz.newsDots", JSON.stringify(showNews)), [showNews]);
  useEffect(() => setNews([]), [symbol]);
  useEffect(() => {
    let cancelled = false;
    if (!showNews) return;
    api
      .chartNews(symbol)
      .then((n) => !cancelled && setNews(n))
      .catch(() => undefined); // the chart works without the dots
    return () => {
      cancelled = true;
    };
  }, [symbol, showNews, record?.id, reloadKey, newsKey]);

  useEffect(() => localStorage.setItem("traderz.eventDots", JSON.stringify(showComing)), [showComing]);
  useEffect(() => {
    let cancelled = false;
    setComing([]);
    if (!showComing) return;
    api
      .chartEvents(symbol)
      .then((e) => !cancelled && setComing(e))
      .catch(() => undefined); // the chart works without the dots
    return () => {
      cancelled = true;
    };
  }, [symbol, showComing, reloadKey]);

  // Named patterns of this view: outline, the lines that decide it, and its name as a title.
  useEffect(() => localStorage.setItem("traderz.patterns", JSON.stringify(showPatterns)), [showPatterns]);
  const wholeHistory = view.label === "All"; // asked for only in this view, see VIEWS
  const named = usePatterns(symbol, { enabled: showPatterns, all: wholeHistory, reload: `${record?.id}-${reloadKey}` });
  const patternsSaved = loaded > 0 ? named?.saved_until[view.label] : undefined;
  const shownPatterns = (showPatterns && loaded > 0 && named?.patterns[view.label]) || NO_PATTERNS;
  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    patternSeries.current.forEach((s) => c.removeSeries(s));
    patternSeries.current = [];
    const first = data[0]?.time ?? 0;
    const at = (iso: string) => Date.parse(iso) / 1000;
    const visible = shownPatterns.filter((p) => at(p.start) >= first); // older bars than the chart has would stretch it
    const local = (iso: string) => toLocalChartTime(at(iso)) as UTCTimestamp;
    for (const p of visible) {
      const color = PATTERN_COLOR[lean(p)];
      for (const [points, dashed] of [[p.outline, false], ...p.lines.map((l) => [l, true] as const)] as const) {
        if (points.length < 2) continue;
        const series = c.addSeries(LineSeries, {
          color,
          lineWidth: 2,
          lineStyle: dashed ? LineStyle.Dashed : LineStyle.Solid,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
        });
        series.setData(points.map((q) => ({ time: local(q.time), value: q.price * fx })));
        patternSeries.current.push(series);
      }
    }
    // A number at the middle of each pattern; its name is in the titles at the top, where no candle covers it.
    patternTitles.current?.setMarkers(
      visible
        .map((p) => {
          const middle = data.reduce((best, d) => {
            const goal = (at(p.start) + at(p.end)) / 2;
            return Math.abs(d.time - goal) < Math.abs(best - goal) ? d.time : best;
          }, first);
          return {
            time: toLocalChartTime(middle) as UTCTimestamp,
            position: lean(p) > 0 ? ("belowBar" as const) : ("aboveBar" as const),
            color: PATTERN_COLOR[lean(p)],
            shape: "square" as const,
            size: 0.5,
            text: String(shownPatterns.indexOf(p) + 1),
          };
        })
        .sort((x, y) => x.time - y.time),
    );
  }, [data, shownPatterns, fx]);

  const reading = details && timeframe === "1d" && rule === "chart_read";
  useEffect(() => {
    let cancelled = false;
    setRead(null);
    if (!reading) return;
    api
      .chartRead(symbol)
      .then((d) => !cancelled && setRead(d))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [symbol, record?.id, reading, reloadKey]);

  // Arrows where the move turned, or in the details where one daily rule bought or sold; daily bars only, hourly bars would not line up.
  const events = useMemo(
    () => (timeframe === "1d" && loaded > 0 ? details ? (info?.events ?? []).filter((e) => e.strategy === rule) : (info?.moves[holding] ?? []) : []),
    [timeframe, loaded, info, rule, details, holding],
  );
  const readEvents = reading && loaded > 0 ? (read?.reading?.events ?? []) : [];
  useEffect(() => {
    if (reading) {
      markers.current?.setMarkers(
        declutter(readEvents.map((e) => {
          const m = READ_MARK[e.kind];
          return {
            time: toLocalChartTime(Date.parse(e.time) / 1000) as UTCTimestamp,
            position: m.up ? ("belowBar" as const) : ("aboveBar" as const),
            color: m.up ? "#22c55e" : "#ef4444",
            shape: m.shape,
            text: m.text,
          };
        })),
      );
      return;
    }
    markers.current?.setMarkers(
      declutter(events.map((e) => ({
        time: toLocalChartTime(e.time) as UTCTimestamp,
        position: e.side === "BUY" ? ("belowBar" as const) : ("aboveBar" as const),
        color: e.side === "BUY" ? "#22c55e" : "#ef4444",
        shape: e.side === "BUY" ? ("arrowUp" as const) : ("arrowDown" as const),
        text: { BUY: "Buy", SELL: "Sell", HALF: "Sell half" }[e.side],
      }))),
    );
  }, [events, reading, read, loaded]); // readEvents derives from read and loaded

  // Measure tool: click point A, then point B (TradingView "price range"). A preview follows the cursor.
  const measuringRef = useRef(false);
  const pointsRef = useRef<{ a: Point | null; b: Point | null }>({ a: null, b: null });
  measuringRef.current = measuring;
  pointsRef.current = { a, b };
  const pointAt = useCallback((param: MouseEventParams<Time>): Point | null => {
    if (!param.point || param.time === undefined || !candles.current) return null;
    const p = candles.current.coordinateToPrice(param.point.y);
    return p === null ? null : { time: param.time as number, price: p };
  }, []);
  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    const onClick = (param: MouseEventParams<Time>) => {
      if (!measuringRef.current) return;
      const pt = pointAt(param);
      if (!pt) return;
      const { a: pa, b: pb } = pointsRef.current;
      if (!pa || pb) {
        setA(pt);
        setB(null);
      } else {
        setB(pt);
      }
    };
    const onMove = (param: MouseEventParams<Time>) => {
      setHovered((param.time as number | undefined) ?? null);
      const { a: pa, b: pb } = pointsRef.current;
      if (!measuringRef.current || !pa || pb) return;
      const pt = pointAt(param);
      if (pt) setPreview(pt);
    };
    c.subscribeClick(onClick);
    c.subscribeCrosshairMove(onMove);
    return () => {
      c.unsubscribeClick(onClick);
      c.unsubscribeCrosshairMove(onMove);
    };
  }, [pointAt]);
  const end = b ?? (a ? preview : null);
  useEffect(() => {
    const pts = a && end && end.time !== a.time ? [a, end].sort((x, y) => x.time - y.time) : [];
    measureLine.current?.setData(pts.map((p) => ({ time: p.time as UTCTimestamp, value: p.price })));
    measureLine.current?.applyOptions({ color: end && a && end.price < a.price ? "#f87171" : "#4ade80" });
  }, [a, end]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMeasuring(false);
        setA(null);
        setB(null);
        setPreview(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const menu = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const onDown = (e: PointerEvent) => {
      if (menu.current?.open && !menu.current.contains(e.target as Node)) menu.current.open = false;
    };
    document.addEventListener("pointerdown", onDown, true); // capture: the chart stops some events
    return () => document.removeEventListener("pointerdown", onDown, true);
  }, []);
  // Full size: the card covers the viewport (autoSize resizes the chart). Native fullscreen is
  // best-effort on top, so phones also hide the browser bar; leaving it (Esc, Android back) closes the view.
  useEffect(() => {
    if (!full) return;
    document.body.classList.add("chart-full-open");
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setFull(false);
    const onFs = () => !document.fullscreenElement && setFull(false);
    window.addEventListener("keydown", onKey);
    document.addEventListener("fullscreenchange", onFs);
    document.documentElement.requestFullscreen?.().catch(() => undefined);
    return () => {
      document.body.classList.remove("chart-full-open");
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("fullscreenchange", onFs);
      if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined);
    };
  }, [full]);

  const toggleMeasure = () => {
    setMeasuring((m) => !m);
    setTool(null);
    setA(null);
    setB(null);
    setPreview(null);
  };
  const measure = useMemo(() => {
    if (!a || !end || end.time === a.time) return null;
    const idx = (t: number) => data.findIndex((d) => toLocalChartTime(d.time) === t);
    const change = end.price - a.price;
    const bars = Math.abs(idx(end.time) - idx(a.time));
    const days = Math.round(Math.abs(end.time - a.time) / 86400);
    return { change, pct: (change / a.price) * 100, bars, days };
  }, [a, end, data]);

  const levels = (details ? detailLevels(record, info, reading ? read : null) : moveLevels(row, holdings, holding)).map((l) => ({ ...l, price: l.price * fx }));
  useEffect(() => {
    const series = candles.current;
    if (!series) return;
    lines.current.forEach((l) => series.removePriceLine(l));
    // Keep the lines in view. A price of the move can be far away and would then flatten the candles: it stays in the text.
    const prices = levels.map((l) => l.price);
    series.applyOptions({
      autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
        const res = original();
        if (!res?.priceRange || prices.length === 0) return res;
        const { minValue: low, maxValue: high } = res.priceRange;
        const near = details ? prices : prices.filter((p) => p > low - (high - low) / 2 && p < high + (high - low) / 2);
        return { ...res, priceRange: { minValue: Math.min(low, ...near), maxValue: Math.max(high, ...near) } };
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
  }, [record?.id, record?.status, info, fx, reading, read, details, row, holdings, holding]); // what the levels derive from

  const toggle = (id: string) => setActive((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  const overlays = INDICATORS.filter((i) => active.includes(i.id) && i.lines.length);
  const bar = data.find((d) => toLocalChartTime(d.time) === hovered) ?? data.at(-1);
  const buy = bar ? buyVolume(bar) : 0;
  const cur = shown === "USD" ? "$" : `${shown} `;
  const last = details ? record?.signal : null;
  const move = sentence(row, holdings, holding, (p) => price(p * fx));
  return (
    <div className={`card chart-card grow ${full ? "full" : ""}`} data-tour="chart" data-testid="chart-card">
      <div className="card-title chart-title">
        <div className="title-group">
          <h2>
            {symbol}
            {name && name !== symbol && <span className="chart-name"> · {name}</span>}
          </h2>
          <div className="tabs small" role="group" aria-label="Timeframe">
            {VIEWS.map((v) => (
              <button
                key={v.label}
                className={v === view ? "active" : ""}
                aria-pressed={v === view}
                title={v.title}
                onClick={() => setView(v)}
              >
                {v.label}
              </button>
            ))}
          </div>
          {convertible && (
            <div className="tabs small" role="group" aria-label="Currency">
              {(["USD", "EUR"] as const).map((c) => (
                <button
                  key={c}
                  className={c === shown ? "active" : ""}
                  aria-pressed={c === shown}
                  onClick={() => setChoice(c === native ? "" : c)}
                >
                  {c}
                </button>
              ))}
            </div>
          )}
          <button
            className={`tool ${measuring ? "active" : ""}`}
            aria-pressed={measuring}
            onClick={toggleMeasure}
            title="Click two points on the chart to measure the change. Esc to stop."
          >
            Measure
          </button>
          <div className="tabs small draw-tools" role="group" aria-label="Draw">
            {TOOLS.map((t) => (
              <button
                key={t.kind}
                className={tool === t.kind ? "active" : ""}
                aria-pressed={tool === t.kind}
                aria-label={t.name}
                title={`${t.name}: ${t.hint}. Lines are saved for this symbol.`}
                onClick={() => {
                  setTool(tool === t.kind ? null : t.kind);
                  setMeasuring(false);
                  setA(null);
                  setB(null);
                  setPreview(null);
                }}
              >
                {t.label}
              </button>
            ))}
          </div>
          <details className="indicator-menu" ref={menu}>
            <summary>Indicators</summary>
            <fieldset aria-label="Indicators">
              {INDICATORS.map((i) => (
                <label key={i.id}>
                  <input type="checkbox" checked={active.includes(i.id)} onChange={() => toggle(i.id)} /> {i.name}
                </label>
              ))}
              <label>
                <input type="checkbox" checked={showNews} onChange={() => setShowNews((s) => !s)} /> News dots
              </label>
              <label>
                <input type="checkbox" checked={showComing} onChange={() => setShowComing((s) => !s)} /> Coming events
              </label>
            </fieldset>
          </details>
        </div>
        {saved && (
          <span className="badge saved" data-testid="chart-saved">
            Saved prices, not current
          </span>
        )}
        {estimated.length > 0 && (
          <span className="badge saved" data-testid="chart-estimated" title="Built from hourly prices. The real daily price replaces it when it arrives.">
            Estimated: {days(estimated)}
          </span>
        )}
        {last && <span className="muted num">{last.action} setup · R:R {record?.risk?.reward_risk ?? "–"}</span>}
        {timeframe !== "1d" && (
          <span className="muted chart-hint">
            {timeframe === "1w" && "Weekly candles. "}Buy/sell arrows show on the 1d chart
          </span>
        )}
        <button
          className="tool expand"
          aria-pressed={full}
          onClick={() => setFull((f) => !f)}
          title={full ? "Back to the normal view (Esc)" : "Show the chart in full size"}
        >
          {full ? "✕ Close" : "⛶ Full size"}
        </button>
      </div>
      <div className={`chart-wrap ${measuring ? "measuring" : ""} ${tool ? "drawing" : ""}`}>
        <div
          ref={container}
          className="chart"
          data-testid="chart"
          data-candles={loaded}
          data-visible={visible}
          data-currency={shown}
          data-drawings={draw.drawings.length}
        />
        {!measuring && !tool && loaded > 0 && (
          <NewsDots chart={chart} container={container} data={data} news={showNews ? news : NO_NEWS} events={coming} layout={active} />
        )}
        {!measuring && !tool && !draw.selected && (
          <div className="chart-info num">
            {bar && (
              <div className="bar-box" data-testid="bar-range">
                {barDate(bar, timeframe)} <span className="up">High <b>{price(bar.high)}</b></span>{" "}
                <span className="down">Low <b>{price(bar.low)}</b></span>
              </div>
            )}
            {active.includes("volume") && bar && (
              <div className="volume-box" data-testid="volume-legend">
                {bar.volume > 0 ? (
                  <>
                    Volume <b>{compact(bar.volume)}</b> <span className="up">Buy {compact(buy)} ({Math.round((buy / bar.volume) * 100)}%)</span>{" "}
                    <span className="down">Sell {compact(bar.volume - buy)}</span> · estimated split
                  </>
                ) : (
                  "No volume from the price source for this candle"
                )}
              </div>
            )}
            {(shownPatterns.length > 0 || patternsSaved) && (
              <ul className="pattern-titles" aria-label="Patterns on the chart">
                {patternsSaved && (
                  <li className="saved" data-testid="patterns-saved">
                    {savedNote(patternsSaved, timeframe === "1h")}
                  </li>
                )}
                {shownPatterns.map((p, i) => (
                  <li key={p.id + p.start} data-testid="pattern-title" title={patternText(p, timeframe === "1h", fx)}>
                    <b style={{ color: PATTERN_COLOR[lean(p)] }}>
                      {i + 1} {p.name}
                    </b>{" "}
                    {patternLevels(p, fx)}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {tool && (
          <div className="measure-box" data-testid="draw-hint" aria-live="polite">
            {draw.placing?.kind === "trend" ? "Now the end point" : TOOLS.find((t) => t.kind === tool)!.hint} · Esc to cancel
          </div>
        )}
        {!tool && draw.selected && (
          <div className="draw-toolbar" role="toolbar" aria-label="Selected drawing">
            <span className="muted">{TOOLS.find((t) => t.kind === draw.selected!.kind)!.name}</span>
            {DRAW_COLORS.map((c) => (
              <button
                key={c}
                className={`swatch ${draw.selected!.color === c ? "active" : ""}`}
                style={{ background: c }}
                aria-label={`Color ${c}`}
                aria-pressed={draw.selected!.color === c}
                onClick={() => draw.recolor(draw.selected!.id, c)}
              />
            ))}
            <button className="tool danger" onClick={() => draw.remove(draw.selected!.id)}>
              Delete
            </button>
          </div>
        )}
        {draw.error && (
          <div className="draw-error" role="alert">
            {draw.error}
          </div>
        )}
        {loaded === 0 && (
          <div className={`chart-overlay ${error ? "error" : ""}`} role="status">
            {error ? `Could not load ${symbol}: ${error}` : `Loading ${symbol} ${view.label} chart…`}
          </div>
        )}
        {measuring && (
          <div className="measure-box num" data-testid="measure-result" aria-live="polite">
            {!a && "Click the start point"}
            {a && !measure && `From ${cur}${price(a.price)}: click the end point`}
            {a && measure && (
              <>
                <b className={measure.change >= 0 ? "up" : "down"}>
                  {measure.change >= 0 ? "+" : ""}
                  {measure.pct.toFixed(2)}%
                </b>{" "}
                {cur}
                {price(a.price)} → {cur}
                {price(end!.price)} ({measure.change >= 0 ? "+" : "−"}
                {price(Math.abs(measure.change))}) · {measure.bars} bars, {measure.days} days
                {!b && <span className="muted"> · click to fix</span>}
              </>
            )}
          </div>
        )}
      </div>
      {move && (
        <p className="chart-move" data-testid="chart-move">
          <small>{PERIOD[holding].name}</small> {move}
        </p>
      )}
      <div className="rule-row">
        <button
          className={`tool ${details ? "active" : ""}`}
          aria-pressed={details}
          title="Arrows and levels of single rules. One rule alone is not the advice."
          onClick={() => setDetails((d) => !d)}
        >
          Rule details
        </button>
        {details && timeframe === "1d" && (
          <div className="tabs small rule-picker" role="group" aria-label="Arrows for rule">
            {RULES.map((r) => (
              <button key={r.id} className={r.id === rule ? "active" : ""} aria-pressed={r.id === rule} onClick={() => setRule(r.id)}>
                {r.label}
              </button>
            ))}
          </div>
        )}
        <button
          className={`tool ${showPatterns ? "active" : ""}`}
          aria-pressed={showPatterns}
          title="Draw the named patterns of this view, such as W, triangle or flag. Information only."
          onClick={() => setShowPatterns((s) => !s)}
        >
          Chart patterns
        </button>
      </div>
      <ul className="legend num" aria-label="Chart levels">
        {timeframe === "1d" &&
          (reading ? (
            <li data-testid="marker-legend">
              Support / resistance from past turning points; marks for breakouts, sweeps and divergences
              {read?.reading && ` (${readEvents.length} on this chart)`}
            </li>
          ) : (
            <li data-testid="marker-legend">
              {!details && info && events.length === 0 ? (
                `The ${PERIOD[holding].name} move did not turn to buy or sell in this time`
              ) : (
                <>
                  <span className="up">▲ Buy</span> / <span className="down">▼ Sell</span>{" "}
                  {details ? "signal of this rule alone, not the advice" : `the ${PERIOD[holding].name} move turned at this close`}
                  {info && ` (${events.length} on this chart)`}
                </>
              )}
            </li>
          ))}
        {levels.map((l) => (
          <li key={l.name}>
            <i style={{ background: l.color }} />
            {l.name}: <strong>{price(l.price)}</strong>
          </li>
        ))}
        {overlays.map((i) => (
          <li key={i.id}>
            <i style={{ background: i.lines[0].color }} />
            {i.name}
            {i.bars && loaded > 0 && loaded < i.bars && `: needs ${i.bars} candles, only ${loaded} so far`}
          </li>
        ))}
      </ul>
    </div>
  );
}
