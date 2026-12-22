"""Market regime: is the broad market a tailwind or a headwind for buying? Built from the S&P 500 index, the VIX,
equal-weight vs cap-weight S&P 500 (breadth proxy) and EUR/USD. Each part fails on its own without hiding the rest."""

import logging
import time

import pandas as pd

from app.core import setups
from app.core.indicators import atr, rsi
from app.services import fx
from app.services.market_provider import get_bars, is_current

log = logging.getLogger(__name__)
TTL_SECONDS = 600
_cache: tuple[float, dict] | None = None


def _index() -> dict:
    d = get_bars("^GSPC", "INDEX", "1d", 400)
    c = d["close"]
    close, prev = float(c.iloc[-1]), float(c.iloc[-2])
    sma50, sma200 = float(c.rolling(50).mean().iloc[-1]), float(c.rolling(200).mean().iloc[-1])
    r = float(rsi(c, 14).iloc[-1])
    high = float(d["high"].iloc[-252:].max())
    a = float(atr(d, 20).iloc[-1])
    return {
        "bar_ts": d.index[-1].isoformat(), "close": close, "change_pct": round((close / prev - 1) * 100, 2),
        "sma50": round(sma50, 2), "sma200": round(sma200, 2), "above_sma200": close > sma200,
        "dist_sma200_pct": round((close / sma200 - 1) * 100, 2), "rsi14": round(r, 1),
        "high_52w": round(high, 2), "drawdown_pct": round((close / high - 1) * 100, 2),
        "atr_pct": round(a / close * 100, 2),
    }


def _vix() -> dict:
    c = get_bars("^VIX", "INDEX", "1d", 60)["close"]
    v = float(c.iloc[-1])
    label = "calm" if v < 15 else "normal" if v < 20 else "nervous" if v < 30 else "fear"
    return {"value": round(v, 2), "change": round(v - float(c.iloc[-2]), 2), "label": label}


def _breadth() -> dict:
    """RSP (equal weight) / SPY (cap weight): rising = the average stock keeps up; falling = only the giants lift."""
    rsp = get_bars("RSP", "ETF", "1d", 120)["close"]
    spy = get_bars("SPY", "ETF", "1d", 120)["close"]
    ratio = (rsp / spy).dropna()
    sma = float(ratio.rolling(50).mean().iloc[-1])
    now = float(ratio.iloc[-1])
    change20 = (now / float(ratio.iloc[-21]) - 1) * 100
    return {"ratio": round(now, 5), "above_sma50": now > sma, "change_20d_pct": round(change20, 2)}


def _eurusd() -> dict:
    r = fx.eurusd()
    now = float(r.iloc[-1])
    year_ago = float(r[r.index <= r.index[-1] - pd.Timedelta(days=365)].iloc[-1]) if len(r) > 300 else float(r.iloc[0])
    return {"rate": round(now, 4), "change_1y_pct": round((now / year_ago - 1) * 100, 2)}


def _light() -> dict:
    """10/20-day light on the Nasdaq Composite, the index it was tested with. Only for breakouts: it is no part of the regime."""
    c = get_bars("^IXIC", "INDEX", "1d", 60)["close"]
    return {"green": bool(setups.light(c).iloc[-1])}


def _safe(fn, name: str) -> dict | None:
    try:
        return fn()
    except Exception:
        log.warning("regime part %s failed", name, exc_info=True)
        return None


def _score(index: dict | None, vix: dict | None, breadth: dict | None) -> tuple[str, list[dict]]:
    checks: list[dict] = []
    if index:
        checks.append({"name": "Trend", "ok": index["above_sma200"],
                       "text": (f"S&P 500 {index['dist_sma200_pct']:+.1f}% vs its 200-day average "
                                f"({'above: uptrend' if index['above_sma200'] else 'below: defensive'}).")})
        r = index["rsi14"]
        note = "overbought, don't chase" if r > 70 else "oversold, rebounds are likely but fragile" if r < 30 else (
            "momentum up" if r >= 50 else "momentum down")
        checks.append({"name": "Momentum", "ok": 50 <= r <= 70, "text": f"RSI(14) {r:.0f}: {note}."})
    if breadth:
        checks.append({"name": "Breadth", "ok": breadth["above_sma50"],
                       "text": ("The average stock keeps up with the giants (equal-weight vs cap-weight rising)."
                                if breadth["above_sma50"] else
                                "Only the giants lift the index (equal-weight lags): weak breadth.")})
    if vix:
        checks.append({"name": "Volatility", "ok": vix["value"] < 20,
                       "text": f"VIX {vix['value']:.1f} ({vix['label']})" + (
                           ": use smaller tranches." if vix["value"] >= 20 else ".")})
    ok = sum(c["ok"] for c in checks)
    if not checks:
        return "UNKNOWN", checks
    regime = "TAILWIND" if ok >= len(checks) - 1 and ok >= 3 else "HEADWIND" if ok <= 1 else "MIXED"
    return regime, checks


TEXT = {
    "TAILWIND": "The market backs buying: stick to the plan and buy your tranches.",
    "MIXED": "Mixed signals: buy in smaller tranches and only at your planned levels, don't chase.",
    "HEADWIND": "The market works against new buys: wait, keep cash and protect open positions with stops.",
    "UNKNOWN": "Market data is unavailable right now.",
}


def market_regime() -> dict:
    global _cache
    now = time.monotonic()
    if _cache and now - _cache[0] < TTL_SECONDS:
        return _cache[1]
    index, vix, breadth = _safe(_index, "index"), _safe(_vix, "vix"), _safe(_breadth, "breadth")
    regime, checks = _score(index, vix, breadth)
    out = {"regime": regime, "text": TEXT[regime], "checks": checks, "index": index, "vix": vix,
           "breadth": breadth, "eurusd": _safe(_eurusd, "eurusd"),
           "light": _safe(_light, "light")}
    if is_current("^GSPC", "1d"):
        _cache = (now, out)
    return out
