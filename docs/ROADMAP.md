# Roadmap

Status of Traderz as of 2026-12-22. Architecture details are in [ARCHITECTURE.md](ARCHITECTURE.md), the business
side in [MONETIZATION.md](MONETIZATION.md).

## Contents

- [Overview](#overview)
- [Phases and exit criteria](#phases-and-exit-criteria)
- [Done](#done)
- [In progress](#in-progress)
- [Next](#next)
- [Signal findings](#signal-findings)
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
| 2. Backtest | Playbook and daily strategies over years of history, walk-forward, fees and slippage | Positive expectancy out of sample vs buy-and-hold. If not, fix rules before adding any LLM | Tools done. Audit over 204 markets done 2026-12-22. Criterion **not met**: since 2000 the verdict earned less than holding, with smaller worst losses ([findings](#signal-findings)) |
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
    2026-12-21 : Rule-based news check
               : Public track-record page
               : Sign-in for the multi-user edition
               : CPI, jobs and Fed dates
    2026-12-22 : Per-account data, plan limits, admin Users tab
               : Saved prices without internet
               : 1M, 1Y and All chart views, levels row
               : Spoken summary for day, week and month
               : Signal audit, sell only at STAY OUT
               : Deep-fall, combined and extreme-fear signals on trial
               : Market mood, results warning, reason for large moves
               : Setups tab on trial, 10/20-day light, vertical-rise warning
               : Comparison with the S&P 500, company check, model portfolios on trial
```

Full list of features: [FEATURES.md](FEATURES.md).

| Area | What it does | Docs |
| :--- | :--- | :--- |
| Data | Stocks/ETFs via Alpaca or yfinance; crypto via ccxt; demo mode for tests | [ARCHITECTURE §2](ARCHITECTURE.md#2-technology-stack) |
| Signals | Deterministic hourly playbook + four daily strategies with alerts | [PLAYBOOK.md](PLAYBOOK.md), [ARCHITECTURE §5](ARCHITECTURE.md#5-playbook-implemented-in-coreplaybookpy) |
| "What to do" | Verdict per symbol, separate advice for days, months and long term, next buy/sell close, what the next close can change | [ARCHITECTURE §7](ARCHITECTURE.md#7-dashboard-phase-4) |
| Planning | Market regime, staged buy plan, exit plan, target weights and rebalance alerts | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Chart | Move of the Game page (sentence, arrows, buy and sell line), rule details, indicators, measure tool, USD/EUR, 1M/1Y/All views, full-size view, drawings saved per symbol | [ARCHITECTURE §7](ARCHITECTURE.md#7-dashboard-phase-4) |
| Spoken summary | "Read aloud" checkbox: what to do now, why and what is coming up, by voice when an asset is opened; optional week and month background | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Coming events | Dots after the last candle with the next events of the asset, estimated dates marked, share releases of SpaceX and Anthropic, largest position over company results; not part of the advice | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Background | Market mood (news tone, fear, policy, war), results date with the usual move, reason for a large move, company check from SEC filings; not part of the advice | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| News | Headlines from Yahoo or Finnhub, six English news sites, company channels and the company's SEC filings, each marked good, bad or neutral by word rules or by hand; news signal per symbol from the last three days and good/bad dots on the chart, not part of the advice | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Portfolio | Positions, profit/loss, keep/sell advice, the same money in an S&P 500 fund | [ARCHITECTURE §7](ARCHITECTURE.md#7-dashboard-phase-4) |
| Alerts | Strategy, stop, target, verdict change, earnings, gap, market events; browser notifications | [ARCHITECTURE §3](ARCHITECTURE.md#daily-strategies-and-alerts) |
| Evidence | Backtests with Sharpe and out-of-sample split, paper record of live alerts, public track-record page, three signals, two setups and four model portfolios on trial | [ARCHITECTURE §10](ARCHITECTURE.md#10-implementation-status) |
| Price cache | Bars stored in `price_bars`; the data source is asked only for bars after the last stored one; without internet the stored bars are served within seconds and marked as saved | [ARCHITECTURE §4](ARCHITECTURE.md#database-tables) |
| Accounts (off by default) | Sign-in, own data per account, plan limits, admin Users tab; `AUTH_MODE=on` switches it on | [USER_MANAGEMENT.md](USER_MANAGEMENT.md) |
| Operations | Docker image, PostgreSQL, Alembic migrations on start, one-step redeploy (Windows or WSL shell) | [README](../README.md#docker) |
| Tests | Playwright UI and API tests (161), pytest (314) | [README](../README.md#tests) |

## In progress

| Item | Goal | Notes |
| :--- | :--- | :--- |
| Shadow mode run | 4+ weeks of scheduled scans on the PC without manual fixes | Counts from the last deploy that needed no fix |
| Paper record | Collect ≥ 200 paper trades or 3+ months of live alerts | Started 2026-12-20; nothing to build, only time |
| Simulation | See whether following the Day, Month or Year moves with 1,000 per asset beats buying and holding | Day started 2026-12-23, Month and Year 2026-12-24; the advice changes a few times a year per asset, so expect months before it says anything |
| Deep-fall trial | Enough live trades to judge the signal before it can become part of the advice | Started 2026-12-22; one or two trades per stock and year, so a longer watchlist gives an answer sooner |
| Combined-signal trial | See whether it also beats the verdict on broad index funds with new prices | Started 2026-12-22; it trades rarely, so expect years, not months, for a clear answer |
| Extreme-fear trial | See whether buying after a VIX close above 40 pays with new prices | Started 2026-12-22; only 11 cases since 1998, so it can stay empty for years |
| Dip-trade trial | See whether both limit depths keep winning with new prices | Started 2026-12-24; about 45 trades a year at half a range and 20 at a full range, over five assets that often fall together |
| Setups trial | Judge breakouts and episodic pivots after 200 closed trades each: keep one only if it averages more than +0.10 R and beats random stocks of the same days | Started 2026-12-22; about 7 months for pivots and a year for breakouts. Opening-range alerts only after that |
| News-score trial | Save each asset's headlines and their score every day, then test whether they say anything about later prices | Started 2026-12-22; judge after at least six months |
| Model portfolios | See how four portfolios of well-known investors do against the S&P 500 with new prices | Starts with the first run; they differ most in a falling market, so expect years |

## Next

Ordered by what unblocks the most.

```mermaid
flowchart TD
    C["Telegram bot token + chat id"] --> D["Shadow mode with alerts on the phone"]
    S["Stripe account"] --> P["Payments in test mode"]
    H["Hosting"] --> T["Track-record page public"]
```

| # | Item | What is needed | Owner |
| :--- | :--- | :--- | :--- |
| 1 | Momentum alert | Done 2026-12-22: a month-end change of the 12-month momentum rule now gives its alert on the first close of the new month | Done |
| 2 | Advice per holding time | Done 2026-12-22: separate lines for days, months and long term, because different rules fit each ([findings](#signal-findings)) | Done |
| 3 | Telegram alerts | Create a bot with BotFather, put `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `backend/.env`, redeploy. The sender already exists | Needs the token |
| 4 | Payments in test mode | Stripe account and test keys (phase 4 in [USER_MANAGEMENT.md](USER_MANAGEMENT.md)) | Needs the account |
| 5 | Hosting for the track-record page | Server and domain; the page is finished | Needs a decision |
| 6 | Docker on the second PC | Install Docker Engine in WSL there, clone the repo, run the redeploy script | Needs the PC |
| 7 | Real narrative audit (optional) | Default is the free rule-based news check. For an AI audit: `AUDIT_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` (or `openai` + `OPENAI_API_KEY`), keep `MONTHLY_CLOUD_BUDGET_USD` low | Optional, needs a key |

## Signal findings

Audit of 2026-12-22: 45 rules and 21 ways to choose between assets, up to 204 markets, fees included. The table covers
January 2000 to December 2026 for the 126 markets with prices for the whole time (return per year, average worst loss).

| | Stocks | Funds | Broad indices |
| :--- | :--- | :--- | :--- |
| Holding | 7.9%, 70% | 6.5%, 62% | 6.7%, 59% |
| Verdict plus deep falls (on trial) | 6.6%, 59% | 6.5%, 47% | 6.8%, 37% |
| Verdict, sell only at STAY OUT (now) | 5.8%, 52% | 5.5%, 42% | 6.4%, 34% |
| Verdict, sell at WAIT (before) | 4.0%, 44% | 4.2%, 31% | 4.8%, 24% |

- The verdict makes big losses smaller; it does not earn more than holding.
- Holding times need different rules: buying weakness for days, the trend for months. Nothing was reliable for weeks.
- MACD, Supertrend, Ichimoku, golden cross, candle patterns, fundamentals and machine learning gave no reliable advantage.
- The stock list holds only companies that still exist, so all stock results look better than they would have been.
- Combining signals: 1,984 combinations were chosen on 2000-2012 and checked on 2013-2026. The best one earned 9.9% a year on
  broad indices in the check years (verdict 8.5%, holding 11.8%). It is on trial for those only: on other funds it did
  worse than the verdict, and on stocks its losses were larger. The lead is small enough that it could be luck.
- News tone, policy uncertainty and war risk: 110 rules on 204 markets, none helped to time trades. News mostly follows prices.
- Buying after a VIX close above 40 and selling below 25, added to the verdict, gave a better return for the risk in both
  halves (2000-2012, 2013-2026), but with larger losses: broad indices 9.9% a year with a worst loss of 37% since 2013 (verdict
  8.5%, 30%). In 11 cases since 1998 it gained 10 times; in 2008 it lost 15% and was down 39% in between. On trial.
- Fed, inflation, jobs, results, option expiry and share-release dates, 2000 to 2026: none gave a direction that could be traded
  after costs. They only tell that the move can be larger, so the app uses them for the position size, not for signals.
- On results days large US stocks moved 3.2% against the market, on other days 1.0%.
- Setups of the trader Qullamaggie, 3,800 US stocks since 2005: breakouts lost 0.16 of the amount risked per trade, episodic
  pivots 0.02, about the same as random stocks. A green 10/20-day light made breakouts lose less. Both are on trial.
- Portfolios of well-known investors, September 2000 to December 2026 (per year, worst loss): S&P 500 8.0%, 55%; All Weather
  6.3%, 22%; Permanent 6.8%, 18%; dual momentum 9.5%, 32%; Keller's hybrid 9.4%, 21%. Since 2013 the S&P 500 beat all four.
- Picking US stocks by quality, value or Piotroski score since 2010: no lead large enough to rule out luck.
- 52 chart patterns on 116 markets, daily prices since 2000: 83,900 confirmed shapes reached their textbook target within 60 days in
  43.5% of the cases, random days with the same target and stop in 43.6%. The same on hourly (43.6% and 43.6%) and weekly prices
  (44.9% and 44.0%). No pattern with enough cases stood out, so patterns are information only.
- Recession and Fed against the 26 Ws of the S&P 500 since 1962 that broke out (16 reached their target). By the official recession
  dates, 2 of 10 worked in or up to nine months before a recession and 14 of 16 otherwise. Those dates come out months later. With
  what was known on the day it turns around: 6 of 7 worked with a recession visible in unemployment, 10 of 19 without, and 7 of
  those 9 failures came shortly before or early in a recession nobody could see yet. Early warning by interest rates: 6 of 11,
  without it 10 of 15. With rising rates the ones that worked took 78 trading days, otherwise 48. Shown as background only.
- Trades per asset, about 20 million combinations of signal, order and exit: only buying a short drop with a limit order kept
  winning on later years. Chosen on 1995-2019; Apple, Microsoft, Nvidia, SPY and QQQ 2020-2026: 324 trades, 82% won, 0.77% per
  trade after 0.1% costs, worst trade -20%. With a full range as limit: 157 trades, 87%, 1.47%. It failed on EUNL.DE, SXR8.DE,
  Bitcoin and Ethereum. Hourly trades, short selling and signals for one to six months gave nothing reliable. On trial.
- 1-hour playbook setups, 88 stocks and funds, March 2024 to December 2026: 1,173 trades, 15% won, 0.37 of the amount risked lost per
  trade. Bitcoin and Ether since 2018: 216 trades, +0.08, which can be luck. Not entering before macro releases and company
  results removed 30 and 14 trades, too few to tell whether it helps. The setups are marked experimental.
- All collected markets are used up as test data. Only new live trades can confirm a rule.

## Monetization path

Traderz is meant to be sold as a software tool ([MONETIZATION.md](MONETIZATION.md)). Order of steps, each one
unblocks the next:

| # | Step | What it takes | Status |
| :--- | :--- | :--- | :--- |
| 1 | Track record | Paper record of every live alert, ≥ 200 trades or 3+ months, losses included | Running since 2026-12-20 |
| 2 | No personal advice in the sold edition | `PERSONAL_ADVICE=false` hides keep/sell advice, exit plans, rebalancing amounts and alerts about own holdings | Done |
| 3 | News check without running costs | Rule-based headline check (warnings, good news, hype) instead of a paid AI call; AI audit stays optional | Done |
| 4 | Public track-record page | `/track-record`: every alert and setup with the time it was given and its result, losses included, nothing personal. To make it public it needs hosting on the internet | Done (page); hosting open |
| 5 | Legal check | Research done 2026-12-22 ([MONETIZATION](MONETIZATION.md)). Open: lawyer's answers, BaFin notification, disclosures on every recommendation, legal pages | Needs a lawyer |
| 6 | Data licences | Compared 2026-12-22: Twelve Data Venture, from $149/month. Open: written answer on add-ons and Xetra, then a provider in `market_provider.py` | Needs the provider's answer |
| 7 | Accounts and payments | Sign-in, one watchlist per user, subscription billing (Free / Pro / Premium); plan in [USER_MANAGEMENT.md](USER_MANAGEMENT.md) | Accounts, per-user data, plans and limits, data export and deletion, cancel and withdrawal buttons and draft legal pages (phases 1–3 and 5) done behind `AUTH_MODE=on`; legal texts wait for the lawyer; next: Stripe in test mode. Live payments after 5 and 6 |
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
