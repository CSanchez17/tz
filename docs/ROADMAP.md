# Roadmap

Status of Traderz as of 2026-12-20. Architecture details are in [ARCHITECTURE.md](ARCHITECTURE.md), the business
side in [MONETIZATION.md](MONETIZATION.md).

## Contents

- [Overview](#overview)
- [Phases and exit criteria](#phases-and-exit-criteria)
- [Done](#done)
- [In progress](#in-progress)
- [Next](#next)
- [Monetization path](#monetization-path)
- [Later](#later)
- [Known limits](#known-limits)

## Overview

```mermaid
flowchart LR
    P1["1. Data and math<br/>done"]:::done --> P2["2. Backtest<br/>tools done,<br/>criterion open"]:::wip
    P2 --> P3["3. Shadow mode<br/>in progress"]:::wip
    P3 --> P4["4. Narrative audit<br/>rule-based check live,<br/>AI optional"]:::wip
    P3 --> P5["5. Dashboard and<br/>paper trading<br/>record running"]:::wip
    P4 --> P6["6. Paid tool<br/>after legal check"]:::todo
    P5 --> P6
    classDef done fill:#d1f2d9,stroke:#2e7d32,color:#1b1b1b
    classDef wip fill:#fff3c4,stroke:#b58900,color:#1b1b1b
    classDef blocked fill:#ffd9d9,stroke:#c62828,color:#1b1b1b
    classDef todo fill:#e8e8e8,stroke:#757575,color:#1b1b1b
```

Green = done, yellow = in progress, red = waiting on an external step, grey = not started.

## Phases and exit criteria

| Phase | Scope | Exit criterion | Status |
| :--- | :--- | :--- | :--- |
| 1. Data and math | Providers, indicators, playbook, risk engine, tests | Indicators match a reference (e.g. TradingView) on 3 symbols; tests green | Done |
| 2. Backtest | Playbook and daily strategies over years of history, walk-forward, fees and slippage | Positive expectancy out of sample vs buy-and-hold. If not, fix rules before adding any LLM | Tools done. Criterion **not met** yet: on SPY no daily rule beats buy-and-hold on Sharpe out of sample except RSI(2), with too few trades to trust |
| 3. Shadow mode | Live scheduler, Postgres logging, local triage model, Telegram alerts | 4+ weeks running without manual fixes | In progress: scheduler and Postgres run on the PC; local model off (GPUs busy); Telegram not configured |
| 4. Narrative audit | Cloud audit behind triggers and a monthly budget | Vetoed trades perform worse than non-vetoed ones, otherwise drop the veto | Rule-based news check live (`AUDIT_PROVIDER=simulated`, no cost); AI audit optional with a key |
| 5. Dashboard and paper trading | React UI, paper record, Alpaca paper orders | **≥ 200 paper trades** or 3+ months before any live money | Dashboard done; paper record started 2026-12-20 |
| 6. Paid tool | See MONETIZATION.md | Legal opinion, data licences, track record | Not started |

## Done

```mermaid
timeline
    title Delivered
    2026-12-17 : Core math, data providers, playbook, risk engine
               : Walk-forward backtest CLI
               : Pipeline, scheduler, Telegram sender, gated narrative audit
               : REST and WebSocket API, React dashboard, Playwright tests
    2026-12-18 : Docker image, compose and redeploy script
               : Daily strategies, verdict, Guide and tour
               : Portfolio, editable watchlist, browser notifications
               : Market calendar, news, exit plans, smart alerts
               : Market regime, staged buy plan, rebalance bands
               : Chart reading, honest backtests
    2026-12-19 : Reading for new listings
    2026-12-20 : Full-size chart, drawing tools
               : Alembic migrations
               : Paper record of live alerts
               : Price-bar cache in the database
               : WSL deploy scripts
```

| Area | What it does | Docs |
| :--- | :--- | :--- |
| Data | Stocks/ETFs via Alpaca, Massive or yfinance; crypto via ccxt; demo mode for tests | [ARCHITECTURE §2](ARCHITECTURE.md#2-technology-stack) |
| Signals | Deterministic hourly playbook + four daily strategies with alerts | [PLAYBOOK.md](PLAYBOOK.md), [ARCHITECTURE §5](ARCHITECTURE.md#5-playbook-implemented-in-coreplaybookpy) |
| "What to do" | Verdict per symbol, next buy/sell close, what the next close can change | [ARCHITECTURE §7](ARCHITECTURE.md#7-dashboard-phase-4) |
| Planning | Market regime, staged buy plan, exit plan, target weights and rebalance alerts | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Chart | Levels, rule arrows, indicators, measure tool, USD/EUR, full-size view, drawings saved per symbol | [ARCHITECTURE §7](ARCHITECTURE.md#7-dashboard-phase-4) |
| Spoken summary | "Read aloud" checkbox: what to do now, why and what is coming up, by voice when an asset is opened; optional week and month background | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Portfolio | Positions, profit/loss, keep/sell advice | [ARCHITECTURE §7](ARCHITECTURE.md#7-dashboard-phase-4) |
| Alerts | Strategy, stop, target, verdict change, earnings, gap, market events; browser notifications | [ARCHITECTURE §3](ARCHITECTURE.md#daily-strategies-and-alerts) |
| Evidence | Backtests with Sharpe and out-of-sample split, paper record of live alerts | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Price cache | Bars stored in `price_bars`; the data source is asked only for bars after the last stored one; without internet the stored bars are served within seconds and marked as saved | [ARCHITECTURE §4](ARCHITECTURE.md#database-tables) |
| Operations | Docker image, PostgreSQL, Alembic migrations on start, one-step redeploy (Windows or WSL shell) | [README](../README.md#docker) |
| Tests | Playwright UI and API tests (63), pytest (61) | [README](../README.md#tests) |

## In progress

| Item | Goal | Notes |
| :--- | :--- | :--- |
| Shadow mode run | 4+ weeks of scheduled scans on the PC without manual fixes | Counts from the last deploy that needed no fix |
| Paper record | Collect ≥ 200 paper trades or 3+ months of live alerts | Started 2026-12-20; nothing to build, only time |

## Next

Ordered by what unblocks the most.

```mermaid
flowchart TD
    B["Docker on the second PC"]
    C["Telegram bot token + chat id"] --> D["Shadow mode with alerts on the phone"]
    E["Audit API key"] --> F["Real narrative audit"]
    F --> G["Measure the veto (phase 4 criterion)"]
```

| # | Item | What is needed | Owner |
| :--- | :--- | :--- | :--- |
| 1 | Docker on the second PC | Install Docker Engine in WSL there, clone the repo, run the redeploy script | Needs the PC |
| 2 | Telegram alerts | Create a bot with BotFather, put `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `backend/.env`, redeploy. The sender already exists | Needs the token |
| 3 | Real narrative audit (optional) | Default is now the free rule-based news check. For an AI audit: `AUDIT_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` (or `openai` + `OPENAI_API_KEY`), keep `MONTHLY_CLOUD_BUDGET_USD` low | Optional, needs a key |
| 4 | Local tests on the PC | Done: `test.bat` / `./test.sh` run pytest + Playwright in a container (`tests.Dockerfile`), so the PC needs only Docker | Done |
| 5 | Keep/sell advice in a sold edition | Done: `PERSONAL_ADVICE=false` hides keep/sell advice, exit plans and stop/target alerts per position ([MONETIZATION §2](MONETIZATION.md#2-regulatory-map-eu--germany)). Default `true` for private use | Done |

## Monetization path

Traderz is meant to be sold as a software tool ([MONETIZATION.md](MONETIZATION.md)). Order of steps, each one
unblocks the next:

| # | Step | What it takes | Status |
| :--- | :--- | :--- | :--- |
| 1 | Track record | Paper record of every live alert, ≥ 200 trades or 3+ months, losses included | Running since 2026-12-20 |
| 2 | No personal advice in the sold edition | `PERSONAL_ADVICE=false` hides keep/sell advice, exit plans and position alerts | Done |
| 3 | News check without running costs | Rule-based headline check (warnings, good news, hype) instead of a paid AI call; AI audit stays optional | Done |
| 4 | Public track-record page | `/track-record`: every alert and setup with the time it was given and its result, losses included, nothing personal. To make it public it needs hosting on the internet | Done (page); hosting open |
| 5 | Legal check | Lawyer for banking and capital markets law; BaFin notification before publishing signals | Needs a lawyer |
| 6 | Data licences | Quotes for commercial market data and news; yfinance is personal use only | Needs quotes |
| 7 | Accounts and payments | Sign-in, one watchlist per user, subscription billing (Free / Pro / Premium); plan in [USER_MANAGEMENT.md](USER_MANAGEMENT.md) | Accounts, per-user data, plans and limits (phases 1–3 of 6) done behind `AUTH_MODE=on`; next: Stripe in test mode. Live payments after 5 and 6 |
| 8 | Closed beta, then launch | 20–50 free beta users, then Pro; Premium signal feed only if the track record holds | After 7 |

## Later

- Measure the narrative veto: compare outcomes of vetoed and non-vetoed signals (phase 4 exit criterion).
- Local triage model once the GPUs are free (`LOCAL_LLM_ENABLED=true`).
- Full-market volume feed (Alpaca Algo Trader Plus or Massive) so RVOL is correct.
- Economic calendar: CPI, jobs report and Fed dates are built in through 2027 (extend each autumn from bls.gov and federalreserve.gov); other releases only via `MACRO_EVENTS`.
- Scans across several worker processes: move the scan lock and watchlist cache into the database.

## Known limits

- Simple technical rules have no proven persistent edge on stock indices after costs; the app shows the evidence
  per symbol instead of promising returns.
- yfinance and Alpaca's free IEX feed are for development; volume-based checks are distorted on partial volume.
- Taxes are not modelled in backtests or the paper record.
