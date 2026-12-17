import { useCallback, useEffect, useState } from "react";
import { api, subscribe, type PublicConfig, type SignalRecord, type WatchlistItem } from "./api";
import Performance from "./components/Performance";
import SignalFeed from "./components/SignalFeed";
import SignalPanel from "./components/SignalPanel";
import TradingChart from "./components/TradingChart";
import Watchlist from "./components/Watchlist";

type Tab = "dashboard" | "performance";

export default function App() {
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [signals, setSignals] = useState<SignalRecord[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [w, s] = await Promise.all([api.watchlist(), api.signals()]);
      setWatchlist(w);
      setSignals(s);
      setSelected((cur) => cur ?? w[0]?.symbol ?? null);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    api.config().then(setConfig).catch(() => undefined);
    refresh();
    return subscribe(refresh);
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

  const item = watchlist.find((w) => w.symbol === selected) ?? null;

  return (
    <div className="app">
      <header>
        <h1>Traderz</h1>
        <nav>
          <button className={tab === "dashboard" ? "active" : ""} onClick={() => setTab("dashboard")}>
            Dashboard
          </button>
          <button className={tab === "performance" ? "active" : ""} onClick={() => setTab("performance")}>
            Performance
          </button>
        </nav>
        {config?.data_mode === "demo" && <span className="badge demo">DEMO DATA</span>}
        <button className="primary" onClick={runScan} disabled={scanning}>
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
          <aside className="left">
            <Watchlist items={watchlist} selected={selected} onSelect={setSelected} />
            <SignalFeed signals={signals} onSelect={setSelected} />
          </aside>
          <section className="center">
            {selected && <TradingChart symbol={selected} record={item?.last ?? null} />}
          </section>
          <aside className="right">
            <SignalPanel record={item?.last ?? null} paperTrading={config?.paper_trading ?? false} onOrdered={refresh} />
          </aside>
        </main>
      ) : (
        <Performance />
      )}
      <footer>Automated research signals. Not investment advice.</footer>
    </div>
  );
}
