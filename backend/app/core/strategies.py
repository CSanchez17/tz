"""Classic technical-analysis strategies on closed daily bars, long or flat.

Each strategy is a deterministic state machine over the bar history: the decision on bar i uses data up to and including
the close of bar i, and the trade is taken at that close. The same code produces the live state (last bar) and the
backtest, so what the dashboard shows is exactly what was tested.

Evidence matters more than the number of indicators. Studies that correct for data snooping (Zarrabi et al. 2023,
6,406 rules on 41 stock indices) find that simple rules lost their edge on stock indices after
costs, while trend following on broad asset classes (Faber 2007/2018; Hurst, Ooi & Pedersen 2017) mostly reduced
drawdowns rather than raising returns. Treat these as decision aids and check each one's backtest per symbol.
"""

from dataclasses import dataclass
from typing import Callable, Literal

import numpy as np
import pandas as pd

from app.config import settings
from app.core.indicators import atr, rsi

Action = Literal["BUY", "SELL", "HOLD", "WAIT"]


class InsufficientHistory(ValueError):
    pass


@dataclass(frozen=True)
class Strategy:
    id: str
    name: str
    kind: str
    rules: str
    evidence: str
    source: str
    positions: Callable[[pd.DataFrame], "Positions"]
    min_bars: int = 200  # daily bars the rule needs before it can decide (indicator warm-up)


@dataclass
class Positions:
    held: pd.Series  # bool per bar: long after this bar's close
    exit_level: pd.Series  # price whose daily close below it ends the trade (NaN if none)
    entry_level: pd.Series  # price whose daily close above it starts a trade (NaN if not a level rule)
    ready: pd.Timestamp | None = None  # first bar on which the rule could decide (end of indicator warm-up)
    seen_after: int = 0  # bars until a change can be known: a month end shows only once the next month has a bar


def prepare(daily: pd.DataFrame) -> pd.DataFrame:
    df = daily.copy()
    df["sma5"] = df["close"].rolling(5).mean()
    df["sma200"] = df["close"].rolling(200).mean()
    df["rsi2"] = rsi(df["close"], 2)
    df["atr20"] = atr(df, 20)
    df["high55"] = df["high"].rolling(55).max().shift(1)
    df["low20"] = df["low"].rolling(20).min().shift(1)
    df["ret252"] = df["close"] / df["close"].shift(252) - 1
    return df


def _trend_sma200(df: pd.DataFrame) -> Positions:
    held = (df["close"] > df["sma200"]) & df["sma200"].notna()
    return Positions(held, df["sma200"].where(held), df["sma200"].where(~held))


def _tsmom(df: pd.DataFrame) -> Positions:
    # Rebalance on the last trading day of each month, as in the time-series momentum literature.
    months = pd.Series(df.index.tz_localize(None).to_period("M"), index=df.index)
    month_end = months != months.shift(-1)
    month_end.iloc[-1] = False  # the current month is not over yet
    signal = (df["ret252"] > 0).where(month_end & df["ret252"].notna())
    held = signal.ffill().fillna(False).astype(bool)
    nan = pd.Series(np.nan, index=df.index)
    return Positions(held, nan, nan, signal.first_valid_index(), seen_after=1)


def _donchian(df: pd.DataFrame) -> Positions:
    held = np.zeros(len(df), dtype=bool)
    exit_level = np.full(len(df), np.nan)
    stop = np.nan
    close, hi55, lo20, a = df["close"].to_numpy(), df["high55"].to_numpy(), df["low20"].to_numpy(), df["atr20"].to_numpy()
    for i in range(len(df)):
        was = held[i - 1] if i else False
        if not was:
            if not np.isnan(hi55[i]) and close[i] > hi55[i] and not np.isnan(a[i]):
                held[i], stop = True, close[i] - 2 * a[i]  # Turtle 2N stop
        else:
            held[i] = not (close[i] < lo20[i] or close[i] < stop)
        if held[i]:
            exit_level[i] = max(lo20[i], stop) if not np.isnan(lo20[i]) else stop
    held_s = pd.Series(held, index=df.index)
    return Positions(held_s, pd.Series(exit_level, index=df.index), df["high55"].where(~held_s))


def _rsi2(df: pd.DataFrame) -> Positions:
    held = np.zeros(len(df), dtype=bool)
    close, sma5, sma200, r2 = (df[c].to_numpy() for c in ("close", "sma5", "sma200", "rsi2"))
    for i in range(len(df)):
        was = held[i - 1] if i else False
        if not was:
            held[i] = bool(close[i] > sma200[i] and r2[i] <= 5)
        else:
            held[i] = not close[i] > sma5[i]
    held_s = pd.Series(held, index=df.index)
    nan = pd.Series(np.nan, index=df.index)
    return Positions(held_s, nan, nan)


STRATEGIES: list[Strategy] = [
    Strategy(
        "trend_sma200",
        "Trend filter (200-day SMA)",
        "Trend following",
        "Long while the daily close is above the 200-day simple moving average, flat below it.",
        "Faber (2007, updated 2018): on US stocks 2006-2016 out of sample, similar return to buy-and-hold with about half "
        "the volatility and a 16.7% instead of 51% max drawdown. Lags in sideways markets (whipsaws).",
        "https://www.etf.com/sections/index-investor-corner/swedroe-why-financial-trends-persist",
        _trend_sma200,
    ),
    Strategy(
        "tsmom_12m",
        "Time-series momentum (12 months)",
        "Trend following",
        "On the last trading day of each month: long if the 12-month return is positive, otherwise flat until next month.",
        "Hurst, Ooi & Pedersen (2017): positive in every decade since 1880 across 67 futures markets, and positive in 8 "
        "of the 10 worst 60/40 drawdowns. Single-asset results are much noisier than the diversified portfolio.",
        "https://www.etf.com/sections/index-investor-corner/swedroe-why-financial-trends-persist",
        _tsmom,
        253,
    ),
    Strategy(
        "donchian_55_20",
        "Donchian breakout (55/20, Turtle)",
        "Breakout",
        "Buy when the close breaks above the prior 55-day high. Exit on a close below the prior 20-day low or 2x ATR(20) "
        "under the entry, whichever is higher.",
        "Classic Turtle rules. Channel breakouts were among the 2,040 breakout rules that showed no significant edge on "
        "stock indices after costs since the 2000s (Zarrabi et al. 2023). Works better on trending assets like crypto.",
        "https://link.springer.com/10.1007/s11408-023-00433-2",
        _donchian,
        56,
    ),
    Strategy(
        "rsi2_meanrev",
        "RSI(2) pullback (Connors)",
        "Mean reversion",
        "Only above the 200-day SMA: buy when the 2-day RSI closes at 5 or below. Sell on the first close above the 5-day "
        "SMA. The original has no stop loss.",
        "Larry Connors' short-term rule for liquid stock indices; documented by StockCharts. Many small wins and rare large "
        "losses, so position size matters. Edge has weakened since publication.",
        "https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/rsi-2",
        _rsi2,
    ),
]
BY_ID = {s.id: s for s in STRATEGIES}


def _deep_fall(df: pd.DataFrame) -> Positions:
    r14 = rsi(df["close"], 14)
    held = pd.Series(np.select([r14 < 30, r14 > 50], [1.0, 0.0], np.nan), index=df.index).ffill() == 1
    nan = pd.Series(np.nan, index=df.index)
    return Positions(held, nan, nan)


# On trial: recorded as pretend trades only. Not in STRATEGIES, so it never counts in the verdict and never sends an alert.
DEEP_FALL = Strategy(
    "test_deep_fall",
    "Deep fall (test)",
    "Mean reversion",
    "Buy when the 14-day RSI closes below 30, sell when it closes above 50. Stocks and ETFs only.",
    "Own test on 204 markets: helped stocks and funds on average, with larger worst losses and about a 13% chance of being luck.",
    "",
    _deep_fall,
)


def deep_fall_state(daily: pd.DataFrame, asset_class: str) -> dict | None:
    """State of the rule on trial, or None where it does not apply (crypto, indices, short history)."""
    if asset_class not in ("STOCK", "ETF") or len(daily) < DEEP_FALL.min_bars:
        return None
    held = DEEP_FALL.positions(daily).held
    now, before = bool(held.iloc[-1]), bool(held.iloc[-2])
    since = held[~held].index.max() if now else None
    first = held.index[held.index > since][0] if now and since is not None else None
    return {
        "in_position": now,
        "started": now and not before,
        "since": first.isoformat() if first is not None else None,
        "rsi": round(float(rsi(daily["close"], 14).iloc[-1]), 1),
    }


def _guidance(action: Action, close: float, p: Positions, entry_px: float | None, since: str | None = None) -> str:
    exit_lvl, entry_lvl = p.exit_level.iloc[-1], p.entry_level.iloc[-1]
    if action == "BUY":
        text = f"Buy signal at the close ({close:.2f})."
        return text + (f" Exit on a daily close below {exit_lvl:.2f}." if exit_lvl == exit_lvl else "")
    if action == "HOLD":
        gain = f" Open trade {((close / entry_px) - 1) * 100:+.1f}% since entry at {entry_px:.2f}." if entry_px else ""
        if since:
            gain = f" Long since before {since} (start of the loaded history), so the entry price is unknown."
        level = f" Exit on a daily close below {exit_lvl:.2f} ({(exit_lvl / close - 1) * 100:+.1f}% away)." if exit_lvl == exit_lvl else ""
        return "Stay long." + level + gain
    if action == "SELL":
        return f"Exit signal of this rule at the close ({close:.2f}). Sell when no rule is long any more (STAY OUT)."
    trigger = f" A daily close above {entry_lvl:.2f} ({(entry_lvl / close - 1) * 100:+.1f}%) would trigger a buy." if entry_lvl == entry_lvl else ""
    return "Stay out." + trigger


def current_states(daily: pd.DataFrame) -> list[dict]:
    """Latest state of every strategy on closed daily bars (from add_features or raw OHLCV)."""
    df = prepare(daily)
    close = float(df["close"].iloc[-1])
    out = []
    for s in STRATEGIES:
        if len(df) < s.min_bars:  # e.g. a recent IPO
            out.append(
                {
                    "id": s.id,
                    "name": s.name,
                    "kind": s.kind,
                    "action": "WAIT",
                    "in_position": False,
                    "guidance": f"Not enough history yet: this rule needs {s.min_bars} daily bars, {len(df)} available.",
                    "exit_level": None,
                    "entry_level": None,
                    "entry_ts": None,
                    "entry_price": None,
                    "ready": False,
                    "rules": s.rules,
                    "evidence": s.evidence,
                    "source": s.source,
                }
            )
            continue
        p = s.positions(df)
        back = 2 + p.seen_after
        now, before = bool(p.held.iloc[-1]), bool(p.held.iloc[-back]) if len(p.held) >= back else False
        action: Action = "BUY" if now and not before else "SELL" if before and not now else "HOLD" if now else "WAIT"
        entry_ts = entry_px = since = None
        if now:
            starts = p.held & ~p.held.shift(1, fill_value=False)
            entry_ts = starts[starts].index[-1]
            ready = p.ready if p.ready is not None else df["sma200"].first_valid_index()
            if ready is not None and entry_ts <= ready:  # trade began during the warm-up: real entry not in the data
                since, entry_ts = entry_ts.date().isoformat(), None
            else:
                entry_px = float(df.loc[entry_ts, "close"])
        out.append(
            {
                "id": s.id,
                "name": s.name,
                "kind": s.kind,
                "action": action,
                "in_position": now,
                "guidance": _guidance(action, close, p, entry_px, since),
                "exit_level": _num(p.exit_level.iloc[-1]),
                "entry_level": _num(p.entry_level.iloc[-1]),
                "entry_ts": entry_ts.isoformat() if entry_ts is not None else None,
                "entry_price": entry_px,
                "ready": True,
                "rules": s.rules,
                "evidence": s.evidence,
                "source": s.source,
            }
        )
    return out


OOS_SHARE = 0.3  # last 30% of the bars are out of sample: the rules were fixed before, nothing is fitted on them


def _stats(strat: pd.Series, ret: pd.Series) -> dict:
    """Return, CAGR, max drawdown and Sharpe (daily, annualised with 252, no risk-free rate) for strategy and buy-and-hold."""
    equity, bh = (1 + strat).cumprod(), (1 + ret).cumprod()
    years = max((strat.index[-1] - strat.index[0]).days / 365.25, 1e-9)

    def sharpe(r: pd.Series) -> float | None:
        sd = r.std()
        return round(float(r.mean() / sd * 252 ** 0.5), 2) if sd > 0 else None

    return {
        "period": [strat.index[0].date().isoformat(), strat.index[-1].date().isoformat()],
        "return_pct": _pct(equity.iloc[-1] - 1),
        "cagr_pct": _pct(equity.iloc[-1] ** (1 / years) - 1),
        "max_drawdown_pct": _pct((equity / equity.cummax() - 1).min()),
        "sharpe": sharpe(strat),
        "buy_hold_return_pct": _pct(bh.iloc[-1] - 1),
        "buy_hold_cagr_pct": _pct(bh.iloc[-1] ** (1 / years) - 1),
        "buy_hold_max_drawdown_pct": _pct((bh / bh.cummax() - 1).min()),
        "buy_hold_sharpe": sharpe(ret),
    }


def backtest(daily: pd.DataFrame, strategy_id: str) -> dict:
    """Trade at the signal bar's close, pay fee + slippage per side, compare with buy-and-hold over the same bars.

    The rule parameters are the published defaults and are never tuned on this data. The last OOS_SHARE of the
    bars is reported separately as out of sample.
    """
    full = prepare(daily)
    if full["sma200"].first_valid_index() is None or len(full) < BY_ID[strategy_id].min_bars + 20:
        raise InsufficientHistory(f"{len(full)} daily bars; a backtest needs about a year of history")
    start = full.index.get_loc(full["sma200"].first_valid_index())  # skip the indicator warm-up
    held = BY_ID[strategy_id].positions(full).held.iloc[start:].astype(float)
    df = full.iloc[start:]
    ret = df["close"].pct_change().fillna(0.0)
    cost = (settings.fee_bps + settings.slippage_bps) / 10_000
    trades = held.diff().abs().fillna(held.iloc[0])
    strat = held.shift(1, fill_value=0.0) * ret - trades * cost
    equity = (1 + strat).cumprod()

    entries = held.diff().fillna(held.iloc[0]) > 0
    exits = held.diff().fillna(0) < 0
    pnl: list[float] = []
    entry = None
    for ts in df.index:
        if entries[ts]:
            entry = equity[ts]
        if exits[ts] and entry:
            pnl.append(equity[ts] / entry - 1)
            entry = None
    split = int(len(df) * (1 - OOS_SHARE))
    oos = _stats(strat.iloc[split:], ret.iloc[split:]) if len(df) - split >= 60 else None
    return {
        "id": strategy_id,
        "name": BY_ID[strategy_id].name,
        **_stats(strat, ret),
        "trades": len(pnl),
        "open_trade": bool(held.iloc[-1]),
        "win_rate": round(sum(x > 0 for x in pnl) / len(pnl), 3) if pnl else None,
        "exposure_pct": _pct(held.mean()),
        "out_of_sample": oos,
    }


def _num(x: float) -> float | None:
    return None if x != x else round(float(x), 6)


def _pct(x: float) -> float:
    return round(float(x) * 100, 2)


def _classify(longs: int, n: int) -> tuple[str, str, str]:
    """Buy at BUY / HOLD, sell only at STAY OUT. Selling already at WAIT gave up more in missed rises than it saved."""
    share = longs / n
    if share >= 0.75:
        return (
            "BUY / HOLD",
            f"Strong: {longs} of {n} rules are long",
            "The trend is up. Holding, or buying with a stop, is in line with the rules.",
        )
    if share >= 0.5:
        return "HOLD", f"Mixed: {longs} of {n} rules are long", "Keep what you own. No new buy until more rules agree."
    if longs:
        return "WAIT", f"Weak: only {longs} of {n} rules are long", "Don't buy more. Keep what you own; sell only at STAY OUT."
    return "STAY OUT", f"No rule is long (0 of {n})", "Sell what you own and stay out. Buy only at BUY / HOLD."


MEANING = {
    "BUY / HOLD": "buying or holding is in line with the rules",
    "HOLD": "keep what you own, no new buy",
    "WAIT": "don't buy more, keep what you own",
    "STAY OUT": "sell and stay out",
}


def by_holding_time(states: list[dict], verdict_action: str, broad_index: bool) -> list[dict]:
    """One line of advice per holding time. Each uses the rule that fitted that holding time in the signal audit."""
    by_id = {s["id"]: s for s in states}
    dip, trend = by_id["rsi2_meanrev"], by_id["tsmom_12m"]

    if not broad_index:
        days = ("N/A", "No reliable rule for this asset. The pullback rule only worked on broad index funds.")
    elif not dip["ready"]:
        days = ("N/A", f"Needs {BY_ID[dip['id']].min_bars} days of prices.")
    else:
        days = {
            "BUY": ("BUY", "Pullback in an uptrend. Sell at the first close above the 5-day average."),
            "HOLD": ("HOLD", "Pullback trade is open. Sell at the first close above the 5-day average."),
            "SELL": ("SELL", "The pullback trade ended at the last close."),
            "WAIT": ("WAIT", "No pullback signal now."),
        }[dip["action"]]

    if not trend["ready"]:
        months = ("N/A", f"Needs {BY_ID[trend['id']].min_bars} days of prices.")
    elif trend["in_position"]:
        months = ("BUY / HOLD", "The 12-month trend was up at the last month end. Next check: this month's end.")
    else:
        months = ("STAY OUT", "The 12-month trend was down at the last month end. Next check: this month's end.")

    long = "The advice above, from all rules together." if verdict_action != "N/A" else "Not enough price history yet."
    rows = (("Days", *days), ("Months", *months), ("Long term", verdict_action, long))
    return [{"period": p, "action": a, "text": t} for p, a, t in rows]


def sell_trigger(v: dict) -> dict | None:
    """The close that turns the verdict into a sale; None while another rule would still be long below it."""
    after = next((s["action_after"] for s in v.get("scenarios", []) if s["case"] == "below"), "STAY OUT")
    return v.get("next_sell") if after == "STAY OUT" else None


def _scenarios(action: str, longs: int, n: int, next_buy: dict | None, next_sell: dict | None) -> list[dict]:
    """What the next daily close can change: above the nearest buy level, between the levels, below the nearest sell level."""
    out = []
    if next_buy:
        after = _classify(longs + 1, n)[0]
        out.append(
            {
                "case": "above",
                "price": next_buy["price"],
                "change": next_buy["change"],
                "rule": next_buy["rule"],
                "action_after": after,
                "text": f"{next_buy['rule']} gives a buy signal. The verdict becomes {after}: {MEANING[after]}.",
            }
        )
    out.append(
        {
            "case": "between" if next_buy and next_sell else "otherwise",
            "price": None,
            "change": None,
            "rule": None,
            "action_after": action,
            "text": f"No level is crossed. The verdict stays {action}: {MEANING[action]}.",
        }
    )
    if next_sell:
        after = _classify(longs - 1, n)[0]
        out.append(
            {
                "case": "below",
                "price": next_sell["price"],
                "change": next_sell["change"],
                "rule": next_sell["rule"],
                "action_after": after,
                "text": f"{next_sell['rule']} gives a sell signal. The verdict becomes {after}: {MEANING[after]}.",
            }
        )
    return out


SHORT_NAMES = {"trend_sma200": "Trend", "tsmom_12m": "Momentum", "donchian_55_20": "Breakout", "rsi2_meanrev": "RSI2"}


def events(daily: pd.DataFrame, bars: int = 300) -> list[dict]:
    """Past buy/sell signals of every strategy over the last `bars` daily bars (warm-up excluded), oldest first."""
    df = prepare(daily)
    out = []
    for s in STRATEGIES:
        if len(df) < s.min_bars:
            continue
        p = s.positions(df)
        ready = p.ready if p.ready is not None else df["sma200"].first_valid_index()
        held = p.held.astype(bool)
        change = held != held.shift(1, fill_value=False)
        for ts in change[change].index:
            if ready is None or ts <= ready or df.index.get_loc(ts) < len(df) - bars:
                continue
            out.append(
                {
                    "time": int(ts.timestamp()),
                    "side": "BUY" if held[ts] else "SELL",
                    "strategy": s.id,
                    "rule": SHORT_NAMES.get(s.id, s.name),
                    "price": round(float(df.loc[ts, "close"]), 6),
                }
            )
    return sorted(out, key=lambda e: e["time"])


def verdict(states: list[dict], close: float) -> dict:
    """Plain-language summary of the four strategies: one action, why, and the prices that would change it."""
    ready = [s for s in states if s["ready"]]
    if not ready:
        return {
            "action": "N/A",
            "headline": "Not enough price history yet",
            "detail": "The rules need about 200 trading days of data. Nothing to act on.",
            "today": [],
            "next_buy": None,
            "next_sell": None,
            "scenarios": [],
        }
    longs, n = sum(s["in_position"] for s in ready), len(ready)
    action, headline, detail = _classify(longs, n)
    today = [f"{s['action']}: {s['name']}" for s in ready if s["action"] in ("BUY", "SELL")]

    def pct(level: float) -> str:
        return f"{(level / close - 1) * 100:+.1f}%"

    buys = [(s["entry_level"], s["name"]) for s in ready if not s["in_position"] and s["entry_level"]]
    buys = [b for b in buys if b[0] > close]
    sells = [(s["exit_level"], s["name"]) for s in ready if s["in_position"] and s["exit_level"]]
    sells = [x for x in sells if x[0] < close]
    next_buy = min(buys) if buys else None
    next_sell = max(sells) if sells else None
    nb = {"price": next_buy[0], "change": pct(next_buy[0]), "rule": next_buy[1]} if next_buy else None
    ns = {"price": next_sell[0], "change": pct(next_sell[0]), "rule": next_sell[1]} if next_sell else None
    return {
        "action": action,
        "headline": headline,
        "detail": detail,
        "today": today,
        "next_buy": nb,
        "next_sell": ns,
        "scenarios": _scenarios(action, longs, n, nb, ns),
    }
