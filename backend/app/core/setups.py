"""Breakout and episodic pivot, two swing-trading setups by Kristjan Kullamägi ("Qullamaggie"), on trial.

Both compare many stocks on the same day, so they work on a panel: one table per field (open, high, low, close, volume),
one row per trading day and one column per stock. They are recorded as pretend trades only: they never count in the
verdict, send no alert and stay out of the public track record.
"""

from datetime import date

import numpy as np
import pandas as pd

BREAKOUT, PIVOT = "breakout", "pivot"
NAMES = {BREAKOUT: "Breakout", PIVOT: "Episodic pivot"}
MIN_ROWS = 170  # 6-month return plus the 40-day base

COST = 0.001  # fee and slippage per side; these stocks have wider spreads than the watchlist
TRAIL = {BREAKOUT: 10, PIVOT: 20}  # the rest is sold on a close below this average
STOP_RANGES = {BREAKOUT: 1.0, PIVOT: 1.5}  # widest stop, in average daily ranges
PARTIAL_AFTER, PARTIAL_SHARE = 4, 0.4

Panel = dict[str, pd.DataFrame]


def light(index_close: pd.Series) -> pd.Series:
    """Green (True) while the index closes above its 20-day average and the 10-day average is above it too."""
    ma20 = index_close.rolling(20).mean()
    return (index_close > ma20) & (index_close.rolling(10).mean() > ma20)


def _features(p: Panel) -> dict[str, pd.DataFrame]:
    o, h, l, c, v = (p[k] for k in ("open", "high", "low", "close", "volume"))
    spread = h / l - 1
    value, ma20 = (c * v).rolling(20).mean(), c.rolling(20).mean()
    adr = spread.rolling(20).mean()
    step = c / c.shift(1)
    broken = (step > 8) | (step < 1 / 8)  # bad price data
    liquid = value >= 5e6

    leader = pd.DataFrame(False, index=c.index, columns=c.columns)
    for days in (21, 63, 126):
        r = (c / c.shift(days) - 1).where(liquid)
        leader |= r.ge(r.quantile(0.98, axis=1), axis=0)
    was_leader = leader.astype(float).rolling(40, min_periods=1).max() > 0

    top = h.rolling(40, min_periods=1).max()
    base = (
        was_leader & liquid & ~broken
        & (top / l.rolling(63, min_periods=1).min() >= 1.3)  # a strong rise came first
        & (h.rolling(10, min_periods=1).max() < top)  # no new high for two weeks
        & (l.rolling(5, min_periods=1).min() > l.rolling(20, min_periods=1).min())  # higher lows
        & (spread.rolling(5).mean() < adr)  # calmer than before
        & (adr >= 0.035) & (c > ma20) & (ma20 > ma20.shift(5))
    )
    broke_out = base.shift(1, fill_value=False) & (c > top.shift(1)) & (o < top.shift(1) * 1.1)

    gap, volume = o / c.shift(1) - 1, v / v.rolling(50).mean().shift(1)
    quiet = ((c / c.shift(63) - 1).shift(1) < 0.2) & ((c / c.shift(126) - 1).shift(1) < 0.2)
    pivot = (gap >= 0.10) & (gap < 1.5) & (volume >= 3) & (value.shift(1) >= 1e6) & quiet & (c > o) & ~broken
    return {
        "base": base, BREAKOUT: broke_out, PIVOT: pivot, "top": top, "adr": adr, "gap": gap, "volume": volume,
        # where the random stocks for comparison come from
        "pool_breakout": liquid & (adr >= 0.035), "pool_pivot": (value.shift(1) >= 1e6) & adr.shift(1).notna() & c.notna(),
    }


def find(p: Panel, sessions: int = 1, controls: int = 3) -> list[dict]:
    """Setups of the last `sessions` days: breakouts and pivots of each day, and the bases that are ready on the last one.
    Every breakout and pivot comes with `controls` random stocks of the same day."""
    f, c = _features(p), p["close"]

    def row(kind: str, symbol: str, i: int, **extra) -> dict:
        def at(name: str, k: int = i) -> float | None:
            x = f[name][symbol].iloc[k]
            return float(x) if np.isfinite(x) else None

        return {
            "kind": kind, "control": False, "symbol": symbol, "day": c.index[i].date(), "close": float(c[symbol].iloc[i]),
            "level": at("top") if kind == "base" else at("top", i - 1) if kind == BREAKOUT else None,
            "range_pct": round((at("adr", i if kind == "base" else i - 1) or 0) * 100, 1),
            "volume": at("volume"), "gap_pct": round(at("gap") * 100, 1) if kind == PIVOT else None,
        } | extra

    out = [row("base", s, len(c) - 1) for s in c.columns[f["base"].iloc[-1].to_numpy()]]
    for i in range(len(c) - sessions, len(c)):
        for kind in (BREAKOUT, PIVOT):
            hits = list(c.columns[f[kind].iloc[i].to_numpy()])
            pool = [s for s in c.columns[f[f"pool_{kind}"].iloc[i].to_numpy()] if s not in hits]
            for s in hits:
                out.append(row(kind, s, i))
            rng = np.random.default_rng([c.index[i].toordinal(), len(kind)])
            for s in rng.choice(pool, min(len(hits) * controls, len(pool)), replace=False) if hits else []:
                out.append(row(kind, str(s), i, control=True, level=None, gap_pct=None))
    return out


def replay(bars: pd.DataFrame, kind: str, day: date) -> dict | None:
    """The pretend trade of a setup found on `day`, from the next open to the last bar. None before that open.

    It is worked out from the prices again on every scan, so a stock split later on does no harm. When a day touches the
    stop, the stop counts first.
    """
    at = np.flatnonzero(bars.index.date == day)
    if not len(at) or at[0] < 21 or at[0] + 1 >= len(bars):
        return None
    i = int(at[0])
    o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
    average = bars["close"].rolling(TRAIL[kind]).mean().to_numpy()
    usual_range = float((h[i - 20:i] / l[i - 20:i] - 1).mean())

    entry = o[i + 1]
    first_stop = stop = min(max(l[i], entry * (1 - STOP_RANGES[kind] * usual_range)), entry * 0.99)
    left, got, closed, k = 1.0, 0.0, False, 0
    for k, n in enumerate(range(i + 1, len(bars))):
        if l[n] <= stop:
            got, left, closed = got + left * (min(o[n], stop) if k else stop), 0.0, True
            break
        if k >= PARTIAL_AFTER and left == 1 and c[n] > entry:
            got, left, stop = PARTIAL_SHARE * c[n], 1 - PARTIAL_SHARE, max(stop, entry)
        if k >= 2 and c[n] < average[n]:
            got, left, closed = got + left * c[n], 0.0, True
            break
    last = i + 1 + k
    result = (got + left * c[last]) / entry - 1 - 2 * COST
    return {
        "entry_day": bars.index[i + 1].date(), "entry": float(entry), "stop": float(stop), "part_sold": 0 < left < 1,
        "closed": closed, "last_day": bars.index[last].date(), "result_pct": round(float(result) * 100, 2),
        "result_r": round(float(result * entry / (entry - first_stop)), 2),
    }


VERTICAL_DAYS = 3  # the warning stays for this many trading days


def vertical_rise(daily: pd.DataFrame, asset_class: str) -> str | None:
    """Warning after a rise of 50% or more in five days with three green days in a row. Tested on US stocks only."""
    if asset_class != "STOCK" or len(daily) < 25:
        return None
    c = daily["close"]
    rise = c / c.shift(5) - 1
    hit = (rise >= 0.5) & ((c.diff() > 0).rolling(3).sum() == 3) & ((c * daily["volume"]).rolling(20).mean() >= 5e7)
    recent = rise[hit].loc[c.index[-VERTICAL_DAYS]:]
    if recent.empty:
        return None
    return (f"Up {recent.iloc[-1] * 100:.0f}% in five days: don't chase it. Of 826 rises like this since 2005, 59% were lower "
            "ten trading days later, and the typical low on the way was 19% down.")
