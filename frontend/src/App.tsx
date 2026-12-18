import { useCallback, useEffect, useState } from "react";
import {
  api,
  subscribe,
  type Alert,
  type SmartAlert,
  type PositionRow,
  type PublicConfig,
  type SignalRecord,
  type WatchlistItem,
} from "./api";
import AlertFeed from "./components/AlertFeed";
import Analysis from "./components/Analysis";
import Guide from "./components/Guide";
import Performance from "./components/Performance";
import Portfolio from "./components/Portfolio";
import SignalFeed from "./components/SignalFeed";
import SignalPanel from "./components/SignalPanel";
import TechnicalAnalysis from "./components/TechnicalAnalysis";
import TradingChart from "./components/TradingChart";
import TodayBanner from "./components/TodayBanner";
import NewsCard from "./components/NewsCard";
import Tour, { TOUR_DONE_KEY } from "./components/Tour";
import Watchlist from "./components/Watchlist";

type Tab = "dashboard" | "analysis" | "portfolio" | "performance" | "guide";

const TABS: [Tab, string][] = [
  ["dashboard", "Dashboard"],
  ["analysis", "Analysis"],
  ["portfolio", "Portfolio"],
  ["performance", "Performance"],
  ["guide", "Guide"],
];

export default function App() {
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [signals, setSignals] = useState<SignalRecord[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [smart, setSmart] = useState<SmartAlert[]>([]);
  const [holdings, setHoldings] = useState<PositionRow[]>([]);
  const [tourOpen, setTourOpen] = useState(() => !localStorage.getItem(TOUR_DONE_KEY));
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [scanning, setScanning] = useState(false);
  const [connected, setConnected] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [w, s, a] = await Promise.all([api.watchlist(), api.signals(), api.alerts()]);
      setWatchlist(w);
      setSignals(s);
      setAlerts(a);
      api
        .smartAlerts()
        .then(setSmart)
        .catch(() => undefined);
      api
        .positions()
        .then((p) => setHoldings(p.positions))
        .catch(() => undefined);
      setSelected((cur) => cur ?? w[0]?.symbol ?? null);
      setUpdatedAt(new Date());
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    api.config().then(setConfig).catch(() => undefined);
    refresh();
    return subscribe(refresh, setConnected);
  }, [refresh]);

  const runScan = async () => {
    setScanning(true);
    try {
      await api.scan();
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setScanning(false);
    }
  };

  const startTour = () => {
    setTab("dashboard");
    setTourOpen(true);
  };

  const openChart = (symbol: string) => {
    setSelected(symbol);
    setTab("dashboard");
  };
  const onPortfolio = useCallback((p: { positions: PositionRow[] }) => setHoldings(p.positions), []);
  const refreshKey = updatedAt?.getTime() ?? 0;

  const item = watchlist.find((w) => w.symbol === selected) ?? null;

  return (
    <div className="app">
      <header>
        <div className="brand">
          Trader<span>z</span>
        </div>
        <nav className="tabs" data-tour="tabs">
          {TABS.map(([id, label]) => (
            <button key={id} className={tab === id ? "active" : ""} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
        </nav>
        <div className="spacer" />
        {config?.data_mode === "demo" && <span className="badge demo">DEMO DATA</span>}
        <div className="live" title={connected ? "Live updates connected" : "Live updates disconnected"}>
          <span className={`dot ${connected ? "on" : ""}`} />
          <span>{updatedAt ? `Updated ${updatedAt.toLocaleTimeString()}` : "Loading…"}</span>
        </div>
        <button onClick={startTour} title="Show the guided tour">
          Tour
        </button>
        <button className="primary" onClick={runScan} disabled={scanning} data-tour="scan">
          {scanning ? "Scanning…" : "Scan now"}
        </button>
      </header>
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {tab === "dashboard" ? (
        <main className="grid">
          <aside className="col left">
            <Watchlist items={watchlist} selected={selected} onSelect={setSelected} />
            <AlertFeed alerts={alerts} smart={smart} onSelect={setSelected} />
            <SignalFeed signals={signals} onSelect={setSelected} />
          </aside>
          <section className="col center">
            <TodayBanner refreshKey={refreshKey} today={config?.today ?? new Date().toISOString().slice(0, 10)} />
            {selected && (
              <TradingChart symbol={selected} name={item?.name} record={item?.last ?? null} currency={item?.currency} />
            )}
            {selected && <TechnicalAnalysis
                symbol={selected}
                refreshKey={item?.last?.id}
                currency={item?.currency}
                holdings={holdings.filter((h) => h.symbol === selected)}
              />}
          </section>
          <aside className="col right">
            <SignalPanel
              symbol={selected}
              record={item?.last ?? null}
              paperTrading={config?.paper_trading ?? false}
              onOrdered={refresh}
            />
            {selected && <NewsCard symbol={selected} />}
          </aside>
        </main>
      ) : tab === "analysis" ? (
        <Analysis refreshKey={refreshKey} onOpenChart={openChart} />
      ) : tab === "portfolio" ? (
        <Portfolio
          symbols={watchlist.map((w) => w.symbol)}
          refreshKey={refreshKey}
          onOpenChart={openChart}
          onLoaded={onPortfolio}
        />
      ) : tab === "performance" ? (
        <Performance symbols={watchlist.map((w) => w.symbol)} />
      ) : (
        <Guide onStartTour={startTour} />
      )}
      <Tour open={tourOpen && tab === "dashboard" && watchlist.length > 0} onClose={() => setTourOpen(false)} />
      <footer>Automated research signals. Not investment advice.</footer>
    </div>
  );
}
