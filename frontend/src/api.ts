export type Status = "LONG" | "SHORT" | "NO_TRADE" | "BLOCKED" | "VETOED" | "REJECTED";

export interface TradeSignal {
  symbol: string;
  asset_class: string;
  timeframe: string;
  bar_ts: string;
  action: "LONG" | "SHORT";
  when_to_act: string;
  entry_zone: [number, number];
  stop_loss: number;
  take_profit_1: number;
  take_profit_2: number;
  confidence: number;
  theoretical_basis: string;
  three_reasons_to_fail: string[];
}

export interface RiskDecision {
  approved: boolean;
  reasons: string[];
  entry: number;
  risk_per_unit: number;
  reward_risk: number;
  quantity: number;
  dollar_risk: number;
}

export interface RedFlag {
  claim: string;
  contradicting_fact: string;
  source_url: string;
  severity: "LOW" | "MEDIUM" | "HIGH";
}

export interface NarrativeAudit {
  net_sentiment: number;
  manipulation_risk: number;
  price_narrative_divergence: string;
  red_flags: RedFlag[];
  integrity_verdict: string;
  forensic_summary: string;
}

export interface SignalRecord {
  id: number;
  symbol: string;
  asset_class: string;
  timeframe: string;
  bar_ts: string;
  status: Status;
  reasons: string[];
  signal: TradeSignal | null;
  risk: RiskDecision | null;
  triage: { sentiment: number; catalysts: string[]; hype: boolean; summary: string } | null;
  audit: NarrativeAudit | null;
  outcome: string | null;
  outcome_r: number | null;
  broker_order_id: string | null;
}

export interface Quote {
  last: number;
  prev_close: number;
  change_pct: number;
  as_of: string;
  stale: boolean; // saved price: the source did not answer
}

/** How long the user wants to hold an asset: it decides which round and which rules it follows. */
export type Holding = "daily" | "monthly" | "long";

export interface WatchlistItem {
  symbol: string;
  asset_class: string;
  name: string;
  exchange: string;
  currency: string;
  quote: Quote | null;
  last: SignalRecord | null;
  holding: Holding | null; // how long the user wants to hold it; null: not chosen yet
  paused?: boolean; // over the plan's limit: kept on the list, not scanned
}

export type Timeframe = "1h" | "1d" | "1w";

export type StrategyAction = "BUY" | "SELL" | "HOLD" | "WAIT";

export interface StrategyState {
  id: string;
  name: string;
  kind: string;
  action: StrategyAction;
  in_position: boolean;
  guidance: string;
  exit_level: number | null;
  entry_level: number | null;
  entry_ts: string | null;
  entry_price: number | null;
  ready: boolean;
  rules: string;
  evidence: string;
  source: string;
}

export interface Trigger {
  price: number;
  change: string;
  rule: string;
}

export interface Verdict {
  action: "BUY / HOLD" | "HOLD" | "WAIT" | "STAY OUT" | "N/A";
  headline: string;
  detail: string;
  today: string[];
  next_buy: Trigger | null;
  next_sell: Trigger | null;
  young?: boolean; // read from the short history of a new listing, not from the four rules
  scenarios: Scenario[];
}

/** Advice for one holding time; each line follows its own rule. */
export interface HoldingTime {
  period: "Days" | "Months" | "Long term";
  action: Advice | "BUY" | "SELL";
  text: string;
}

/** The long-term rule can also ask to keep only half. */
export type Advice = Verdict["action"] | "KEEP HALF";

/** Advice for months or years, decided at the last close of the month `as_of`. */
export interface LongerRule {
  action: Advice;
  as_of: string | null;
  text: string;
  lights: { on: boolean; text: string }[]; // empty: no lights needed, or not enough prices yet
}

/** The price where a move turns to sell: the level of its rules, not a forecast. */
export interface SellPrice {
  price: number | null; // null: `text` says why there is none
  change_pct: number | null;
  from: string | null; // first day on which it can happen; null: any daily close
  now: boolean; // the move is sell already
  text: string;
}

/** The close above which a move turns to buy; `from`: first day on which it can happen, null: any daily close. */
export interface BuyPrice {
  price: number;
  from: string | null;
}

/** A day on which a move turned: buy, sell, or keep only half. */
export interface PastMove {
  time: number;
  side: "BUY" | "SELL" | "HALF";
  price: number;
}

export interface Longer {
  monthly: LongerRule;
  long: LongerRule;
  suggested: Holding;
  next_check: string | null;
  first_move: string | null; // new assets: date of the first advice
}

export interface Scenario {
  case: "above" | "between" | "otherwise" | "below";
  price: number | null;
  change: string | null;
  rule: string | null;
  action_after: Verdict["action"];
  text: string;
}

export interface SignalEvent {
  time: number;
  side: "BUY" | "SELL";
  strategy: string;
  rule: string;
  price: number;
}

export interface YoungListing {
  sessions: number;
  listed: string;
  first_day: { open: number; high: number; low: number; close: number };
  high: number;
  high_date: string;
  low: number;
  low_date: string;
  position_pct: number | null;
  change_from_first_close_pct: number;
  ema10: number | null;
  ema20: number | null;
  atr: number;
  atr_pct: number;
  extension_atr: number | null;
  rules_ready: { id: string; name: string; bars: number; date: string | null }[];
}

/** Summary to read aloud, one entry per sentence. A part's `key` changes when it is worth hearing again. */
export interface BriefPart {
  key: string;
  sentences: string[];
}
export interface Brief {
  symbol: string;
  name: string; // the day part starts with "name: "
  day: BriefPart & { short: string };
  week: BriefPart | null; // null: only saved prices
  month: (BriefPart & { conflict: string | null }) | null;
}

export interface Strategies {
  bar_ts: string;
  stale: boolean; // from saved bars: the source did not answer
  estimated_days: string[]; // latest daily bars built from hourly prices
  close: number;
  verdict: Verdict;
  holding_times: HoldingTime[];
  vertical_rise: string | null; // warning after a rise of 50% or more in five days
  young: YoungListing | null; // fewer sessions than the slowest rule needs (e.g. a recent IPO)
  history_bars: number;
  long_count: number;
  ready_count: number;
  strategies: StrategyState[];
  events: SignalEvent[];
  moves: Record<Holding, PastMove[]>;
}

export interface AnalysisRow {
  symbol: string;
  asset_class: string;
  name: string;
  exchange: string;
  currency: string;
  error: string | null;
  bar_ts?: string;
  stale?: boolean;
  estimated_days?: string[];
  close?: number;
  verdict?: Verdict;
  holding_times?: HoldingTime[];
  longer?: Longer;
  sell_prices?: Record<Holding, SellPrice | null>;
  buy_prices?: Record<Holding, BuyPrice | null>;
  spark?: number[];
  history_bars?: number;
  long_count?: number;
  ready_count?: number;
  strategies?: Pick<StrategyState, "id" | "name" | "action" | "in_position" | "guidance" | "ready">[];
  /** Rule on trial (deep fall); not part of the advice. Null for crypto, indices and short histories. */
  test_signal?: { in_position: boolean; started: boolean; since: string | null; rsi: number } | null;
  /** Combined signal on trial, broad index funds only; not part of the advice. `share` of the planned amount, 0 to 1. */
  combined_test?: { share: number; text: string } | null;
  /** Dip trade on trial, five US assets only: its open order or trade. Null when there is none; not part of the advice. */
  dip_test?: string | null;
}

export interface BacktestStats {
  period: [string, string];
  return_pct: number;
  cagr_pct: number;
  max_drawdown_pct: number;
  sharpe: number | null;
  buy_hold_return_pct: number;
  buy_hold_cagr_pct: number;
  buy_hold_max_drawdown_pct: number;
  buy_hold_sharpe: number | null;
}

export interface StrategyBacktest extends BacktestStats {
  id: string;
  name: string;
  trades: number;
  open_trade: boolean;
  win_rate: number | null;
  exposure_pct: number;
  out_of_sample: BacktestStats | null; // last 30% of the bars, rules fixed in advance
}

export interface Alert {
  id: number;
  strategy: string;
  symbol: string;
  bar_ts: string;
  action: "BUY" | "SELL";
  price: number;
  guidance: string;
}

export interface PositionRow {
  id: number;
  symbol: string;
  name: string;
  currency: string;
  quantity: number;
  entry_price: number;
  opened_at: string | null;
  note: string;
  on_watchlist: boolean;
  last: number | null;
  cost: number;
  value: number | null;
  pnl: number | null;
  pnl_pct: number | null;
  action: Advice | null;
  advice: string;
  stop: number | null;
  plan: ExitPlan | null;
}

export interface AllocationRow {
  symbol: string;
  value: number;
  weight_pct: number;
  target_pct: number | null;
  drift_pp: number | null;
  status: "none" | "ok" | "over" | "under";
  text: string;
}

export interface Portfolio {
  positions: PositionRow[];
  totals: { currency: string; cost: number; value: number; pnl: number; pnl_pct: number | null }[];
  allocation: { base_currency: string; band_pp: number; total: number; rows: AllocationRow[] } | null;
  /** The same money in an S&P 500 fund bought on the same days; null without a position that has a buy date. */
  benchmark: {
    currency: string;
    invested: number;
    value: number;
    index_value: number;
    pct: number;
    index_pct: number;
    difference: number;
    left_out: number;
  } | null;
  /** false: keep/sell advice and exit plans are switched off (PERSONAL_ADVICE=false). */
  personal_advice: boolean;
}

/** Company health from its yearly SEC filing. Information only. */
export interface CompanyQuality {
  year_end: string;
  passed: number;
  known: number;
  checks: { text: string; ok: boolean }[];
  return_on_capital_pct: number | null;
  debt_pct: number | null;
  loss: boolean;
  price_to_profit: number | null;
}

/** The user's own pretend trades; amounts in `currency`, prices in the currency of the symbol. */
export interface Practice {
  /** Auto mode: the app trades by the moves the user follows. */
  auto: boolean;
  currency: string;
  start_value: number;
  cash: number;
  total: number;
  pnl: number;
  pnl_pct: number;
  cost_pct: number;
  holdings: {
    symbol: string;
    shares: number;
    currency: string;
    last: number | null;
    cost: number;
    value: number | null;
    pnl: number | null;
    pnl_pct: number | null;
  }[];
  trades: {
    id: number;
    symbol: string;
    side: "BUY" | "SELL";
    at: string;
    price: number;
    amount: number;
    reason: string | null; // null: made by hand
    result: number | null;
    result_pct: number | null;
  }[];
}

/** 1,000 of pretend money per asset and holding time, traded by the moves of the Game page. */
export interface Simulation {
  start_value: number;
  since: Record<Holding, string | null>;
  cost_pct: number;
  totals: { holding: Holding; currency: string; start: number; value: number; hold: number }[];
  accounts: { symbol: string; name: string; currency: string; results: Record<Holding, SimulatedAccount> }[];
  trades: {
    symbol: string;
    holding: Holding;
    side: "BUY" | "SELL";
    at: string;
    price: number;
    amount: number;
    reason: string;
    result_pct: number | null;
  }[];
}

export interface SimulatedAccount {
  state: "waiting" | "invested" | "half" | "cash";
  since: string | null;
  value: number | null;
  return_pct: number | null;
  hold_return_pct: number | null;
}

/** Well-known fund portfolios with pretend money, on trial. */
export interface ModelPortfolios {
  start: string | null;
  day: string | null;
  start_value: number;
  portfolios: {
    id: string;
    name: string;
    rule: string;
    value: number;
    return_pct: number;
    worst_pct: number;
    owns: { symbol: string; name: string; weight_pct: number }[];
    tested: { per_year_pct: number; worst_pct: number };
  }[];
}

export interface RegimeCheck {
  name: string;
  ok: boolean;
  text: string;
}

export interface MarketRegime {
  regime: "TAILWIND" | "MIXED" | "HEADWIND" | "UNKNOWN";
  text: string;
  checks: RegimeCheck[];
  index: {
    bar_ts: string;
    close: number;
    change_pct: number;
    sma50: number;
    sma200: number;
    above_sma200: boolean;
    dist_sma200_pct: number;
    rsi14: number;
    high_52w: number;
    drawdown_pct: number;
    atr_pct: number;
  } | null;
  vix: { value: number; change: number; label: string } | null;
  breadth: { ratio: number; above_sma50: boolean; change_20d_pct: number } | null;
  eurusd: { rate: number; change_1y_pct: number } | null;
  light: { green: boolean } | null; // 10/20-day light, for breakouts only
}

export interface Tranche {
  n: number;
  label: string;
  basis: string;
  price: number;
  low: number;
  high: number;
  share: number;
  status: "buy" | "wait" | "limit";
}

export interface BuyPlan {
  symbol: string;
  currency: string;
  index_only: boolean;
  results: AssetBackground["results"]; // only when the company reports within 14 days
  plan: {
    young: boolean; // new listing: two halves from the listing range instead of three thirds
    close: number;
    atr: number;
    atr_pct: number;
    volatility: "low" | "normal" | "high";
    sma200: number | null;
    high_52w: number;
    drawdown_pct: number;
    tranches: Tranche[];
    breakout: number;
    structural_stop: number;
    weekly_close: number;
    structure_broken: boolean;
    market_headwind: boolean;
    risk_pct: number;
    stop_distance_pct: number;
    max_position_pct: number | null;
    summary: string;
  } | null;
  currency_risk: { pair: string; rate: number; change_1y_pct: number; base: string; text: string } | null;
}

export interface ChartLevel {
  price: number;
  touches: number;
  last_touch: string;
  distance_pct: number;
}

export type ChartEventKind =
  | "breakout"
  | "breakdown"
  | "false_breakout"
  | "false_breakdown"
  | "sweep_high"
  | "sweep_low"
  | "bearish_divergence"
  | "bullish_divergence";

export interface ChartEvent {
  time: string;
  kind: ChartEventKind;
  level?: number;
  price: number;
  rsi?: [number, number];
}

export interface ChartRead {
  symbol: string;
  lang: string;
  commentary: string[];
  reading: {
    bar_ts: string;
    close: number;
    atr: number;
    rsi14: number;
    structure: "uptrend" | "downtrend" | "range" | "unclear";
    resistances: ChartLevel[];
    supports: ChartLevel[];
    range: { low: number; high: number; position_pct: number } | null;
    events: ChartEvent[];
  } | null;
}

export interface PatternPoint {
  time: string;
  price: number;
}

/** A named chart pattern. `up` and `down` are the closes that decide it: today's while it is open. */
export interface Pattern {
  id: string;
  name: string;
  candle: boolean;
  bias: 1 | 0 | -1;
  status: "forming" | "confirmed" | "failed" | "expired";
  direction: 1 | 0 | -1;
  start: string;
  end: string;
  decided: string | null;
  up: number;
  down: number;
  target: number | null;
  result: "target" | "stopped" | "open" | "none" | null;
  outline: PatternPoint[];
  lines: [PatternPoint, PatternPoint][];
}

export type PatternPeriod = "1h" | "1d" | "1M" | "1Y" | "All";
export type Patterns = Partial<Record<PatternPeriod, Pattern[]>>;

/** `saved_until`: last bar of each view that rests on saved prices, because the source did not answer in time. */
export interface SymbolPatterns {
  patterns: Patterns;
  saved_until: Partial<Record<PatternPeriod, string>>;
}

export interface PatternExample {
  symbol?: string;
  bars: { time: string; open: number; high: number; low: number; close: number }[];
  pattern: Pattern;
}

export interface PatternEntry {
  id: string;
  name: string;
  also: string;
  group: string;
  bias: 1 | 0 | -1;
  looks: string;
  confirm: string;
  cancel: string;
  stats: { cases: number; gain20: number; target?: number; ordinary?: number } | null;
  example: PatternExample;
}

export interface PatternLibrary {
  groups: Record<string, string>;
  entries: PatternEntry[];
}

export interface PatternRow {
  symbol: string;
  patterns: Patterns | null;
  saved_until: SymbolPatterns["saved_until"];
  error: string | null;
}

/** US recession and Fed check beside the patterns. `state` is null while its source gives no data. */
export interface PatternBackground {
  summary: string;
  parts: { key: "recession" | "warning" | "fed"; name: string; state: string | null; label: string; text: string; past: string | null }[];
}

export interface PositionIn {
  symbol: string;
  quantity: number;
  entry_price: number;
  opened_at?: string | null;
}

export interface Check {
  rule: string;
  ok: boolean;
  detail: string;
}

export interface MarketEvent {
  date: string;
  time: string | null;
  kind: "quad_witching" | "opex" | "holiday" | "early_close" | "fed" | "cpi" | "jobs" | "earnings" | "share_release" | "crypto_expiry";
  title: string;
  impact: "high" | "medium" | "low";
  scope: string;
  symbol: string | null;
  what: string;
  todo: string;
  confirmed: boolean; // false: an estimated date that can still move
}

export interface MarketMood {
  parts: { key: string; name: string; level: "low" | "normal" | "high" | null; text: string; date: string | null }[];
  extreme_fear: { in_position: boolean; bars: number; vix: number } | null;
  news_score: { days: number; since: string | null };
}

/** Next company results and what is known about a large recent move of one asset. */
export interface AssetBackground {
  results: { date: string; text: string; size: string | null } | null;
  move: {
    date: string;
    move_pct: number;
    times_normal: number;
    text: string;
    headlines: { headline: string; url: string | null }[];
  } | null;
}

export interface NewsItem {
  headline: string;
  source: string | null;
  url: string | null;
  datetime: string | null;
  tone: NewsTone;
  reaction?: string; // what the price did after it, only on the chart
}

/** Is the headline good or bad for this asset? Rule-based, no AI. `event`: more than a report of a price move. */
export interface NewsTone {
  mark: "good" | "bad" | "neutral";
  tag: string | null;
  event: boolean;
  /** Set by the user, in place of the mark of the app. */
  manual?: boolean;
}

/** What the marked headlines of the last days say together. Not part of the advice. */
export interface NewsSignal {
  signal: "GOOD" | "BAD" | "MIXED" | "NONE";
  days: number;
  good: number;
  bad: number;
  headlines: NewsItem[];
}

export interface SmartAlert {
  id: number;
  kind: "STOP" | "TARGET" | "VERDICT" | "EARNINGS" | "GAP" | "EVENT" | "REBALANCE";
  severity: "action" | "warn" | "info";
  symbol: string | null;
  title: string;
  body: string;
  created_at: string;
}

export interface ExitPlan {
  atr: number;
  initial_stop: number;
  trailing_stop: number;
  stop: number;
  target_1: number;
  target_2: number;
  rule_exit: number | null;
  r_multiple: number;
  reached_target_1: boolean;
  action: "SELL" | "TAKE PROFIT" | "HOLD";
  text: string;
}

export interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  fx: number; // multiplier applied to convert from the symbol's own currency
  estimated: boolean; // daily candle built from hourly prices, the real one has not arrived
  ema20: number | null;
  ema50: number | null;
  ema200: number | null;
  sma50: number | null;
  sma200: number | null;
  bb_upper: number | null;
  bb_mid: number | null;
  bb_lower: number | null;
  rsi14: number | null;
  macd: number | null;
  macd_signal: number | null;
  macd_hist: number | null;
}

export interface Metrics {
  trades: number;
  win_rate: number | null;
  profit_factor: number | null;
  expectancy_r: number | null;
  total_r: number;
  max_drawdown_r: number;
}

export interface Performance {
  signals: Metrics;
  vetoed_hypothetical: Metrics;
  status_counts: Record<string, number>;
  cloud_spend_month_usd: number;
  cloud_budget_usd: number;
}

export interface PaperTrade {
  strategy: string;
  strategy_name: string;
  symbol: string;
  entry_date: string;
  entry_price: number;
  entry_given_at: string | null;
  exit_date: string | null;
  exit_given_at: string | null;
  exit_price: number | null;
  open: boolean;
  return_pct: number | null;
}

export interface PaperSummary {
  strategy: string;
  strategy_name: string;
  closed: number;
  open: number;
  win_rate: number | null;
  avg_return_pct: number | null;
  total_return_pct: number;
}

export interface TrackSignal {
  symbol: string;
  action: "LONG" | "SHORT";
  bar_ts: string;
  given_at: string;
  entry_zone: [number, number] | null;
  stop_loss: number | null;
  take_profit_1: number | null;
  take_profit_2: number | null;
  outcome: string | null;
  r: number | null;
}

export interface TrackRecord {
  since: string | null;
  strategies: PaperSummary[];
  trades: PaperTrade[];
  playbook: Metrics;
  signals: TrackSignal[];
}

export interface PaperRecord {
  trades: PaperTrade[];
  summary: PaperSummary[];
}

/** Price sources by name ("stock", "crypto"). */
export type DataStatus = Record<string, { ok: boolean; saved_until: string | null }>;

export interface PublicConfig {
  data_mode: string;
  paper_trading: boolean;
  setups: boolean; // the market scan is on
  today?: string;
}

/** A setup on trial, found by the daily scan of US stocks, with its pretend trade. */
export interface Setup {
  id: number;
  kind: "base" | "breakout" | "pivot";
  symbol: string;
  name: string;
  day: string;
  close: number;
  level: number | null; // high of the base
  range_pct: number;
  volume: number | null; // times the 50-day average
  gap_pct: number | null;
  light: boolean | null;
  note: string | null;
  spark: number[];
  entry_day: string | null;
  entry: number | null;
  stop: number | null;
  part_sold: boolean;
  closed: boolean;
  last_day: string | null;
  result_pct: number | null;
  result_r: number | null;
}

export interface SetupResult {
  kind: string;
  name: string;
  control: boolean; // random stocks of the same days
  closed: number;
  open: number;
  win_rate: number | null;
  average_r: number | null;
}

export interface Setups {
  scan: { day: string; stocks: number; light: boolean | null } | null;
  bases: Setup[];
  found: Setup[];
  trades: Setup[];
  results: SetupResult[];
  target: number;
}

export type DrawingKind = "hline" | "ray" | "vline" | "trend";
export interface DrawPoint {
  time: number; // UTC epoch seconds
  price: number; // in the symbol's own currency
}
export interface Drawing {
  id: number;
  symbol: string;
  timeframe: Timeframe | null; // null: horizontal line, shown on every timeframe
  kind: DrawingKind;
  points: DrawPoint[];
  color: string;
}

export const SIGNED_OUT_EVENT = "traderz:signed-out";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...init });
  // The session ended (expired or signed out in another tab): show the sign-in page again.
  if (res.status === 401 && !path.startsWith("/api/auth/")) window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const d = body.detail;
    // FastAPI validation errors are a list; show the first message in plain words.
    throw new Error(Array.isArray(d) ? String(d[0]?.msg ?? "Check the form").replace(/^Value error, /, "") : (d ?? `${res.status} ${res.statusText}`));
  }
  return res.json();
}

export interface PlanLimits {
  plan: string;
  label: string;
  symbols: number;
  crypto: boolean;
}

export interface Account {
  auth_mode: "off" | "on";
  email?: string;
  role?: string;
  plan?: string;
  limits?: PlanLimits;
}

export interface AdminUser {
  id: number;
  email: string;
  role: string;
  plan: string;
  disabled: boolean;
  verified: boolean;
  created_at: string;
  last_login_at: string | null;
  symbols: number;
}

async function send(path: string, body?: unknown): Promise<string> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    // FastAPI validation errors are a list; show the first message in plain words.
    throw new Error(Array.isArray(d) ? String(d[0]?.msg ?? "Check the form").replace(/^Value error, /, "") : (d ?? `${res.status} ${res.statusText}`));
  }
  return data.detail ?? "";
}

export const auth = {
  me: async (): Promise<Account | null> => {
    const res = await fetch("/api/auth/me");
    if (res.status === 401) return null;
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json();
  },
  register: (email: string, password: string, accept_terms: boolean) =>
    send("/api/auth/register", { email, password, accept_terms }),
  verify: (token: string) => send("/api/auth/verify", { token }),
  login: (email: string, password: string) => send("/api/auth/login", { email, password }),
  logout: () => send("/api/auth/logout"),
  resetRequest: (email: string) => send("/api/auth/reset-request", { email }),
  reset: (token: string, password: string) => send("/api/auth/reset", { token, password }),
};

export interface LegalPage {
  name: string;
  title: string;
  draft: string;
  markdown: string;
}

export interface NoticeReceipt {
  id: number;
  kind: "cancel" | "withdraw";
  received_at: string;
  title: string;
  text: string;
}

export interface ContractNotice {
  id: number;
  kind: "cancel" | "withdraw";
  name: string;
  email: string;
  contract: string;
  cancel_type: string | null;
  reason: string | null;
  effective: string | null;
  has_account: boolean;
  received_at: string;
}

export const legal = {
  page: (name: string) => request<LegalPage>(`/api/legal/page/${encodeURIComponent(name)}`),
  cancel: (body: { name: string; email: string; contract: string; cancel_type: string; reason?: string; effective?: string }) =>
    request<NoticeReceipt>("/api/legal/cancel", { method: "POST", body: JSON.stringify(body) }),
  withdraw: (body: { name: string; email: string; contract: string }) =>
    request<NoticeReceipt>("/api/legal/withdraw", { method: "POST", body: JSON.stringify(body) }),
};

export const account = {
  exportUrl: "/api/account/export",
  remove: (password: string) => send("/api/account/delete", { password }),
};

export const admin = {
  notices: () => request<ContractNotice[]>("/api/admin/notices"),
  users: () => request<AdminUser[]>("/api/admin/users"),
  update: (id: number, change: { plan?: string; disabled?: boolean }) =>
    request<AdminUser>(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(change) }),
};

export const api = {
  config: () => request<PublicConfig>("/api/config"),
  dataStatus: () => request<DataStatus>("/api/data-status"),
  watchlist: () => request<WatchlistItem[]>("/api/watchlist"),
  addSymbol: (symbol: string, asset_class?: string, name?: string) =>
    request<{ symbol: string }>("/api/watchlist", { method: "POST", body: JSON.stringify({ symbol, asset_class, name }) }),
  removeSymbol: (symbol: string) =>
    request<{ removed: string }>(`/api/watchlist/${encodeURIComponent(symbol)}`, { method: "DELETE" }),
  setHolding: (symbol: string, holding: Holding) =>
    request<{ symbol: string }>("/api/holding-time", { method: "PUT", body: JSON.stringify({ symbol, holding }) }),
  signals: () => request<SignalRecord[]>("/api/signals?status=LONG&status=SHORT&status=VETOED&limit=50"),
  candles: (symbol: string, timeframe: Timeframe, limit: number, currency?: string) =>
    request<Candle[]>(
      `/api/candles?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}&limit=${limit}${currency ? `&currency=${currency}` : ""}`,
    ),
  checks: (symbol: string) =>
    request<{ bar_ts: string; checks: Check[] }>(`/api/checks?symbol=${encodeURIComponent(symbol)}`),
  strategies: (symbol: string) => request<Strategies>(`/api/strategies?symbol=${encodeURIComponent(symbol)}`),
  strategyBacktest: (symbol: string) =>
    request<{ symbol: string; cost_bps_per_side: number; results: StrategyBacktest[]; note: string | null }>(
      `/api/strategies/backtest?symbol=${encodeURIComponent(symbol)}`,
    ),
  positions: () => request<Portfolio>("/api/positions"),
  addPosition: (p: PositionIn) =>
    request<PositionRow>("/api/positions", { method: "POST", body: JSON.stringify(p) }),
  deletePosition: async (id: number) => {
    const res = await fetch(`/api/positions/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  },
  drawings: (symbol: string, timeframe: Timeframe) =>
    request<Drawing[]>(`/api/drawings?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}`),
  addDrawing: (d: Omit<Drawing, "id" | "timeframe"> & { timeframe: Timeframe }) =>
    request<Drawing>("/api/drawings", { method: "POST", body: JSON.stringify(d) }),
  updateDrawing: (id: number, d: Partial<Pick<Drawing, "points" | "color">>) =>
    request<Drawing>(`/api/drawings/${id}`, { method: "PUT", body: JSON.stringify(d) }),
  deleteDrawing: async (id: number) => {
    const res = await fetch(`/api/drawings/${id}`, { method: "DELETE" });
    if (!res.ok && res.status !== 404) throw new Error(`${res.status} ${res.statusText}`);
  },
  analysis: () => request<AnalysisRow[]>("/api/analysis"),
  setups: () => request<Setups>("/api/setups"),
  practice: () => request<Practice>("/api/practice"),
  practiceTrade: (t: { symbol: string; side: "BUY"; amount: number } | { symbol: string; side: "SELL"; share: number }) =>
    request<Practice>("/api/practice/trades", { method: "POST", body: JSON.stringify(t) }),
  practiceAuto: (on: boolean) => request<Practice>("/api/practice/auto", { method: "PUT", body: JSON.stringify({ on }) }),
  simulation: () => request<Simulation>("/api/simulation"),
  modelPortfolios: () => request<ModelPortfolios>("/api/model-portfolios"),
  quality: (symbol: string) => request<{ company: CompanyQuality | null }>(`/api/quality?symbol=${encodeURIComponent(symbol)}`),
  regime: () => request<MarketRegime>("/api/regime"),
  mood: () => request<MarketMood>("/api/mood"),
  background: (symbol: string) => request<AssetBackground>(`/api/background?symbol=${encodeURIComponent(symbol)}`),
  chartRead: (symbol: string) => request<ChartRead>(`/api/chart-read?symbol=${encodeURIComponent(symbol)}`),
  /** Hour, day, month and year at once; All separately, because it loads the whole history. */
  patterns: (symbol: string, all = false) =>
    request<SymbolPatterns>(`/api/patterns?symbol=${encodeURIComponent(symbol)}${all ? "&period=All" : ""}`),
  watchlistPatterns: () => request<PatternRow[]>("/api/patterns/watchlist"),
  patternBackground: () => request<PatternBackground>("/api/patterns/background"),
  patternLibrary: () => request<PatternLibrary>("/api/patterns/library"),
  patternExamples: (id: string) => request<PatternExample[]>(`/api/patterns/library/${id}/examples`),
  brief: (symbol: string) => request<Brief>(`/api/brief?symbol=${encodeURIComponent(symbol)}`),
  buyPlan: (symbol: string) => request<BuyPlan>(`/api/buy-plan?symbol=${encodeURIComponent(symbol)}`),
  setTarget: (symbol: string, weight_pct: number | null) =>
    request<{ symbol: string; weight_pct: number | null }>("/api/targets", {
      method: "PUT",
      body: JSON.stringify({ symbol, weight_pct }),
    }),
  alerts: () => request<Alert[]>("/api/alerts?limit=50"),
  smartAlerts: () => request<SmartAlert[]>("/api/smart-alerts?limit=50"),
  events: (days = 30) => request<MarketEvent[]>(`/api/events?days=${days}`),
  /** Good and bad news over time, oldest first, for the dots on the chart. */
  chartNews: (symbol: string) => request<NewsItem[]>(`/api/chart-news?symbol=${encodeURIComponent(symbol)}`),
  /** Coming events that matter for the symbol, nearest first, for the dots after the last candle. */
  chartEvents: (symbol: string) => request<MarketEvent[]>(`/api/chart-events?symbol=${encodeURIComponent(symbol)}`),
  /** `mark` null: back to the mark of the app. */
  setNewsMark: (symbol: string, headline: string, mark: NewsTone["mark"] | null) =>
    request<unknown>("/api/news-marks", { method: "PUT", body: JSON.stringify({ symbol, headline, mark }) }),
  /** Per symbol; null when no news source answered. */
  newsSignals: (symbol?: string) =>
    request<Record<string, NewsSignal | null>>(`/api/news-signals${symbol ? `?symbol=${encodeURIComponent(symbol)}` : ""}`),
  news: (symbol: string) => request<NewsItem[]>(`/api/news?symbol=${encodeURIComponent(symbol)}`),
  scan: () => request<SignalRecord[]>("/api/scan", { method: "POST", body: "{}" }),
  paperOrder: (id: number) => request<{ order_id: string }>(`/api/signals/${id}/paper-order`, { method: "POST" }),
  performance: () => request<Performance>("/api/performance"),
  paper: () => request<PaperRecord>("/api/paper"),
  trackRecord: () => request<TrackRecord>("/api/track-record"),
};

export type LiveEvent =
  | { type: "alert"; data: Alert }
  | { type: "signal"; data: SignalRecord }
  | { type: "smart_alert"; data: SmartAlert }
  | { type: "outcomes" | "watchlist" };

export function subscribe(
  onMessage: (event: LiveEvent | null) => void,
  onStatus: (connected: boolean) => void = () => {},
): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  const connect = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/ws`);
    ws.onopen = () => onStatus(true);
    ws.onmessage = (m) => {
      let event: LiveEvent | null = null;
      try {
        event = JSON.parse(m.data);
      } catch {
        /* non-JSON keepalive: still refresh */
      }
      onMessage(event);
    };
    ws.onclose = () => {
      onStatus(false);
      if (!closed) setTimeout(connect, 2000);
    };
  };
  connect();
  return () => {
    closed = true;
    ws?.close();
  };
}
