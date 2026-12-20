# Traderz — AI Stock, ETF & Crypto Signal Engine (Architecture v3)

Signal platform for US stocks, ETFs and crypto. Python computes every number and every trade decision.
LLMs only read text (news, filings, transcripts) and return structured, logged, measurable opinions.

> v3 is a review of the v2.0 plan. All versions, prices and model specs were checked on 2026-12-17.
> Section 9 lists what changed from v2.0 and why. Section 10 lists the implementation status.

---

## 1. Core principles

1. **Data first.** OHLCV in, indicators calculated in Python. No LLM reads charts or calculates prices.
2. **Deterministic decisions.** The playbook (section 5) is code, not a prompt. The same data always produces
   the same signal. This makes it backtestable, which an LLM judge is not (it has seen historical prices in training).
3. **LLMs are advisors with a veto input, not deciders.** Their output is a typed score (`NarrativeAudit`).
   The risk engine decides what to do with it.
4. **Cheap by default.** Local model for routine text triage. Cloud model only for rare high-signal events, under a monthly budget cap.
5. **Measure everything.** Every signal, audit and outcome is stored, so each component (incl. the LLM veto) can be proven useful or removed.

---

## 2. Technology stack

| Layer | Technology | Notes (verified 2026-12-17) |
| :--- | :--- | :--- |
| Backend | Python 3.12+, FastAPI, Pydantic v2, pydantic-settings | REST + WebSocket + TradingView webhook. |
| Orchestration | Plain async Python functions + APScheduler 3.x | The pipeline is linear with one branch. LangGraph adds nothing here. |
| Indicators | `pandas` + `numpy` (own ~50-line module) | `pandas-ta` latest is a beta pre-release (0.4.71b0, Sep 2025, one maintainer). EMA/RSI/ATR/VWAP/RVOL are trivial to own and test. |
| S/R detection | `scipy.signal.find_peaks` on swing highs/lows | |
| Market calendar | `exchange-calendars` | US hours in `America/New_York`. "15:30–22:00 CET" is wrong ~3 weeks/year (US/EU DST switch on different dates) and ignores holidays/half days. |
| Stock/ETF data | **Personal:** Alpaca Algo Trader Plus ($99/mo, all US exchanges) or Massive (ex-Polygon.io; Stocks Starter $29, Developer $79, Advanced $199). **Dev only:** yfinance. | Alpaca free tier is IEX-only, a small share of total volume, so **RVOL on free data is distorted**. Use full-market volume for RVOL. |
| Crypto data | `ccxt` (exchange OHLCV, e.g. Kraken/Binance/Coinbase) | Free public endpoints. 24/7 market, no SEC filings. |
| News / calendar | Finnhub (free: ~60 calls/min, **personal non-commercial only**) | Paid plan needed once monetised. Economic-calendar endpoint tier not verified. |
| Filings & insiders | SEC EDGAR (10-K, 10-Q, 8-K, Form 4) | Free; SEC requires a descriptive `User-Agent` and ≤10 req/s. |
| Local LLM (RTX 5090, 32 GB) | **Qwen3.8-27B** (dense, Apache-2.0, 262k native ctx) via vLLM or llama.cpp, OpenAI-compatible API | One model for triage and summaries. Alternative: Inkling 2 Mini (26.4B MoE, 5.4B active, ~20 GB NVFP4/MXFP8, Apache-2.0, released 2026-11-20). The two cannot sit in 32 GB together. Qwen3.6 is superseded by 3.8. |
| Cloud LLM (narrative audit) | **Default: Anthropic Opus 5.5** (`claude-opus-5-5`, `AUDIT_PROVIDER=anthropic`). Alternative: **GPT-6.3 Astra** (`gpt-6.3-astra`, `AUDIT_PROVIDER=openai`) | Opus 5.5: 1M ctx, $4 in / $0.20 cache read / $20 out per 1M tokens, structured outputs, server-side refusal fallback. Astra: 1.05M ctx, $8 / $0.40 / $40; **above 272k input the whole request costs $16 / $60**. |
| Database | PostgreSQL 17 (single instance) | Dedup via unique key `(symbol, timeframe, bar_ts)`. Add TimescaleDB/Redis only when a measured need appears. |
| Frontend | Vite + React + TypeScript + Lightweight Charts v5.4 | FastAPI is already the backend, so Next.js SSR is not needed. Keep the TradingView attribution logo (`attributionLogo`, on by default). |
| Alerts / execution | Telegram Bot API; Alpaca **paper** trading | Live execution only for your own account. |

---

## 3. Pipeline

```text
[APScheduler: stocks on bar close in NYSE hours | crypto 24/7]   [TradingView webhook]
                         └──────────────┬──────────────┘
                                        ▼
 1. Ingest           OHLCV (Alpaca/Massive | ccxt) + news (Finnhub) + EDGAR (stocks only)
 2. Dedup            INSERT ... ON CONFLICT (symbol, timeframe, bar_ts) DO NOTHING -> stop if exists
 3. Features         EMA20/50/200, RSI14, ATR14, VWAP, RVOL, swing S/R          (Python, 0 VRAM)
 4. Playbook         Deterministic rules from section 5 -> candidate LONG/SHORT or NO_TRADE
                     NO_TRADE -> log and stop (most bars end here)
 5. Text triage      Local Qwen3.8-27B: dedupe/summarise news, tag catalysts, hype flag (JSON)
 6. Forensic audit   Cloud model (Opus 5.5 default), ONLY if: earnings/8-K/10-K in last 48h, RVOL >= 2.0,
   (optional)        or price-vs-news divergence -> NarrativeAudit (structured output)
                     Respects MONTHLY_CLOUD_BUDGET_USD; non-urgent filings go via Batch API
 7. Risk engine      Veto, stop distance, R:R, position size                    (Python)
 8. Output           Postgres + WebSocket to dashboard | Telegram ticket | optional Alpaca paper order
 9. Outcome tracker  Marks each signal TP1/TP2/SL/expired from later bars -> metrics
```

Key change vs v2.0: the playbook runs **before** any LLM, so LLMs are only called on the few bars that already
qualify. That cuts local and cloud calls by an order of magnitude.

---

## 4. Repository structure

```text
Traderz/
├── ARCHITECTURE.md · MONETIZATION.md · README.md
├── docker-compose.yml               # PostgreSQL only
├── .env.example
├── .env.example
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  # FastAPI: /health, /signals, /webhook/tradingview, /ws
│   │   ├── config.py                # Settings from .env: risk limits, watchlist, model endpoints, budget
│   │   ├── core/
│   │   │   ├── indicators.py        # EMA, RSI, ATR, VWAP, RVOL, swing S/R
│   │   │   ├── playbook.py          # Deterministic rules (section 5)
│   │   │   └── risk_engine.py       # Veto, ATR stop check, R:R, position size
│   │   ├── services/
│   │   │   ├── market_provider.py   # Alpaca/Massive (stocks), ccxt (crypto), yfinance (dev)
│   │   │   ├── news_provider.py     # Finnhub news + earnings calendar
│   │   │   ├── sec_collector.py     # EDGAR filings + Form 4
│   │   │   └── telegram_notifier.py
│   │   ├── agents/
│   │   │   ├── llm_client.py        # One OpenAI-compatible client for local and cloud
│   │   │   ├── triage.py            # Local model: news summary + catalyst tags
│   │   │   ├── forensic_auditor.py  # Opus 5.5 / GPT-6.3 Astra, gated + budgeted
│   │   │   └── prompts.py
│   │   ├── schemas/
│   │   │   ├── trade_signal.py
│   │   │   └── narrative_audit.py
│   │   └── db/models.py             # signals, audits, outcomes
│   ├── docs/playbook.md             # Human-readable version of playbook.py
│   └── tests/
└── frontend/                        # Phase 4: Vite + React + Lightweight Charts
```

---

## 5. Playbook (implemented in `core/playbook.py`)

| Rule | Condition |
| :--- | :--- |
| Daily bias | LONG only if 1D close > EMA200 and structure HH/HL. SHORT inverse (**stocks/ETFs only; crypto spot is LONG-only**). |
| Entry location | 1H/15m pullback into EMA20, EMA50, VWAP or swing S/R. |
| Volume | Pullback RVOL < 1.0; trigger candle RVOL >= 1.5. Otherwise NO_TRADE. |
| Anti-FOMO | NO_TRADE if `abs(close - EMA20) > 2.0 * ATR14`. |
| Events (stocks) | No new entries if earnings < 48h or CPI/FOMC/NFP < 4h. |
| Events (crypto) | No new entries if CPI/FOMC < 4h. |
| Narrative gate | Veto LONG if `manipulation_risk >= 7` or divergence `EUPHORIA_NO_VOLUME`. |
| Asymmetry | R:R to TP1 >= 2.5, stop >= 0.5 × ATR14 from entry, levels anchored to real S/R. |
| Sizing | Max 1% account risk per trade; crypto qty may be fractional, stocks floored to whole shares (or fractional if broker allows). |

Every threshold lives in `config.py`, so the backtest can vary it.

### 5.1 Daily technical-analysis strategies (`core/strategies.py`)

Independent of the hourly playbook, four long/flat strategies run on closed daily bars. Each is a deterministic state
machine; the same code gives the live state (BUY / SELL / HOLD / WAIT with the price that changes it), the stored alerts
(`strategy_alerts`, one per strategy, symbol and bar) and the backtest (`/api/strategies/backtest`, `--strategies`).

| Strategy | Entry | Exit | Evidence |
| :--- | :--- | :--- | :--- |
| Trend filter | close > SMA200 | close < SMA200 | Faber 2007/2018: similar return, much lower drawdown |
| Time-series momentum | month end, 12-month return > 0 | month end, return < 0 | Hurst, Ooi & Pedersen 2017 (diversified futures) |
| Donchian 55/20 | close > prior 55-day high | close < prior 20-day low or 2x ATR stop | Turtle rules; weak on stock indices after costs |
| RSI(2) pullback | above SMA200 and RSI(2) <= 5 | close > SMA5 | Connors; edge has weakened |

Data-snooping-corrected studies (Zarrabi et al. 2023, 6,406 rules, 41 indices) find no persistent edge for simple
rules on stock indices after costs, so the UI shows each strategy's backtest per symbol and how many agree.

---

## 6. Contracts

See `backend/app/schemas/`. Changes vs v2.0:

- One language for all identifiers (English): `NO_TRADE`, `manipulation_risk`, `playbook.md`.
- `TradeSignal` adds `asset_class`, `timeframe`, `bar_ts`, `created_at`, and validators: entry zone ordered,
  stop below entry for LONG (above for SHORT), TP1 < TP2 in trade direction. Invalid levels fail at parse time.
- Position size is **not** in `TradeSignal`; it is a separate `RiskDecision` from the risk engine, so the LLM can never set it.
- `NarrativeAudit.red_flags[].source_url` is required, so every contradiction is traceable.

---

## 7. Dashboard (Phase 4)

Left watchlist with last price, day change and status badges (`NO TRADE`, `LONG`, `SHORT`, `VETOED: NARRATIVE`,
`BLOCKED: EVENT`). The watchlist is editable in the UI (table `watchlist_items`, seeded once from the `WATCHLIST_*`
settings; a new ticker is accepted only if daily bars load; removing one keeps its signal and alert history). Strategy
alerts can also raise browser desktop notifications (opt-in per browser, delivered over the WebSocket). Centre chart
(1h/1d) with EMA20/EMA200 overlays and entry band / SL / TP1 / TP2 price lines, and under it the **daily
technical-analysis strategies** (§5.1) for the selected symbol. The chart defaults to daily bars and draws each rule's
past BUY/SELL closes as arrows (`events` in `/api/strategies`, one rule at a time) plus the verdict's next buy/sell
levels; the verdict carries `scenarios`, a preview of what the next daily close can change. Chart tools: a measure tool
(A to B change, bars, days), selectable indicators (`/api/candles` returns EMA 20/50/200, SMA 50/200, Bollinger 20/2,
RSI 14, MACD 12/26/9, warmed up) and a USD/EUR switch (`currency=` converts OHLC with each day's EUR/USD rate from
`services/fx.py`; `fx` per bar is the factor applied).
Drawings: horizontal line, horizontal ray, trend line and vertical line, drawn with mouse or touch, selectable, draggable,
recolorable and deletable (`frontend/src/chart/`, a Lightweight Charts series primitive). Stored in the `drawings` table
via `/api/drawings` (GET by symbol + timeframe, POST, PUT, DELETE): points are UTC seconds and prices in the symbol's own
currency; horizontal lines have no timeframe and show on 1h and 1d, the others belong to the chart they were drawn on.
Events and alerts: `services/events.py` builds a key-free market calendar (`/api/events`: monthly opex and quarterly
quad witching + index rebalance from the NYSE calendar, NYSE/Xetra holidays and early closes from exchange_calendars,
FOMC decisions from the Fed's 2026-27 schedule, earnings via yfinance or Finnhub). `/api/news` gives headlines
(Finnhub with a key, else yfinance). `core/exit_plan.py` adds stop (2 ATR), targets (2R/3R) and a chandelier trailing
stop (3 ATR) to each position. `services/smart_alerts.py` runs after every scan and stores deduplicated alerts
(`smart_alerts` table, `/api/smart-alerts`, websocket `smart_alert`, Telegram): STOP, TARGET, VERDICT change
(`verdict_state` table), EARNINGS of held stocks, GAP >= 3 %, and high-impact EVENT today/tomorrow. Right panel with ticket, risk
numbers, 3 failure reasons, **playbook checks** (each gate pass/fail with its value, from `/api/checks`, so a NO_TRADE
explains what is missing) and the narrative audit. Left column also has the **strategy alert** feed. An **Analysis**
tab (`/api/analysis`) shows every symbol's strategy states and consensus in one table. A **Portfolio** tab (`/api/positions`, table
`positions`) stores what the user owns and shows value, profit/loss per currency and keep/sell advice from the same
verdict, plus the close that would turn the rules negative. A **Guide** tab documents every feature and a
first-run **tour** walks through the screen (restartable from the header). Non-US listings use their own exchange
calendar (`.DE` = Xetra, EUR quotes); indices (`^GSPC`) are reference-only (no paper orders); symbols with less than
200 daily bars (recent IPOs) show N/A instead of a strategy state. A **performance tab** (strategy backtests vs. buy and hold per symbol; win rate, profit
factor, expectancy in R, max drawdown, veto hit rate) because that is what proves the system works. Times follow the
viewer's time zone.

---

## 8. Roadmap

| Phase | Scope | Exit criterion |
| :--- | :--- | :--- |
| 1. Data & math | Providers, indicators, playbook, risk engine, tests | Indicators match a reference (e.g. TradingView) on 3 symbols; tests green. |
| 2. Backtest | Run playbook over 2–5 years of history, walk-forward, fees + slippage | Positive expectancy out-of-sample vs buy-and-hold. If not, fix rules before adding any LLM. |
| 3. Shadow mode + local LLM | Live scheduler, Postgres logging, Qwen3.8 triage, Telegram alerts | 4+ weeks running without manual fixes. |
| 4. Forensic auditor | Cloud audit (Opus 5.5 default) behind triggers and budget cap | Show that vetoed trades performed worse than non-vetoed ones. Otherwise drop the veto. |
| 5. Dashboard + paper trading | React UI, Alpaca paper orders | **≥ 200 paper trades** or 3+ months before any live money. 50 signals are too few to tell skill from luck. |

---

## 9. What changed from v2.0 and why

| v2.0 | v3 | Why |
| :--- | :--- | :--- |
| LLM "Signal Judge" (Qwen3.8) decides entries | Deterministic `playbook.py` | Reproducible, backtestable, no lookahead from model training data, zero VRAM. |
| 3 local models + VRAM swapping | 1 local model (Qwen3.8-27B) | Swapping costs load time; Qwen3.6 superseded; Inkling 2 Mini (~20 GB) + Qwen 27B don't fit together. |
| LangGraph | Plain functions | Linear pipeline, one branch. Less code and fewer dependencies. |
| TimescaleDB + Redis | Postgres only | Signal volume is tiny; dedup is a unique constraint. |
| Next.js | Vite + React | No SSR needed; FastAPI serves the API. |
| `pandas-ta` | Own indicator module | Dependency is a beta pre-release. |
| Fixed CET hours | Exchange calendar | DST mismatch, holidays, half days. |
| Free data (yfinance / IEX) | Full-market volume feed | RVOL is the core filter and is wrong on partial volume. |
| Stocks/ETFs only | + Crypto via ccxt | Project goal. 24/7 scheduling, LONG-only spot, no SEC step. |
| Paper trade 50 signals | Backtest first, then ≥ 200 paper trades | Statistical significance. |
| No cloud cost control | Trigger gate + monthly budget + Batch API + prompt caching | Opus 5.5 output is $20/1M, Astra $40/1M; Astra doubles above 272k input tokens. |
| Spanish/English mix | English identifiers | Consistency. |

### Cloud cost estimate (assumptions marked)

- One 10-K audit, ~80k input tokens (assumption) + ~3k output: Opus 5.5 ≈ **$0.38**; GPT-6.3 Astra ≈ $0.76.
- 8-K / news audit, ~15k in + 2k out: Opus 5.5 ≈ **$0.10**; Astra ≈ $0.20.
- With Astra keep inputs under 272k tokens per request, or the price doubles.

### Open points

- "Lie detection" / `manipulation_risk` is an unvalidated LLM opinion. Treat it as a hypothesis until Phase 4 data proves it.
- Shorting stocks needs margin/borrow; Alpaca paper allows it, your real broker may not.
- Finnhub economic-calendar availability on the free tier is unverified.

---

## 10. Implementation status

| Area | Status |
| :--- | :--- |
| Indicators, playbook, risk engine, outcome simulation | Done |
| Data: Alpaca (stocks/ETFs, regular hours via NYSE calendar), ccxt (crypto), yfinance (dev), demo mode | Done |
| Finnhub news + earnings, SEC EDGAR filings | Done (needs keys / User-Agent) |
| Macro calendar | Manual list `MACRO_EVENTS` (Finnhub economic calendar tier unverified) |
| Backtest CLI | Done (exit at TP1 or SL; TP2 not simulated) |
| Pipeline, Postgres, dedup, scheduler, Telegram, WebSocket | Done |
| Local LLM triage (OpenAI-compatible) | Done, disabled for now (`LOCAL_LLM_ENABLED=false`) while the GPUs are busy |
| Narrative auditor with triggers + monthly budget | Done. Default `AUDIT_PROVIDER=simulated` (rule-based stand-in, no API call); `anthropic` (Opus 5.5) or `openai` (GPT-6.3 Astra) for real audits |
| Dashboard, performance tab, Alpaca paper bracket orders | Done |
| Playwright UI + API tests (demo mode) | Done |
| Market regime (`services/regime.py`, `/api/regime`), staged buy plan (`core/buy_plan.py`, `/api/buy-plan`), target weights + rebalance band (`target_weights`, `PUT /api/targets`, REBALANCE alerts) | Done. Levels are computed from prices daily, never typed in. Breadth = RSP/SPY vs its 50-day average (proxy for % of members above SMA50). |
| Chart reading (`core/chart_read.py`, `core/chart_commentary.py`, `/api/chart-read`) | Done. Swing points (find_peaks, prominence ≥ 1 ATR) clustered within 0.5 ATR into support/resistance; structure; breakouts, false breakouts, liquidity sweeps judged only with swings confirmed before each day; RSI(14) divergences. The plain-English commentary is rule-based from those facts (simulated provider); an LLM rewrite can sit on top later. |
| Honest backtests (`core/strategies.py` `backtest`) | Done. Published parameters, never tuned; fees + slippage per side; Sharpe and max drawdown for strategy and buy-and-hold; last 30% of bars reported as out of sample. Taxes not modelled. Guide has corrected indicator definitions and an "Evidence and limits" section with sources. |
| New listings (`core/young_listing.py`) | Done. Below 253 sessions `/api/strategies` adds `young` (first-day range, range since listing, EMA 10/20, extension, `rules_ready` dates from the exchange calendar); below 200 sessions it gives the verdict. Buy plan from 20 sessions (two halves, stop = low since listing − 1 ATR); chart reading from 15 sessions (first-day high/low as levels). EMAs stay empty until their span is filled. Demo symbol NEWIPO (not in the demo watchlist; the e2e adds it). |
| Paper record (`core/paper.py`, `/api/paper`, Performance tab) | Done. Every live strategy BUY alert opens a pretend trade at that close, the next SELL of the same strategy and symbol closes it; fees + slippage per side; open trades marked at the latest close. Built from `strategy_alerts`, so it only holds live alerts (forward test, not a backtest). |
| Database migrations | Done. Alembic (`app/db/migrations`) runs `upgrade head` on every start; data is kept. Databases created before migrations are stamped at baseline `0001`. New migration: change the models, then `python -m app.db.revision "what changed"` and review the generated file. |
