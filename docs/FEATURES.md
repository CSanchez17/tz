# Features

Everything the app does today (2026-12-26), what each feature shows and where its code is. Exact trading rules are in
[PLAYBOOK.md](PLAYBOOK.md), technical details in [ARCHITECTURE.md](ARCHITECTURE.md), plans in [ROADMAP.md](ROADMAP.md). The
**Guide** tab explains the same features inside the app.

> Research software. Not investment advice.

## Contents

- [Overview](#overview)
- [What counts in the advice](#what-counts-in-the-advice)
- [Dashboard: watchlist and chart](#dashboard-watchlist-and-chart)
- [Dashboard: what to do](#dashboard-what-to-do)
- [Dashboard: news and company](#dashboard-news-and-company)
- [Game tab](#game-tab)
- [Analysis tab](#analysis-tab)
- [Patterns tab](#patterns-tab)
- [Setups tab (on trial)](#setups-tab-on-trial)
- [Portfolio tab](#portfolio-tab)
- [Simulation tab](#simulation-tab)
- [Performance tab](#performance-tab)
- [Public track record](#public-track-record)
- [Alerts](#alerts)
- [Signals and models on trial](#signals-and-models-on-trial)
- [Data sources](#data-sources)
- [What runs when](#what-runs-when)
- [Accounts (off by default)](#accounts-off-by-default)
- [Operations](#operations)
- [Limits](#limits)
- [Where the code is](#where-the-code-is)

## Overview

```mermaid
flowchart LR
    P["Prices<br/>stocks · funds · indices · crypto"] --> R["Fixed rules in Python"]
    R --> V["What to do now"]
    R --> H["Hourly trade setups"]
    N["News · SEC filings · calendar"] --> B["Background information"]
    N -. "event and news check" .-> H
    V --> UI["Dashboard"]
    H --> UI
    B --> UI
    V --> A["Alerts<br/>app · desktop · Telegram"]
    H --> A
```

| Tab | What it is for |
| :--- | :--- |
| Dashboard | One symbol in detail: chart, advice, trade setup, buy plan, news, company check |
| Game | The move for Day, Month and Year for every asset, one card at a time, with its chart |
| Analysis | All symbols in one table, market regime, market mood, calendar |
| Patterns | Named chart patterns on the watchlist, and the library with examples |
| Setups | Daily search of about 3,700 US stocks for two setups on trial |
| Portfolio | What you own, profit or loss, exit plan, target weights |
| Simulation | Your own trades with pretend money, and 1,000 per asset and holding time traded by the app |
| Performance | Backtests, paper record, results of the hourly setups, model portfolios |
| Guide | Every feature and term in plain words, plus a guided tour |
| Users | Accounts; only for admins with `AUTH_MODE=on` |

Default watchlist: Apple, NVIDIA, Microsoft, SpaceX, Anthropic, SPY, QQQ, EUNL.DE, SXR8.DE, the S&P 500 index, Bitcoin, Ether.

## What counts in the advice

| Counts in the advice ("What to do now") | Can block an hourly setup | Information only |
| :--- | :--- | :--- |
| The four daily rules | Company results and big US releases, news check, risk limits | News marks, dots and news signal, coming events, company check, market mood, chart reading, chart patterns, everything on trial |

The market regime does not change "What to do now", but the buy plan uses it for the first purchase.

## Dashboard: watchlist and chart

| Feature | What it does |
| :--- | :--- |
| Watchlist | Last price, change since the previous close, the daily advice ("What to do now") and the hourly setup while there is one. Add US stocks, funds, indices (`^NDX`), Xetra (`.DE`) and crypto (`SOL/USD`); a symbol is added only if prices are found. Removing one keeps its history |
| Views | 1h, 1d, 1M and 1Y (daily candles), All (whole history in weekly candles, loaded when first opened) |
| Full size | The chart over the whole window |
| High and low | Date, highest and lowest price of the candle under the cursor, in every view; without a cursor the latest candle |
| Indicators | EMA 20/50/200, SMA 50/200, Bollinger Bands, volume, RSI, MACD, news dots, coming events. The choice is remembered |
| Buy and sell volume | Each volume bar split into buying and selling. An estimate from where the candle closed, used by no signal |
| Move | One line under the chart: what to do now and at which prices that changes. It is the move of the [Game tab](#game-tab) for the holding time followed. Arrows mark the closes where the move turned to buy or sell; dashed lines "Buy above" and "Sell below" show the next ones. An owned asset shows only the sell line. A pullback can also turn the Day move to buy, without a fixed price |
| Rule details | Button under the chart, off at first: arrows of one daily rule and the closes that switch the next rule; entry zone, stop and two targets of an hourly setup; support, resistance, breakouts and divergences of the chart reading |
| Chart patterns | Name, outline and deciding closes of the patterns in the current view; see [Patterns tab](#patterns-tab) |
| Measure | Change in percent and price, bars and days between two points |
| Drawings | Horizontal line, ray, trend line, vertical line; move, color, delete. Saved per symbol |
| USD / EUR | The chart in the other currency, with each day's exchange rate |
| News dots | Important news under the candle of that time; see [news](#dashboard-news-and-company) |
| Coming events | Hollow dots after the last candle: the next events up to 60 days ahead, with usual move and what to do. Estimated dates are marked |

## Dashboard: what to do

### Daily advice

Four rules run on closed daily bars:

| Rule | Buy | Sell |
| :--- | :--- | :--- |
| Trend | Close above the 200-day average | Close below it |
| Momentum | Month end, 12-month return positive | Month end, 12-month return negative |
| Breakout | Close above the 55-day high | Close below the 20-day low, or a stop of 2 ATR |
| RSI(2) pullback | Above the 200-day average and RSI(2) at 5 or lower | Close above the 5-day average |

| What to do now | Rules that say buy | Meaning |
| :--- | :--- | :--- |
| BUY / HOLD | 3 or 4 | Holding or buying with a stop fits the rules |
| HOLD | 2 | Keep it, don't add |
| WAIT | 1 | Don't buy more, keep what you own |
| STAY OUT | 0 | Sell |

The meaning stands as a title beside the word.

- **Always in view:** the move for the open symbol is directly below the menu on every page, with its Day, Month and Year move. **Details**
  opens the full box, **Play** opens the [Game tab](#game-tab). It is hidden behind the full-size chart.
- **Next close:** the exact prices that would change the advice, and what it would become.
- **Holding time:** separate lines for days (broad index funds only), months and long term. For an asset
  [held for months or years](#the-moves) the box points to its line.
- **Read aloud:** the browser speaks the advice, the reason and what is coming up; week and month background is optional.
- **Vertical rise warning:** a stock rose 50% or more in five days.
- **New listings:** below 253 trading days, a separate reading of the first-day range, highs and short averages, with
  the date each rule has enough history.

### Hourly setups

The playbook looks for a pullback in the daily trend with rising volume on the entry bar. The setups are marked **experimental**:
in the test they lost money on stocks and funds ([PLAYBOOK.md](PLAYBOOK.md)). New entries are blocked from two days before
company results and four hours before a macro release.

- **Playbook checks** list each condition with its value, so a missing setup is explained.
- **Trade ticket:** entry, stop, two targets, reward against risk, size, confidence and three reasons it could fail.
- **Size:** one stop costs at most 1% of the account (`MAX_RISK_PCT`).
- **Event filter:** no entry with results today or in the next two days, or a big US release within four hours.
- **News check:** rules search the headlines for hype and warnings and can block a buy. An AI model can do it instead, with a key
  and a monthly budget; it never sets prices or sizes.
- **Paper order:** sends the setup to an Alpaca paper account (US stocks and funds, needs keys).

### Plans

| Feature | What it does |
| :--- | :--- |
| Buy plan | Buys in thirds: now (only above the 200-day average and without a market headwind) and at the next support zones. Gives the largest position for 1% risk and the currency risk for euro buyers |
| Size before results | Within 14 days of a US company's results: the largest share of your capital to hold over them, from its past results days |
| Chart reading | Structure, support and resistance, breakouts, false breakouts, sweeps and RSI divergences in plain words, written by rules |

## Dashboard: news and company

```mermaid
flowchart LR
    Y["Yahoo or Finnhub"] --> M["One list,<br/>same story shown once"]
    F["Six news sites"] --> M
    O["Company channels<br/>(official)"] --> M
    S["SEC filings"] --> M
    M --> T["Good · Bad · Neutral<br/>with the reason"]
    T --> C["News card"]
    T --> D["Dots on the chart"]
    T --> G["News signal<br/>last 3 days"]
```

| Feature | What it does |
| :--- | :--- |
| News sources | Yahoo Finance (Finnhub with a key), MarketWatch, Fox Business, The New York Times, BBC, TechCrunch, CryptoSlate and SEC filings |
| Company channels | NVIDIA, SpaceX, Anthropic (empty so far), Microsoft (important news only), Ethereum, Bitcoin Core. Marked "official" |
| Marks | Each headline is good, bad or neutral for the symbol, by word rules, with the reason. ▲ ▼ ● replace the mark with your own |
| Important news | CEO change, new product, merger, deal called off and milestone keep a neutral mark, because the headline does not tell the direction |
| SEC filings in plain words | For management changes and "other events", the sentence that says what happened. About four years back |
| News dots | Important news gets the color of the first close after it if the move was larger than a normal day, otherwise grey. Past results days are colored too. Other headlines are saved since 2026-12-23 |
| News signal | Good, Bad, Mixed or None from the marked headlines of the last three days. Price reports do not count |
| Results line | Within 14 days: the results date, how much the stock usually moves on such days, and the size |
| Why did it move? | After a move of 2.5 times a normal day: results, whole market or the headlines of that day |
| Company check | Return on capital, debt, price against profit and nine health checks (Piotroski), from SEC filings. US companies; no health checks for banks and insurers |

## Game tab

All assets on the left, each with its move for Day, Month and Year. On the right the open card and the chart for it: daily candles for
Day, the last year for Month and Year.

- **One card at a time:** **Got it** checks a card and opens the next one. Sales come first, then assets whose advice changed since they
  were last checked, then the order of the watchlist.
- **Lights** name every rule and light up when it says buy. For Day, the closes that switch the next light are shown.
- **Sell price:** the close where each move turns to sell (for Year, to keep only half), with the first day it can happen, or why
  there is none. It is a level of the rules, not a forecast. The list shows it under every move; Day also shows the stop and targets of
  an owned asset's exit plan.
- **Result:** when every card is checked, the page lists what to sell, buy, keep and wait for.
- **Again:** a card opens again after its next close (daily or month end) or when its advice changes. The browser remembers what was
  checked, so PC and phone each have their own round.
- **Keys:** → next card, ↑ and ↓ another asset, D, M and Y the holding time.
- **Credits:** 12,000 of pretend money in the base currency. Every card can buy, sell half and sell all; the account's worth and result
  stand above the list.
- **Auto mode** (off at first): the app trades the credits by the move followed for each asset. "You can buy" buys for 1,000,
  "Sell" sells everything, "Keep only half" sells half once. It checks right away and every 15 minutes, and trades only while
  the exchange is open. The exit plan does not count. What was bought by hand is sold by the same moves, and trading by hand is off.
- **Trades** lists what the credits are in and every trade: when, price, result, who made it and why.
- With `PERSONAL_ADVICE=false` every card shows both cases, owned and not owned.
- No points, streaks, rankings or messages that push to trade.

### The moves

| Follow | Lights on | In the Portfolio | Not in the Portfolio |
| :--- | :--- | :--- | :--- |
| Day | 3 or 4 of 4 | Keep it | You can buy |
| Day | 2 | Keep it | Wait |
| Day | 1 | Keep it, don't buy more | Wait |
| Day | 0 | Sell | Wait |
| Month | 2 or 3 of 3 | Keep it | You can buy |
| Month | 1 | Keep it, don't buy more | Wait |
| Month | 0 | Sell | Wait |
| Year, broad index fund | none needed | Keep it | You can buy |
| Year, stock or crypto | 1 or 2 of 2 | Keep it | You can buy |
| Year, stock or crypto | 0 | Keep only half | Wait |

- **Follow one:** the choice is made once per asset and saved in the database, the same on PC and phone. Without a choice it is Day. The
  watchlist, the Portfolio and the read-aloud summary follow it.
- **Suggestion:** Year for broad index funds, Month for the rest, Day for assets without a year of prices.
- **Day:** the four daily rules. The move is also Sell when the price closed below the stop of a position's exit plan.
- **Month and Year lights:** higher than 12 months ago, above the 10-month average, higher 6 months ago than 12 months ago. Year uses the
  first two. They are checked after the last trading day of the month; prices in between change nothing.
- **No move** without enough prices or while only saved prices are available. A new asset shows the date of its first Month and Year move.
- Alerts and exit plans stay daily. The Simulation tab trades all three. The Month and Year rules are recorded on [trial](#signals-and-models-on-trial).

## Analysis tab

| Feature | What it does |
| :--- | :--- |
| Overview table | Advice, state of the four rules, news signal and signals on trial for every symbol |
| Market regime | Tailwind or headwind: S&P 500 trend, RSI, breadth, VIX, plus EUR/USD |
| 10/20-day light | Only for breakout trades; changes nothing else |
| Market mood | News tone, fear (VIX), policy uncertainty and war risk against the last three years |
| Market calendar | Next 30 days: Fed, inflation, jobs, results, option expiries, holidays and short days, share releases of SpaceX and Anthropic |

A banner on the dashboard shows the high-impact days of the next three days.

## Patterns tab

52 patterns in five groups: reversal (W, M, head and shoulders), continuation (flags, pennants, cup), between two lines
(triangles, wedges, channels), harmonic (Gartley, Bat, Butterfly, Crab) and candles. Fixed rules find them; no picture or AI.

| Feature | What it does |
| :--- | :--- |
| On your watchlist now | Open and just decided patterns per symbol for hour, day, month and year; a click opens that chart view |
| Recession and Fed | US recession visible or not (unemployment), early warning (10-year against 3-month interest rate) and Fed direction, each with how 26 earlier Ws of the S&P 500 ended in that situation. One line of it stands under the patterns of the chart reading, except for crypto |
| Library | A drawn example per pattern, what confirms and cancels it, and its test result. The app must recognise each example itself; a test checks it |
| Real examples | The latest decided cases on the daily prices of your symbols, good and bad ones |

| View | Candles | Patterns |
| :--- | :--- | :--- |
| 1h | Hourly | All sizes |
| 1d | Daily | All sizes |
| 1M | Daily | Started in the last 30 days |
| 1Y | Daily | Large ones of the last 12 months |
| All | Weekly | All sizes; loaded when first opened |

If the price source does not answer in time, patterns rest on saved prices. They are then marked with the last candle they
include and load again every 30 seconds until they are current.

Information only: no alert and no effect on the advice, because they were no better than random days
([test](ROADMAP.md#signal-findings)). Elliott waves are left out, because their count is not a fixed rule.

## Setups tab (on trial)

- Once a day after the US close, the app searches about 3,700 US stocks for **breakouts** and **episodic pivots**.
- Each find becomes a pretend trade, next to random stocks bought on the same day.
- As fixed rules, both lost money in a test since 2005. They give no alert and are not part of the advice.
- `MARKET_SCAN=false` turns it off; it is always off with `AUTH_MODE=on`.

## Portfolio tab

| Feature | What it does |
| :--- | :--- |
| Positions | Symbol, quantity, buy price and date, typed in by hand. No connection to a broker |
| Result | Value and profit or loss per position and currency |
| Advice | Keep, don't add or consider selling, with the close that would change it |
| Exit plan | Stop 2 ATR below the buy price, targets at 2 and 3 times the risk, trailing stop 3 ATR below the highest close |
| Target weights | Wanted share per symbol; a message when it drifts more than 5 percentage points |
| You against the S&P 500 | The same money in an S&P 500 fund on the same days |

`PERSONAL_ADVICE=false` removes keep or sell advice, exit plans, rebalancing amounts and alerts about your own holdings.

## Simulation tab

Only pretend money; no order goes to a broker. Every asset on the watchlist takes part, indices included.

| Feature | What it does |
| :--- | :--- |
| Your trades | The credits of the [Game tab](#game-tab): buy and sell by hand with 12,000 of the base currency at the latest hourly price; shows cash, holdings and the result of each sale |
| The app trades | 1,000 per watched asset and holding time, traded by the Day, Month and Year moves, with every trade and next to buying and holding |

## Performance tab

| Feature | What it does |
| :--- | :--- |
| Strategy backtest | The four daily rules per symbol against buy and hold: return, worst loss, Sharpe, win rate. The last 30% is shown separately; fees and slippage included, taxes not |
| Paper record | Every live buy and sell alert as a pretend trade. A test on new prices, not a backtest |
| Hourly setups | Win rate, profit factor and average result; blocked setups are tracked to see if the news check helps |
| Model portfolios | Four portfolios of well-known investors against the S&P 500, with 10,000 USD of pretend money each |
| AI spending | Cost of the current month against the budget |

## Public track record

`/track-record` is a read-only page with every strategy alert and hourly setup, the time it was given and how it ended, losses
included. It shows no positions, no advice and nothing on trial.

Search engines and AI crawlers are asked to stay away until `SEARCH_INDEXING=true`. Then they may list the start page and
the track record; its results by strategy are readable without JavaScript.

## Alerts

| Alert | When |
| :--- | :--- |
| Strategy | A daily rule turns to buy or sell |
| Hourly setup | A long or short setup passes all checks |
| Advice changed | "What to do now" changes |
| Stop, target | A position reaches its stop or a target |
| Results | Results of a stock you own are close |
| Gap | Something you own opens 3% or more away |
| Market event | A big market day today or tomorrow |
| Rebalance | A holding drifted from its target weight |

They appear in the app, on the desktop (**Alerts** button, the tab must stay open) and on Telegram if configured. Desktop
notifications cover all but hourly setups.

## Signals and models on trial

None of these count in the daily advice, send alerts or appear in the public track record.

| Trial | Rule |
| :--- | :--- |
| Deep fall | Stocks and funds: buy at RSI(14) below 30, sell above 50 |
| Combined signal | Broad index funds: two trends plus a market filter, smaller size in restless markets |
| Extreme fear | All but crypto: buy when the VIX closes above 40, sell below 25 |
| Dip trade | Apple, Microsoft, Nvidia, SPY and QQQ: after a weak 10 days and a weak day, a limit order below the close for the next session; sold at the first close in profit or after 5 trading days. Two limit depths. The Analysis tab shows the open order or trade |
| Month and Year moves | The rules [above](#the-moves), for every watched asset. They are shown as advice only when that holding time is chosen |
| Setups | Breakouts and episodic pivots, see [above](#setups-tab-on-trial) |
| Model portfolios | All Weather, Permanent Portfolio, dual momentum, hybrid allocation |
| News score | Saves headlines and their score daily, to test later if they say anything about prices |

What was tested and why most ideas were rejected: [ROADMAP.md](ROADMAP.md#signal-findings).

## Data sources

| Data | Source | Without it |
| :--- | :--- | :--- |
| Stocks, funds, indices | Alpaca with keys, otherwise Yahoo Finance | Saved prices, with a warning |
| Missing daily prices, US stocks and funds | Twelve Data with a free key (`TWELVE_DATA_API_KEY`) | The day is estimated from hourly prices and marked |
| Crypto | Kraken | Saved prices, with a warning |
| News | See [news](#dashboard-news-and-company) | The other sources still show |
| Filings, company numbers | SEC | US companies only |
| Results dates | Yahoo or Finnhub | Asked again after 15 minutes |
| Fed, inflation, jobs dates | Official schedules, stored in the code until the end of 2027 | Must be extended in autumn 2027 |
| Recession and Fed check | US Bureau of Labor Statistics, New York Fed, Yahoo Finance | That part says "No data right now" |
| Market mood | San Francisco Fed, policy uncertainty and geopolitical risk indices, VIX | That line stays empty |

News feeds and Yahoo prices are for personal use. The feeds, the company channels, the Setups tab and the model portfolios are
therefore off with `AUTH_MODE=on` ([MONETIZATION.md](MONETIZATION.md)).

## What runs when

Only while the app is running and with `SCHEDULER_ENABLED=true`. Minutes of each hour:

| Minute | Job |
| :--- | :--- |
| 2, 17, 32, 47 | Scan: signals and alerts. Stocks and funds around their exchange hours, crypto day and night |
| 9, 39 | Save headlines and read new SEC filings, day and night |
| 40 | Search all US stocks, if a trading day has ended since the last search |
| 50 | Update the model portfolios |
| 5, 20, 35, 50 | Simulation and auto mode: trade the assets whose exchange is open |

**Scan now** starts a scan at any time. A TradingView alert can also start one (`/api/webhook/tradingview`, needs `WEBHOOK_SECRET`).

## Accounts (off by default)

With `AUTH_MODE=on`:

- Register with email confirmation, sign in and out, reset the password.
- Own watchlist, positions, target weights, drawings and news marks per account; market data is shared.
- Plans: Free 3 symbols, Pro 30, Premium 100 with crypto. Payments are not built yet.
- Admins see all accounts, change plans and disable accounts, and the cancellations and withdrawals received.
- Footer on every page: "Verträge hier kündigen" (cancel without signing in) and "Vertrag widerrufen" (withdraw
  within 14 days), both confirmed on screen and by email; imprint, terms, privacy policy and risk notice (drafts until
  a lawyer checks them).
- Account page: plan, "Download my data" (everything stored, as JSON) and "Delete account" (with the password).

Details: [USER_MANAGEMENT.md](USER_MANAGEMENT.md).

## Operations

| Feature | What it does |
| :--- | :--- |
| Docker | App and PostgreSQL with one command (`redeploy.bat` or `./redeploy.sh`); data is kept |
| Database updates | Run by themselves at every start |
| Without internet | Saved prices within seconds, clearly marked; no new alerts from old prices |
| Live updates | New signals and alerts appear without reloading the page |
| Demo mode | `DATA_MODE=demo`: made-up prices, no keys needed |
| AI assistants | MCP server at `/mcp`: an assistant can read advice, news, setups, market state, events, portfolio and track record. Read-only, only with `AUTH_MODE=off` |
| Backtest command | `python -m app.backtest SPY --asset-class ETF` |
| Tests | `test.bat` or `./test.sh`, only Docker needed |

Setup and commands: [README.md](../README.md).

## Limits

- The app does not trade. The only order it can send goes to an Alpaca **paper** account.
- Yahoo prices are unofficial and can arrive late or with gaps. A missing day is filled in if Yahoo sends it within the next ten trading days, or from Twelve Data (US stocks and funds, needs a free key). Until then the day is estimated from hourly prices and marked: the close is usually within 0.1 %, the volume too low. The Setups tab and the model portfolios do not use estimates.
- Marks and reasons of news come from word rules and can be wrong. The first close after a news item can have other causes.
- Results dates are estimates until the company confirms them.
- In rising markets, the daily rules usually earn less than holding, in exchange for smaller losses.

## Where the code is

Paths: `core`, `services` and `agents` are in `backend/app`, components in `frontend/src/components`.

| Feature | Backend | API | Screen |
| :--- | :--- | :--- | :--- |
| Watchlist | `services/watchlist.py`, `services/quotes.py` | `/api/watchlist` | `Watchlist.tsx` |
| Chart, indicators, currency | `core/indicators.py`, `services/fx.py` | `/api/candles` | `TradingChart.tsx` |
| Drawings | `main.py` | `/api/drawings` | `chart/drawings.ts` |
| Game, line below the menu | uses `services/analysis.py`, `services/positions.py` | `/api/analysis`, `/api/positions` | `Game.tsx`, `AdviceBar.tsx`, `src/round.ts` |
| Move on the chart, buy price | `core/moves.py`, `services/holding.py` | part of `/api/strategies` and `/api/analysis` | `TradingChart.tsx`, `src/round.ts` |
| Sell price | `core/sell_price.py`, `services/holding.py` | part of `/api/analysis` | `Game.tsx` |
| Month and Year moves | `core/holding.py`, `services/holding.py`, `services/watchlist.py` | `/api/holding-time`, part of `/api/analysis` | `Game.tsx`, `src/round.ts` |
| Daily advice | `core/strategies.py`, `services/analysis.py` | `/api/strategies`, `/api/analysis` | `VerdictBox.tsx`, `TechnicalAnalysis.tsx`, `Analysis.tsx` |
| Hourly setups | `core/playbook.py`, `core/risk_engine.py`, `pipeline.py` | `/api/signals`, `/api/checks` | `SignalPanel.tsx`, `PlaybookChecks.tsx` |
| News check of a setup | `agents/news_check.py`, `agents/forensic_auditor.py` | part of `/api/signals` | `SignalPanel.tsx` |
| Paper order | `services/broker.py` | `/api/signals/{id}/paper-order` | `SignalPanel.tsx` |
| Buy plan | `core/buy_plan.py` | `/api/buy-plan` | `BuyPlan.tsx` |
| Chart reading | `core/chart_read.py`, `core/chart_commentary.py` | `/api/chart-read` | `ChartReading.tsx` |
| Chart patterns, library | `core/patterns.py`, `core/pattern_library.py`, `core/pattern_stats.py`, `services/patterns.py` | `/api/patterns`, `/api/patterns/library` | `Patterns.tsx`, `PatternChart.tsx`, `chart/patterns.ts` |
| New listings | `core/young_listing.py` | `/api/strategies` | `TechnicalAnalysis.tsx` |
| Read aloud | `core/brief.py` | `/api/brief` | `SpokenSummary.tsx` |
| News and marks | `services/news_sources.py`, `services/filings.py`, `agents/news_tone.py` | `/api/news`, `/api/news-marks`, `/api/news-signals` | `NewsCard.tsx`, `NewsMark.tsx` |
| News dots | `services/chart_news.py` | `/api/chart-news` | `chart/NewsDots.tsx` |
| Recession and Fed check | `services/economy.py` | `/api/patterns/background` | `PatternBackground.tsx` |
| Calendar, coming events | `services/events.py` | `/api/events`, `/api/chart-events` | `MarketCalendar.tsx`, `TodayBanner.tsx`, `chart/NewsDots.tsx` |
| Results line, reason for a move | `services/background.py` | `/api/background` | `NewsCard.tsx` |
| Company check | `services/quality.py` | `/api/quality` | `CompanyCheck.tsx` |
| Regime, mood | `services/regime.py`, `services/mood.py` | `/api/regime`, `/api/mood` | `MarketRegime.tsx`, `MarketMood.tsx` |
| Setups | `core/setups.py`, `services/market_scan.py` | `/api/setups` | `Setups.tsx` |
| Portfolio, exit plan, weights | `services/positions.py`, `core/exit_plan.py` | `/api/positions`, `/api/targets` | `Portfolio.tsx` |
| Performance, paper record | `core/outcome.py`, `core/paper.py` | `/api/performance`, `/api/paper`, `/api/strategies/backtest` | `Performance.tsx`, `PaperRecord.tsx`, `StrategyBacktest.tsx` |
| Simulation | `services/simulation.py`, `services/practice.py` | `/api/simulation`, `/api/practice` | `Simulation.tsx`, `Practice.tsx` |
| Credits, auto mode | `services/practice.py`, `services/auto_trade.py` | `/api/practice/auto` | `Credits.tsx`, `practice.ts` |
| Model portfolios | `core/model_portfolios.py`, `services/model_portfolios.py` | `/api/model-portfolios` | `ModelPortfolios.tsx` |
| Track record | `main.py` | `/api/track-record` | `TrackRecord.tsx` |
| Search engines, page titles | `web.py` | `/robots.txt`, `/sitemap.xml` | `index.html` |
| AI assistants (MCP) | `mcp_server.py` | `/mcp` | |
| Alerts | `services/smart_alerts.py`, `services/telegram_notifier.py` | `/api/alerts`, `/api/smart-alerts` | `AlertFeed.tsx`, `notify.ts` |
| Jobs | `scanner.py` | `/api/scan` | `App.tsx` |
| Accounts, plans, admin | `auth.py`, `plans.py`, `admin.py` | `/api/auth/*`, `/api/admin/*` | `Auth.tsx`, `AdminUsers.tsx` |
| Own data, legal pages, consumer buttons | `account.py`, `legal.py`, `legal/*.md` | `/api/account/*`, `/api/legal/*` | `Account.tsx`, `Legal.tsx` |

The full API is listed at `/docs` of the running app.
