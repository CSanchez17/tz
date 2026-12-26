import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  subscribe,
  type Alert,
  type AnalysisRow,
  type SmartAlert,
  type PositionRow,
  type Portfolio as PortfolioData,
  type DataStatus,
  type Holding,
  type PatternPeriod,
  type PlanLimits,
  type PublicConfig,
  type SignalRecord,
  type WatchlistItem,
} from "./api";
import { time } from "./format";
import { advice, buildRounds, loadChecked, openAfter, saveChecked } from "./round";
import AdviceBar from "./components/AdviceBar";
import AlertFeed from "./components/AlertFeed";
import Analysis from "./components/Analysis";
import Game from "./components/Game";
import Guide from "./components/Guide";
import Performance from "./components/Performance";
import Portfolio from "./components/Portfolio";
import Patterns from "./components/Patterns";
import Setups from "./components/Setups";
import SignalFeed from "./components/SignalFeed";
import Practice from "./components/Practice";
import Simulation from "./components/Simulation";
import SignalPanel from "./components/SignalPanel";
import TechnicalAnalysis from "./components/TechnicalAnalysis";
import TradingChart from "./components/TradingChart";
import TodayBanner from "./components/TodayBanner";
import CompanyCheck from "./components/CompanyCheck";
import NewsCard from "./components/NewsCard";
import BuyPlan from "./components/BuyPlan";
import ChartReading from "./components/ChartReading";
import Tour, { TOUR_DONE_KEY } from "./components/Tour";
import Watchlist from "./components/Watchlist";
import AdminUsers from "./components/AdminUsers";
import Account from "./components/Account";
import { LegalLinks } from "./components/Legal";
import { notifyAlert, notifySmartAlert, notifyState, toggleNotify, type NotifyState } from "./notify";

const NOTIFY_LABEL: Record<NotifyState, string> = {
  on: "Alerts: on",
  off: "Alerts: off",
  denied: "Alerts: blocked",
  unsupported: "Alerts: n/a",
};
const NOTIFY_TITLE: Record<NotifyState, string> = {
  on: "Desktop notifications for new BUY/SELL strategy alerts are on. Click to turn them off.",
  off: "Get a desktop notification when a strategy alert fires (this tab must stay open).",
  denied: "Notifications are blocked for this site. Allow them in the browser's site settings.",
  unsupported: "This browser does not support desktop notifications.",
};

const STATUS_POLL_MS = 30_000;
const SOURCE_NAME: Record<string, string> = { stock: "Stocks and funds", crypto: "Crypto" };

type Tab = "dashboard" | "game" | "analysis" | "patterns" | "setups" | "portfolio" | "simulation" | "performance" | "guide" | "users" | "account";

const TABS: [Tab, string][] = [
  ["dashboard", "Dashboard"],
  ["game", "Game"],
  ["analysis", "Analysis"],
  ["patterns", "Patterns"],
  ["setups", "Setups"],
  ["portfolio", "Portfolio"],
  ["simulation", "Simulation"],
  ["performance", "Performance"],
  ["guide", "Guide"],
];

export interface AppAccount {
  email: string;
  role?: string;
  limits?: PlanLimits;
  onSignOut: () => void;
}

export default function App({ account }: { account?: AppAccount }) {
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [signals, setSignals] = useState<SignalRecord[]>([]);
  const [analysis, setAnalysis] = useState<Record<string, AnalysisRow>>({});
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [smart, setSmart] = useState<SmartAlert[]>([]);
  const [holdings, setHoldings] = useState<PositionRow[]>([]);
  const [ownKnown, setOwnKnown] = useState<boolean | null>(null); // null: holdings not loaded; false: no advice about them
  const [checked, setChecked] = useState(loadChecked);
  const [gameStart, setGameStart] = useState<Holding>();
  const [tourOpen, setTourOpen] = useState(() => !localStorage.getItem(TOUR_DONE_KEY));
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [scanning, setScanning] = useState(false);
  const [connected, setConnected] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notify, setNotify] = useState<NotifyState>(notifyState);

  const onPortfolio = useCallback((p: Pick<PortfolioData, "positions" | "personal_advice">) => {
    setHoldings(p.positions);
    setOwnKnown(p.personal_advice);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [w, s, a] = await Promise.all([api.watchlist(), api.signals(), api.alerts()]);
      setWatchlist(w);
      setSignals(s);
      setAlerts(a);
      api
        .analysis()
        .then((rows) => setAnalysis(Object.fromEntries(rows.map((r) => [r.symbol, r]))))
        .catch(() => undefined);
      api
        .smartAlerts()
        .then(setSmart)
        .catch(() => undefined);
      api
        .positions()
        .then(onPortfolio)
        .catch(() => undefined);
      // keep the selection unless it was removed from the watchlist
      setSelected((cur) => (cur && w.some((x) => x.symbol === cur) ? cur : (w[0]?.symbol ?? null)));
      setUpdatedAt(new Date());
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [onPortfolio]);

  useEffect(() => {
    api.config().then(setConfig).catch(() => undefined);
    refresh();
    return subscribe((event) => {
      if (event?.type === "alert") notifyAlert(event.data);
      if (event?.type === "smart_alert") notifySmartAlert(event.data);
      refresh();
    }, setConnected);
  }, [refresh]);

  // Price sources that do not answer (no internet). When one is back, everything is loaded again.
  const [status, setStatus] = useState<DataStatus>({});
  const [reloads, setReloads] = useState(0);
  const [newsMarks, setNewsMarks] = useState(0); // the news signal follows the marks set in the News card
  const down = Object.entries(status).filter(([, s]) => !s.ok);
  const wasDown = useRef<string[]>([]);
  useEffect(() => {
    let timer: number;
    let stopped = false;
    const poll = async () => {
      try {
        const next = await api.dataStatus();
        if (stopped) return;
        setStatus(next);
        if (wasDown.current.some((name) => next[name]?.ok)) {
          await refresh();
          setReloads((n) => n + 1);
        }
        wasDown.current = Object.keys(next).filter((name) => !next[name].ok);
      } catch {
        /* the app itself is unreachable: the live dot shows it */
      }
      if (!stopped) timer = window.setTimeout(poll, STATUS_POLL_MS);
    };
    poll();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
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

  const openTab = (id: Tab) => {
    setTab(id);
    setGameStart(undefined);
    setChartView("1d");
  };
  const [chartView, setChartView] = useState<PatternPeriod>("1d");
  const openChart = (symbol: string, view: PatternPeriod = "1d") => {
    showSymbol(symbol);
    setChartView(view);
    setTab("dashboard");
  };
  const refreshKey = updatedAt?.getTime() ?? 0;

  // On a phone the chart is far below the lists: opening a symbol goes there.
  const [chartRequest, setChartRequest] = useState(0);
  const showSymbol = (symbol: string) => {
    chosen.current = true;
    setSelected(symbol);
    setChartRequest((n) => n + 1);
  };
  useEffect(() => {
    const chart = document.querySelector("[data-tour=chart]");
    if (!chartRequest || !chart || !window.matchMedia("(max-width: 820px)").matches) return;
    const top = document.querySelector<HTMLElement>(".top")!;
    const covered = getComputedStyle(top).position === "sticky" ? top.offsetHeight : 0;
    window.scrollTo({ top: window.scrollY + chart.getBoundingClientRect().top - covered - 8 });
  }, [chartRequest]);

  const [adviceRequest, setAdviceRequest] = useState(0);
  const openAdvice = () => {
    setTab("dashboard");
    setAdviceRequest((n) => n + 1);
  };
  useEffect(() => {
    if (adviceRequest) document.querySelector("[data-tour=ta]")?.scrollIntoView();
  }, [adviceRequest]);

  const own = ownKnown ? holdings : null;
  const holdingOf = Object.fromEntries(watchlist.map((w) => [w.symbol, w.holding]));
  const holding = (selected && holdingOf[selected]) || "daily";
  const rounds = buildRounds(watchlist.map((w) => w.symbol), analysis, own, checked, holdingOf);
  // Opens on the first card of the rounds, unless the user was faster.
  const chosen = useRef(false);
  const first = ownKnown !== null && Object.keys(analysis).length > 0 ? rounds.flatMap((r) => r.open)[0] : undefined;
  useEffect(() => {
    if (!first || chosen.current) return;
    chosen.current = true;
    setSelected(first);
  }, [first]);
  const checkCard = () => {
    chosen.current = true;
    if (selected && rounds.some((r) => r.open.includes(selected))) {
      const next = { ...checked, [selected]: advice(analysis[selected], holding)! };
      setChecked(next);
      saveChecked(next);
    }
    const following = openAfter(rounds, holding, selected)[0];
    if (following) setSelected(following);
  };

  const chooseHolding = async (choice: Holding) => {
    if (!selected) return;
    chosen.current = true;
    try {
      await api.setHolding(selected, choice);
      setWatchlist((w) => w.map((x) => (x.symbol === selected ? { ...x, holding: choice } : x)));
      await refresh(); // the Portfolio follows the choice as well
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const item = watchlist.find((w) => w.symbol === selected) ?? null;
  const itemSource = status[item?.asset_class === "CRYPTO" ? "crypto" : "stock"];
  const saved = itemSource?.ok === false;

  const chart = (view: PatternPeriod, viewed: Holding = holding) =>
    selected && (
      <TradingChart
        symbol={selected}
        name={item?.name}
        record={item?.last ?? null}
        currency={item?.currency}
        row={analysis[selected]}
        holdings={own}
        holding={viewed}
        saved={saved}
        reloadKey={reloads}
        newsKey={newsMarks}
        openWith={view}
      />
    );

  return (
    <div className="app">
      <div className="top">
        <header>
          <div className="brand">
            Trader<span>z</span>
          </div>
          <nav className="tabs" data-tour="tabs">
            {[...TABS.filter(([id]) => id !== "setups" || config?.setups), ...(account?.role === "admin" ? ([["users", "Users"]] as [Tab, string][]) : [])].map(([id, label]) => (
              <button key={id} className={tab === id ? "active" : ""} onClick={() => openTab(id)}>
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
          <button
            className={`notify ${notify}`}
            onClick={async () => setNotify(await toggleNotify())}
            disabled={notify === "unsupported"}
            title={NOTIFY_TITLE[notify]}
            data-testid="notify-toggle"
            data-tour="notify"
          >
            {NOTIFY_LABEL[notify]}
          </button>
          <button onClick={startTour} title="Show the guided tour">
            Tour
          </button>
          <button className="primary" onClick={runScan} disabled={scanning} data-tour="scan">
            {scanning ? "Scanning…" : "Scan now"}
          </button>
          {account && (
            <div className="account" data-testid="account">
              <span className="muted" title="Signed in">
                {account.email}
              </span>
              {account.limits && <span className="badge plan">{account.limits.label}</span>}
              <button onClick={() => setTab("account")} aria-pressed={tab === "account"}>
                Account
              </button>
              <button onClick={account.onSignOut}>Sign out</button>
            </div>
          )}
        </header>
        {selected && tab !== "game" && (
          <AdviceBar
            symbol={selected}
            row={analysis[selected]}
            loading={Object.keys(analysis).length === 0}
            holdings={own}
            holding={holdingOf[selected] ?? null}
            rounds={rounds}
            onOpen={openAdvice}
            onGame={(holding) => {
              setGameStart(holding);
              setTab("game");
              window.scrollTo({ top: 0 });
            }}
          />
        )}
        {down.length > 0 && (
          <div className="offline" role="alert" data-testid="offline">
            <b>No connection to the price sources. These are saved prices, not current ones.</b>{" "}
            {down
              .map(([name, s]) => `${SOURCE_NAME[name] ?? name}: ${s.saved_until ? `until ${time(s.saved_until)}` : "nothing saved"}`)
              .join(" · ")}
            . Don't buy or sell on what you see here. The page updates by itself when the connection is back.
          </div>
        )}
      </div>
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {tab === "dashboard" ? (
        <main className="grid">
          <aside className="col left">
            <Watchlist
              items={watchlist}
              advice={analysis}
              selected={selected}
              onSelect={showSymbol}
              onAdded={(symbol) => {
                chosen.current = true;
                setSelected(symbol);
              }}
              onChanged={refresh}
              limits={account?.limits}
            />
            <AlertFeed alerts={alerts} smart={smart} onSelect={showSymbol} />
            <SignalFeed signals={signals} onSelect={showSymbol} />
          </aside>
          <section className="col center">
            <TodayBanner refreshKey={refreshKey} today={config?.today ?? new Date().toISOString().slice(0, 10)} />
            {chart(chartView)}
            {selected && <TechnicalAnalysis
                key={`ta-${reloads}`}
                symbol={selected}
                refreshKey={item?.last?.id}
                currency={item?.currency}
                holding={item?.holding}
                holdings={holdings.filter((h) => h.symbol === selected)}
                newsKey={newsMarks}
              />}
            {selected && <ChartReading key={`read-${reloads}`} symbol={selected} crypto={item?.asset_class === "CRYPTO"} refreshKey={item?.last?.id} />}
            {selected && <BuyPlan key={`plan-${reloads}`} symbol={selected} refreshKey={item?.last?.id} />}
          </section>
          <aside className="col right">
            <SignalPanel
              symbol={selected}
              record={item?.last ?? null}
              paperTrading={config?.paper_trading ?? false}
              onOrdered={refresh}
            />
            {selected && <NewsCard key={`news-${reloads}`} symbol={selected} onMarked={() => setNewsMarks((n) => n + 1)} />}
            {selected && <CompanyCheck key={`company-${reloads}`} symbol={selected} />}
          </aside>
        </main>
      ) : tab === "game" ? (
        selected && (
          <Game
            items={watchlist}
            rows={analysis}
            holdings={own}
            holdingOf={holdingOf}
            rounds={rounds}
            selected={selected}
            start={gameStart}
            chart={chart}
            onSelect={(symbol) => {
              chosen.current = true;
              setSelected(symbol);
            }}
            onHolding={chooseHolding}
            onDetails={openAdvice}
            onChecked={checkCard}
          />
        )
      ) : tab === "analysis" ? (
        <Analysis refreshKey={refreshKey} holdingOf={holdingOf} onOpenChart={openChart} />
      ) : tab === "patterns" ? (
        <Patterns onOpenChart={openChart} />
      ) : tab === "setups" ? (
        <Setups watched={watchlist.map((w) => w.symbol)} onOpenChart={openChart} onChanged={refresh} />
      ) : tab === "portfolio" ? (
        <Portfolio
          symbols={watchlist.map((w) => w.symbol)}
          refreshKey={refreshKey}
          onOpenChart={openChart}
          onLoaded={onPortfolio}
        />
      ) : tab === "simulation" ? (
        <main className="performance" aria-label="Simulation tab">
          <Practice symbols={watchlist.map((w) => w.symbol)} />
          <Simulation />
        </main>
      ) : tab === "performance" ? (
        <Performance symbols={watchlist.map((w) => w.symbol)} />
      ) : tab === "users" ? (
        <AdminUsers me={account?.email ?? ""} />
      ) : tab === "account" && account ? (
        <Account email={account.email} limits={account.limits} onDeleted={account.onSignOut} />
      ) : (
        <Guide onStartTour={startTour} />
      )}
      <Tour open={tourOpen && tab === "dashboard" && watchlist.length > 0} onClose={() => setTourOpen(false)} />
      <footer>
        <span>
          Automated research signals. Not investment advice.{" "}
          {account && <a href="/legal/risk">Read the risk notice.</a>}
        </span>
        {account && <LegalLinks />}
      </footer>
    </div>
  );
}
