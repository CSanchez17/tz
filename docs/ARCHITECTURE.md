# Traderz — AI Stock, ETF & Crypto Signal Engine (Architecture v3)

Signal platform for US stocks, ETFs and crypto. Python computes every number and every trade decision.
LLMs only read text (news, filings, transcripts) and return structured, logged, measurable opinions.

> v3 is a review of the v2.0 plan. All versions, prices and model specs were checked on 2026-12-17.
> Section 9 lists what changed from v2.0 and why. Section 10 lists the implementation status.
> What is planned next is in [ROADMAP.md](ROADMAP.md).

---

## Contents

- [1. Core principles](#1-core-principles)
- [2. Technology stack](#2-technology-stack)
  - [System overview](#system-overview)
- [3. Pipeline](#3-pipeline)
  - [Daily strategies and alerts](#daily-strategies-and-alerts)
  - [Price cache](#price-cache)
- [4. Repository structure](#4-repository-structure)
  - [Database tables](#database-tables)
- [5. Playbook (implemented in core/playbook.py)](#5-playbook-implemented-in-coreplaybookpy)
  - [5.1 Daily technical-analysis strategies (core/strategies.py)](#51-daily-technical-analysis-strategies-corestrategiespy)
- [6. Contracts](#6-contracts)
- [7. Dashboard (Phase 4)](#7-dashboard-phase-4)
- [8. Roadmap](#8-roadmap)
- [9. What changed from v2.0 and why](#9-what-changed-from-v20-and-why)
  - [Cloud cost estimate (assumptions marked)](#cloud-cost-estimate-assumptions-marked)
  - [Open points](#open-points)
- [10. Implementation status](#10-implementation-status)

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
| Company channels | Own news feeds of NVIDIA, SpaceX, Anthropic (empty so far), Microsoft, Ethereum and Bitcoin Core, no key | Read as **personal, non-commercial** use (NVIDIA says so in its terms), so off with `AUTH_MODE=on`. Checked 2026-12-23 and left out: Apple's newsroom feed (site terms forbid robots and do not mention the feed) and Anthropic's web pages (no feed, terms forbid scraping). |
| News-site feeds | Publishers' own RSS feeds, no key | **Personal, non-commercial reading only**, so off with `AUTH_MODE=on`. Checked 2026-12-22 and left out: Google News, CoinDesk, Cointelegraph, Decrypt, Seeking Alpha, Nasdaq and PR Newswire (terms forbid robots); GDELT (free for any use, but refused most requests and returned few articles). |
| Filings & insiders | SEC EDGAR (10-K, 10-Q, 8-K, Form 4) | Free; SEC requires a descriptive `User-Agent` and ≤10 req/s. |
| Local LLM (RTX 5090, 32 GB) | **Qwen3.8-27B** (dense, Apache-2.0, 262k native ctx) via vLLM or llama.cpp, OpenAI-compatible API | One model for triage and summaries. Alternative: Inkling 2 Mini (26.4B MoE, 5.4B active, ~20 GB NVFP4/MXFP8, Apache-2.0, released 2026-11-20). The two cannot sit in 32 GB together. Qwen3.6 is superseded by 3.8. |
| Cloud LLM (narrative audit) | **Default: Anthropic Opus 5.5** (`claude-opus-5-5`, `AUDIT_PROVIDER=anthropic`). Alternative: **GPT-6.3 Astra** (`gpt-6.3-astra`, `AUDIT_PROVIDER=openai`) | Opus 5.5: 1M ctx, $4 in / $0.20 cache read / $20 out per 1M tokens, structured outputs, server-side refusal fallback. Astra: 1.05M ctx, $8 / $0.40 / $40; **above 272k input the whole request costs $16 / $60**. |
| Database | PostgreSQL 17 (single instance) | Dedup via unique key `(symbol, timeframe, bar_ts)`. Add TimescaleDB/Redis only when a measured need appears. |
| Frontend | Vite + React + TypeScript + Lightweight Charts v5.4 | FastAPI is already the backend, so Next.js SSR is not needed. Keep the TradingView attribution logo (`attributionLogo`, on by default). |
| Alerts / execution | Telegram Bot API; Alpaca **paper** trading | Live execution only for your own account. |

### System overview

```mermaid
flowchart TD
    subgraph Sources["External data"]
        MD["Prices<br/>Alpaca · Massive · yfinance · ccxt"]
        TXT["Text<br/>Finnhub · yfinance news<br/>news-site RSS · SEC EDGAR"]
        TV["TradingView webhook"]
    end
    subgraph Backend["FastAPI backend (Python)"]
        PROV["Providers + price cache"]
        SCAN["Scanner + scheduler"]
        CORE["core/: playbook, strategies, verdict,<br/>buy and exit plans, chart reading, risk"]
        LLM["agents/: triage + narrative audit<br/>(optional, gated, budgeted)"]
        ALR["Smart alerts"]
        API["REST + WebSocket API"]
    end
    DB[("PostgreSQL<br/>(SQLite in tests)")]
    UI["React dashboard"]
    OUT["Telegram · Alpaca paper orders"]

    MD --> PROV --> CORE
    TXT --> LLM
    TV --> API
    SCAN --> CORE
    CORE <--> LLM
    CORE --> DB
    PROV <--> DB
    DB --> ALR --> OUT
    ALR --> API
    API <--> DB
    UI <--> API
```

---

## 3. Pipeline

```mermaid
flowchart TD
    T1["Scheduler: stocks on bar close in NYSE hours, crypto 24/7"] --> ING
    T2["TradingView webhook"] --> ING
    ING["1. Ingest<br/>OHLCV + news + EDGAR (stocks only)"] --> DED{"2. Dedup<br/>(symbol, timeframe, bar_ts) exists?"}
    DED -- yes --> STOP1(["stop"])
    DED -- no --> FEAT["3. Features<br/>EMA20/50/200, RSI14, ATR14, VWAP, RVOL, swing S/R"]
    FEAT --> PB{"4. Playbook<br/>(section 5)"}
    PB -- NO_TRADE --> LOG(["log and stop<br/>(most bars)"])
    PB -- LONG / SHORT --> TRI["5. Text triage<br/>local model, optional"]
    TRI --> GATE{"6. Audit trigger?<br/>filing in 48h, RVOL ≥ 2,<br/>price-vs-news divergence"}
    GATE -- yes, within budget --> AUD["Narrative audit<br/>structured output"]
    GATE -- no --> RISK
    AUD --> RISK["7. Risk engine<br/>veto, stop distance, R:R, size"]
    RISK --> OUT["8. Output<br/>Postgres · WebSocket · Telegram · paper order"]
    OUT --> TRK["9. Outcome tracker<br/>TP1 / TP2 / SL / expired"]
```

| Step | What happens | Where |
| :--- | :--- | :--- |
| 1. Ingest | OHLCV (Alpaca/Massive or ccxt), news (Finnhub), EDGAR filings for stocks | `services/market_provider.py`, `news_provider.py`, `sec_collector.py` |
| 2. Dedup | `INSERT ... ON CONFLICT (symbol, timeframe, bar_ts) DO NOTHING`; stop if the bar exists | `pipeline.py`, `db/models.py` |
| 3. Features | Indicators in Python, no VRAM | `core/indicators.py` |
| 4. Playbook | Deterministic rules → candidate LONG/SHORT or NO_TRADE | `core/playbook.py` |
| 5. Text triage | Local model dedupes and summarises news, tags catalysts, hype flag (JSON) | `agents/triage.py` |
| 6. Forensic audit | Only on high-signal events, capped by `MONTHLY_CLOUD_BUDGET_USD` | `agents/forensic_auditor.py` |
| 7. Risk engine | Veto, stop distance, R:R, position size | `core/risk_engine.py` |
| 8. Output | Store, push to the dashboard, Telegram ticket, optional Alpaca paper order | `scanner.py`, `services/telegram_notifier.py`, `services/broker.py` |
| 9. Outcome tracker | Grades each signal from later bars | `core/outcome.py` |

Key change vs v2.0: the playbook runs **before** any LLM, so LLMs are only called on the few bars that already
qualify. That cuts local and cloud calls by an order of magnitude.

### Daily strategies and alerts

```mermaid
sequenceDiagram
    participant S as Scheduler / POST /api/scan
    participant M as Market data
    participant C as core (strategies, verdict, exit plan)
    participant D as Database
    participant A as smart_alerts
    participant U as Dashboard (WebSocket)
    participant T as Telegram
    S->>M: daily + hourly bars per watchlist symbol
    M-->>C: OHLCV
    C->>D: strategy_alerts (one per strategy, symbol, bar)
    S->>A: run after every scan
    A->>D: read positions, verdict_state, events
    A->>D: store new deduplicated alerts
    A-->>U: smart_alert / strategy alert
    A-->>T: same alert as a message
```

### Price cache

Closed bars are kept in `price_bars` (key: symbol, timeframe, bar open time in UTC), so the data source is only asked
for bars it closed since the last stored one (`services/market_provider.py` `get_bars`, `services/bar_store.py`).
The last 10 daily bars are asked for again each time, so a day that Yahoo sent late is filled in.
With `TWELVE_DATA_API_KEY`, a day of a US stock or fund that is still missing comes from Twelve Data
(`services/backup_prices.py`), also while Yahoo is down. It is refused if the closes of the days before differ by more
than 1 %, and Yahoo's bar replaces it when it arrives. Off with `AUTH_MODE=on` (personal use only).
A day that is still missing is built from the hourly bars when they are complete (`services/estimated_days.py`). It is
never saved, so the real bar takes over when it arrives; the chart and the advice name these days. A per-process memory cache (60 s for 1h, 5 min for 1d, 1 h for 1w) sits in front, so most reads touch neither the database
nor the source. Demo mode bypasses both. Weekly bars (`1w`, the whole history) are downloaded only when somebody opens
the chart's All view, never in advance.

```mermaid
flowchart TD
    R["get_bars(symbol, timeframe, limit)"] --> MEM{"In memory and<br/>younger than TTL?"}
    MEM -- yes --> OUT["Last `limit` closed bars"]
    MEM -- no --> DB["Stored bars<br/>(memory copy, else price_bars)"]
    DB --> ANY{"Any stored?"}
    ANY -- no --> FULL["Fetch full history<br/>(yfinance 1d 5y / 1h 730d / 1w all, Kraken, Alpaca)"]
    ANY -- yes --> INC["Fetch from the last stored bar on"]
    INC --> CHK{"Last stored bar came back<br/>and its close moved ≤ 1 %?"}
    CHK -- yes --> APP["Replace that bar, append the new ones"]
    CHK -- "no (gap or split)" --> FULL
    FULL --> REP["Replace all stored bars"]
    APP --> OUT
    REP --> OUT
    INC -. "error, or no answer in 4 s" .-> KEEP["Serve stored bars, marked as saved"]
    KEEP --> OUT
```

- Without internet a request can hang for minutes, so every outside call runs in a worker thread and the page waits a
  few seconds at most (`services/source.py`). After two failures in a row the source counts as down: nobody waits for
  it, and one call at a time tests whether it is back.
- `/api/data-status` tells which sources are down. The dashboard then shows a banner with the date of the saved
  prices, marks quotes, chart and verdict as saved, and reloads by itself when the source answers again.
- Scans skip symbols whose bars are not up to date, so saved prices never create a new signal or alert.
- The last stored bar is always fetched again, so a late correction of it replaces the stored copy.
- Only closed bars are stored; the still-open bar is dropped before saving.
- Kraken returns at most 720 bars per request; the stored history keeps growing past that.

---

## 4. Repository structure

```text
Traderz/
├── README.md                     # overview, quick start, table of contents
├── docs/
│   ├── ARCHITECTURE.md           # this file
│   ├── DEVELOPER.md              # run, change, test, deploy; MCP server; search engines
│   ├── ROADMAP.md                # done, in progress, next
│   ├── PLAYBOOK.md               # human-readable version of core/playbook.py
│   └── MONETIZATION.md           # business model and EU/Germany regulatory notes
├── Dockerfile · docker-compose.yml · redeploy.bat
├── .env.example                  # copy to backend/.env
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py               # FastAPI routes (/api/*) and the WebSocket
│   │   ├── web.py                # page titles, robots.txt, sitemap.xml, track record as plain HTML
│   │   ├── mcp_server.py         # read-only MCP server at /mcp for AI assistants
│   │   ├── config.py             # settings from .env: risk limits, watchlist seed, model endpoints, budget
│   │   ├── pipeline.py           # scan one symbol end to end
│   │   ├── scanner.py            # watchlist scans, alerts, scheduler
│   │   ├── backtest.py           # walk-forward backtest CLI
│   │   ├── realtime.py           # WebSocket broadcast
│   │   ├── core/                 # pure math: indicators, playbook, risk engine, strategies, verdict inputs,
│   │   │                         # buy plan, exit plan, chart reading, new listings, paper record, outcomes
│   │   ├── services/             # I/O: market data, quotes, FX, market hours, events, news, SEC, regime,
│   │   │                         # positions, watchlist, smart alerts, Telegram, broker, analysis
│   │   ├── agents/               # LLM client, news triage, forensic auditor, prompts
│   │   ├── schemas/              # Pydantic contracts (TradeSignal, NarrativeAudit, NewsTriage, Drawing)
│   │   └── db/                   # SQLAlchemy models, session, Alembic migrations
│   └── tests/                    # pytest: core math and API checks
└── frontend/
    ├── src/
    │   ├── App.tsx · api.ts · format.ts · notify.ts · speak.ts
    │   ├── components/           # one file per card / tab
    │   └── chart/                # drawing tools (series primitive + hook)
    ├── e2e/                      # Playwright UI and API tests (demo mode)
    └── playwright.config.ts
```

### Database tables

```mermaid
erDiagram
    watchlist_items ||--o{ signals : "symbol"
    watchlist_items ||--o{ strategy_alerts : "symbol"
    watchlist_items ||--o{ drawings : "symbol"
    watchlist_items ||--o| verdict_state : "symbol"
    watchlist_items ||--o| target_weights : "symbol"
    watchlist_items ||--o{ positions : "symbol"
    watchlist_items ||--o{ smart_alerts : "symbol (nullable)"
    watchlist_items ||--o{ price_bars : "symbol + timeframe"
    llm_usage {
        string model
        float cost_usd "summed per month for the budget cap"
    }
```

Tables are linked by `symbol`, not by foreign keys, so removing a watchlist entry keeps its history. The paper record
(`core/paper.py`) is computed from `strategy_alerts` and has no table of its own.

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
| Time-series momentum | month end, 12-month return > 0 (alert on the first close of the new month) | month end, return < 0 | Hurst, Ooi & Pedersen 2017 (diversified futures) |
| Donchian 55/20 | close > prior 55-day high | close < prior 20-day low or 2x ATR stop | Turtle rules; weak on stock indices after costs |
| RSI(2) pullback | above SMA200 and RSI(2) <= 5 | close > SMA5 | Connors; edge has weakened |

Data-snooping-corrected studies (Zarrabi et al. 2023, 6,406 rules, 41 indices) find no persistent edge for simple
rules on stock indices after costs, so the UI shows each strategy's backtest per symbol and how many agree.

**Advice by holding time** (`by_holding_time`, `holding_times` in `/api/strategies` and `/api/analysis`): days = RSI(2)
pullback, only for the broad index funds in `BROAD_INDEX` (`config.py`); months and long term = `core/holding.py`, decided at the last close of each month.
No line for weeks: no rule was reliable there. `watchlist_items.holding` (`PUT /api/holding-time`) holds the user's choice:
the round, the watchlist, position advice and the spoken summary follow it, alerts still follow the verdict. Both rules
are recorded as `test_monthly` and `test_long_term`.

**On trial:** `DEEP_FALL` (buy when RSI(14) closes below 30, sell when it closes above 50; stocks and ETFs only). The scan
stores its trades in `strategy_alerts` as `test_deep_fall` for the paper record, and the Analysis tab marks it as a test.
It never counts in the verdict, sends no alert and is left out of `/api/alerts` and the public track record.

The combined signal (`core/combined.py`, `test_combined`, symbols in `BROAD_INDEX` only) is on trial in the same way:

- buy when the last 12 months and months 12 to 7 are both up at a month end, sell when both are down;
- stay invested anyway while the S&P 500 closes above its 200-day average;
- own less, in steps of a quarter and checked weekly, when the 20-day price swings are larger than normal for the asset.

`strategy_alerts.share` holds the part of the planned amount; a `SIZE` record changes it while the trade stays open. The
paper record starts at the first scan, also when the signal has been long for a while, because its trades last for years.

Extreme fear (`core/extreme_fear.py`, `test_extreme_fear`, everything except crypto): buy when the VIX closes above 40, sell
when it closes below 25. Exchanges outside the US close before the VIX does, so their assets use its close of the day before.
A buy missed while the app was off is still recorded for five trading days.

Dip trade (`core/dip.py`, `test_dip_half` and `test_dip_full`, symbols in `dip.SYMBOLS`):

- signal: the 10-day change and the move from open to close are both in the lowest quarter of the last 750 days;
- buy: limit order for the next session, half or one average daily range (14 days) below the close;
- sell: first close more than 0.2% above the buy price, else the close of the fifth trading day.

Trades are stored at the order price, not at the close. A sale is stamped 12 hours after the start of its day, because a
trade can open and close on one day. Days missed while the app was off are filled in from the daily bars; signals before
2026-12-24 are never recorded.

The news score (`services/news_scores.py`, table `news_scores`) saves the headlines of the last 24 hours per symbol at the
first scan of each day, with their good and warning counts from `news_check`. Nothing reads it yet; it is for a later test.

**Setups on trial** (`core/setups.py`, `services/market_scan.py`, `/api/setups`): breakouts and episodic pivots, the
long setups of the trader Qullamaggie, searched in about 3,700 US stocks. They compare stocks with each other, so they run
on their own daily scan instead of the watchlist scan.

- The hourly job does something only when a NYSE session has closed since the last scan. After a pause it catches up
  on at most 10 sessions.
- Breakout: top 2% over 1, 3 or 6 months in the last 40 days, a rise of 30% or more, then at least 10 days without a new
  high, with higher lows and calmer days; found on the close above that high.
- Episodic pivot: opens 10% or more higher on 3 times the usual volume and closes above the open, after less than 20% gain in 3 and
  6 months.
- Pretend trade: next open; stop at the day's low, at most 1 (breakout) or 1.5 (pivot) average daily ranges away; 40% sold after 4
  days in profit, stop then at the entry; the rest sold below the 10-day (breakout) or 20-day (pivot) average.
- Three random stocks of the same day are recorded with each setup for comparison (`setups.control`).
- Stored in `setups` and `market_scans`; the prices of the other stocks are not kept.
- `MARKET_SCAN=false` turns it off. It is always off with `AUTH_MODE=on`: Yahoo prices are not licensed for customers.

**Model portfolios on trial** (`core/model_portfolios.py`, `services/model_portfolios.py`, `/api/model-portfolios`): All
Weather, Permanent Portfolio, dual momentum, Keller's hybrid and the S&P 500 with 10,000 USD of pretend money each.

- The hourly job adds one row per portfolio and session to `model_portfolio_days`: value and share of each fund.
- Monthly rules use the last close of the month and trade at the next close; fixed mixes are rebalanced in January.
- Prices include dividends and come straight from Yahoo, so it follows `MARKET_SCAN` and is off with `AUTH_MODE=on`.

**Simulation** (`services/simulation.py`, `/api/simulation`): 1,000 of pretend money per watched asset and
holding time, in the currency of the asset.

- It follows the Day, Month and Year moves: buys with all cash at BUY / HOLD, sells everything at STAY OUT and half at KEEP HALF,
  does nothing at HOLD or WAIT. Exit plans do not count. Day started on 2026-12-23, Month and Year on 2026-12-24.
- A job every 15 minutes trades at the latest hourly close, only while the exchange is open. An index trades at its own level.
- Stored in `sim_accounts` and `sim_trades`. Results stand next to buying and holding since the same moment.
- Fees and slippage as in the backtests; no dividends or taxes. Share counts follow splits. Off with `AUTH_MODE=on`.

**Practice account** (`services/practice.py`, `/api/practice`, `POST /api/practice/trades`): the user's own pretend trades
with 10,000 of the base currency. Trades are made at the latest hourly close, also while the exchange is closed. Only the
trades are stored (`practice_trades`, per user); cash, holdings and results are worked out from them. USD prices are
converted at the latest daily EUR/USD rate.

**Company check** (`services/quality.py`, `/api/quality`): Piotroski checks, return on capital, debt and price against the
profit of the last four quarters, from SEC company facts, kept in memory for a day. US companies only; no checks for banks and
insurers, which report no current assets. The comparison values in the card are from about 670 US companies in 2026.

**Comparison with the S&P 500** (`benchmark` in `/api/positions`): each position's cost put into SPY at the close of its buy
date, in the base currency, without dividends on both sides.

The 10/20-day light in `/api/regime` and the vertical-rise warning (`setups.vertical_rise`) are information only.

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
(1h, 1d, 1M and 1Y on daily bars, All on weekly bars) with EMA20/EMA200 overlays, and under it the **daily
technical-analysis strategies** (§5.1) for the selected symbol. The chart defaults to daily bars and draws the
move of the followed holding time: the closes where it turned as arrows (`moves` in `/api/strategies`) and its buy and
sell price as lines (`buy_prices`, `sell_prices`). "Rule details" switches to single rules (`events`, one at a time), the
verdict's next levels and the entry band / SL / TP1 / TP2 of an hourly setup; the verdict carries `scenarios`, a preview of what the next daily close can change. Chart tools: a measure tool
(A to B change, bars, days), selectable indicators (`/api/candles` returns EMA 20/50/200, SMA 50/200, Bollinger 20/2,
RSI 14, MACD 12/26/9, warmed up) and a USD/EUR switch (`currency=` converts OHLC with each day's EUR/USD rate from
`services/fx.py`; `fx` per bar is the factor applied).
Drawings: horizontal line, horizontal ray, trend line and vertical line, drawn with mouse or touch, selectable, draggable,
recolorable and deletable (`frontend/src/chart/`, a Lightweight Charts series primitive). Stored in the `drawings` table
via `/api/drawings` (GET by symbol + timeframe, POST, PUT, DELETE): points are UTC seconds and prices in the symbol's own
currency; horizontal lines have no timeframe and show in every view, the others belong to the chart they were drawn on.
Events and alerts: `services/events.py` builds a key-free market calendar (`/api/events`: monthly opex and quarterly
quad witching + index rebalance from the NYSE calendar, NYSE/Xetra holidays and early closes from exchange_calendars,
FOMC decisions from the Fed's 2026-27 schedule, earnings via yfinance or Finnhub). `/api/news` gives headlines
(`services/news_sources.py`) from Finnhub (with a key) or yfinance, from the RSS feeds of MarketWatch, Fox Business, The
New York Times, BBC, TechCrunch and CryptoSlate (read every 15 minutes, kept 7 days in memory, only headlines that name
the asset), from the company's own channel (`OFFICIAL`, every 30 minutes, 45 days) and from its SEC filings of the last 30
days. `services/filings.py` reads the text of 8-K items 5.02 and 8.01 once per filing (table `filing_texts`) and shows the
sentence that says what happened instead of the item's vague name. To add a company channel, add a line to `OFFICIAL`. The same story is shown once, and a source that does
not answer is left out. The signal's news check and the news-score trial read only the first of these
(`news_provider.headlines`), so the other sources change no signal. `core/exit_plan.py` adds stop (2 ATR), targets (2R/3R) and a chandelier trailing
stop (3 ATR) to each position. `services/smart_alerts.py` runs after every scan and stores deduplicated alerts
(`smart_alerts` table, `/api/smart-alerts`, websocket `smart_alert`, Telegram): STOP, TARGET, VERDICT change
(`verdict_state` table), EARNINGS of held stocks, GAP >= 3 %, and high-impact EVENT today/tomorrow. Right panel with ticket, risk
numbers, 3 failure reasons, **playbook checks** (each gate pass/fail with its value, from `/api/checks`, so a NO_TRADE
explains what is missing) and the narrative audit. Left column also has the **strategy alert** feed. An **Analysis**
tab (`/api/analysis`) shows every symbol's strategy states and consensus in one table. A **Portfolio** tab (`/api/positions`, table
`positions`) stores what the user owns and shows value, profit/loss per currency and keep/sell advice from the same
verdict, plus the close that would turn it into a sale. The verdict sells only at STAY OUT (no rule long); at WAIT it
keeps what is owned (`sell_trigger` in `core/strategies.py`). A **Guide** tab documents every feature and a
first-run **tour** walks through the screen (restartable from the header). Non-US listings use their own exchange
calendar (`.DE` = Xetra, EUR quotes); indices (`^GSPC`) are reference-only (no paper orders); symbols with less than
200 daily bars (recent IPOs) show N/A instead of a strategy state. A **performance tab** (strategy backtests vs. buy and hold per symbol; win rate, profit
factor, expectancy in R, max drawdown, veto hit rate) because that is what proves the system works. Times follow the
viewer's time zone.

---

## 8. Roadmap

Moved to [ROADMAP.md](ROADMAP.md) (phases, exit criteria, done / in progress / next).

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
| Macro calendar | Built in: CPI and jobs-report dates (BLS) and Fed decisions through 2027 (`services/events.py`), shown in the market calendar and used by the playbook to block entries 4 h before; `MACRO_EVENTS` adds others |
| Backtest CLI | Done. Half sold at TP1 with the stop moved to the entry, rest at TP2 or the entry; stop first when a bar touches both |
| Pipeline, Postgres, dedup, scheduler, Telegram, WebSocket | Done |
| Local LLM triage (OpenAI-compatible) | Done, disabled for now (`LOCAL_LLM_ENABLED=false`) while the GPUs are busy |
| Narrative auditor with triggers + monthly budget | Done. Default `AUDIT_PROVIDER=simulated` = rule-based news check (`agents/news_check.py`: headline word lists for warnings such as offerings, probes, lawsuits and short-seller reports, good news and hype, combined with price/volume divergence; no API call). `anthropic` (Opus 5.5) or `openai` (GPT-6.3 Astra) for real audits |
| Dashboard, performance tab, Alpaca paper bracket orders | Done |
| Playwright UI + API tests (demo mode) | Done |
| News marks and news signal (`agents/news_tone.py`, `/api/news`, `/api/news-signals`) | Done. Information only: the advice, alerts, playbook and news-score trial do not read them. Each headline is good, bad or neutral for one asset, by word rules around its name. Important news without a clear direction (CEO change, new product, merger, deal called off, milestone) stays neutral with its reason and does not count in the signal. The signal joins the marked headlines of the last 3 days (good, bad, mixed, none) and leaves out headlines that only report a price move. On 200 real headlines not used to write the rules (2026-12-23): 33 of 38 marks right, 23 of 56 clear ones left neutral, no good/bad swapped; a few rules were added afterwards. A user can mark a headline by hand (`PUT /api/news-marks`, table `news_marks`, per user and symbol); that mark replaces the rule's and counts in the signal. When the rules mark a headline wrong, add it to `tests/test_news_tone.py` with the fix |
| News dots on the chart (`services/chart_news.py`, `/api/chart-news`, `frontend/src/chart/NewsDots.tsx`) | Done. Information only. A job at minutes 9 and 39, day and night, saves the headlines of the watched assets (table `news_archive`) and reads new SEC filings; the marks are worked out when they are read, so better rules also apply to old headlines. US companies also get their SEC filings of 1,500 days and past results days, colored by the first close after them (under 1 %: grey). Important news without a direction gets the color of the first close after it when the move was larger than a normal day (standard deviation of the 60 days before), else grey; the move is shown. Headlines of the news-site feeds and company channels stay hidden with `AUTH_MODE=on` |
| Coming events (`services/events.py`, `/api/chart-events`, hollow dots in `frontend/src/chart/NewsDots.tsx`) | Done. Information only. Up to 60 days ahead, in order after the last candle, not to scale. Share releases of SPCX and ANT come from their prospectuses (424B4); those tied to results move with the results date. `confirmed` is false for estimated dates. `background.max_position_pct` gives the largest position over results: `PLAN_RISK_PCT` / (2 x usual results move) |
| Market mood (`services/mood.py`, `/api/mood`), results date with the usual move and reason for a large move (`services/background.py`, `/api/background`) | Done. Information only. Mood compares the San Francisco Fed news index, the policy uncertainty index, the geopolitical risk index and the VIX with their last three years (beyond one standard deviation = low/high), downloaded at most twice a day. Past results days come from SEC 8-K forms (item 2.02), so US companies only. |
| Market regime (`services/regime.py`, `/api/regime`), staged buy plan (`core/buy_plan.py`, `/api/buy-plan`), target weights + rebalance band (`target_weights`, `PUT /api/targets`, REBALANCE alerts) | Done. Levels are computed from prices daily, never typed in. Breadth = RSP/SPY vs its 50-day average (proxy for % of members above SMA50). |
| Chart reading (`core/chart_read.py`, `core/chart_commentary.py`, `/api/chart-read`) | Done. Swing points (find_peaks, prominence ≥ 1 ATR) clustered within 0.5 ATR into support/resistance; structure; breakouts, false breakouts, liquidity sweeps judged only with swings confirmed before each day; RSI(14) divergences. The plain-English commentary is rule-based from those facts (simulated provider); an LLM rewrite can sit on top later. |
| Chart patterns (`core/patterns.py`, `core/pattern_library.py`, `services/patterns.py`, `/api/patterns`, `Patterns.tsx`) | Done. 52 shapes from alternating turning points at five scales (1 to 8 ATR), judged only from the bar that confirmed the last one; bearish shapes are the bullish rules on mirrored prices. The first close beyond one of two lines confirms or cancels. The library examples are price bars run through the same rules. `pattern_stats.py` holds the measured hit rates: measure again after changing a rule. Information only. |
| Honest backtests (`core/strategies.py` `backtest`) | Done. Published parameters, never tuned; fees + slippage per side; Sharpe and max drawdown for strategy and buy-and-hold; last 30% of bars reported as out of sample. Taxes not modelled. Guide has corrected indicator definitions and an "Evidence and limits" section with sources. |
| Spoken summary (`core/brief.py`, `/api/brief`, `speak.ts`, `SpokenSummary.tsx`) | Done. Off by default. Words the verdict, nearest level, next event and own position; read by the browser's voice (an installed one first), sentence by sentence. Full once a day per asset and verdict, then one line. Checkboxes Day (on), Week and Month: background from the last finished week (change, high, low) and month (close vs 10-month average), spoken once per period; only the day part gives an action. Saved prices: says so and gives no action. `PERSONAL_ADVICE=false`: "the rules say …" and no position. |
| New listings (`core/young_listing.py`) | Done. Below 253 sessions `/api/strategies` adds `young` (first-day range, range since listing, EMA 10/20, extension, `rules_ready` dates from the exchange calendar); below 200 sessions it gives the verdict. Buy plan from 20 sessions (two halves, stop = low since listing − 1 ATR); chart reading from 15 sessions (first-day high/low as levels). EMAs stay empty until their span is filled. Demo symbol NEWIPO (not in the demo watchlist; the e2e adds it). |
| Paper record (`core/paper.py`, `/api/paper`, Performance tab) | Done. Every live strategy BUY alert opens a pretend trade at that close, the next SELL of the same strategy and symbol closes it; fees + slippage per side; open trades marked at the latest close. Built from `strategy_alerts`, so it only holds live alerts (forward test, not a backtest). |
| Price cache (`price_bars`, `services/bar_store.py`) | Done. Stored bars plus an incremental fetch from the last stored bar; full refetch on a gap or a split; stored bars served when the source fails. Migration `0002`. |
| Public track record (`/track-record`, `/api/track-record`) | Done. Standalone read-only page in the same bundle: paper record of every strategy alert with the time it was given, plus every LONG/SHORT playbook setup with levels and graded result (R). No positions, targets or advice. |
| Accounts, phase 1 (`app/auth.py`, `/api/auth/*`, migration `0003`) | Done. `AUTH_MODE=off` (default) changes nothing. `AUTH_MODE=on`: register with email confirmation, sign in/out, password reset, Argon2id hashes, sessions in the `sessions` table (HttpOnly cookie `tz_session`, 30-day sliding expiry), Origin check on writes, rate limits per email and IP. All API routes except health, auth, track record and webhook need a session. Phase 2 (migration `0004`): watchlist, positions, targets, drawings and holding alerts belong to a user; existing rows went to the built-in owner account; market data (signals, bars, strategy alerts) stays shared ([USER_MANAGEMENT.md](USER_MANAGEMENT.md) §7). Phase 3: plan limits (`app/plans.py`: Free 3, Pro 30, Premium 100 symbols, crypto Premium only; over-limit symbols paused) and admin pages (`app/admin.py`, Users tab; admins from `ADMIN_EMAILS`). Phase 5 (migration `0017`): data export and account deletion (`app/account.py`), cancel and withdrawal buttons without sign-in (`app/legal.py`, table `contract_notices`), draft legal pages at `/legal/*`. |
| Database migrations | Done. Alembic (`app/db/migrations`) runs `upgrade head` on every start; data is kept. Databases created before migrations are stamped at baseline `0001`. New migration: change the models, then `python -m app.db.revision "what changed"` and review the generated file. |
