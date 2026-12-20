"""Written chart commentary in plain English, generated only from the facts that chart_read computed.

Rule-based ("simulated" provider): every sentence maps to a number in the reading, so nothing is invented.
"""

STRUCTURE = {
    "uptrend": "The trend is up: higher highs and higher lows.",
    "downtrend": "The trend is down: lower highs and lower lows.",
    "range": "The price is moving sideways: recent highs and lows show no clear direction.",
    "unclear": "There are not enough turning points yet to read the trend.",
}

EVENT = {
    "breakout": "broke above resistance at {level} and closed above it ({price})",
    "breakdown": "lost support at {level} with a close at {price}",
    "false_breakout": "made a false breakout: went above {level} and closed back below it within a few days (bull trap)",
    "false_breakdown": "made a false breakdown: fell below {level} and won it back within a few days (bear trap)",
    "sweep_high": "swept the high at {level}: reached {price} but closed below it",
    "sweep_low": "swept the low at {level}: touched {price} but closed above it",
    "bearish_divergence": "made a higher high ({price}) with a lower RSI ({rsi0} → {rsi1}): bearish divergence, momentum is fading",
    "bullish_divergence": "made a lower low ({price}) with a higher RSI ({rsi0} → {rsi1}): bullish divergence, selling pressure is fading",
}

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _p(x: float) -> str:
    """Price with a sensible number of decimals (1,234.56)."""
    return f"{x:,.2f}" if x >= 1 else f"{x:,.4f}"


def _d(iso: str) -> str:
    _, m, d = iso[:10].split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}"


def _level(l: dict) -> str:
    t = "touch" if l["touches"] == 1 else "touches"
    return f"{_p(l['price'])} ({l['touches']} {t}, {l['distance_pct']:+.1f}%)"


def commentary(symbol: str, r: dict) -> list[str]:
    out = [f"{symbol} closed at {_p(r['close'])}. {STRUCTURE[r['structure']]}"]
    if r.get("short_history"):
        out.append(f"Short history ({r['sessions']} sessions, e.g. a recent listing): the levels include the "
                   f"first day's high and low and count for less than on a stock with years of data.")

    res, sup = r["resistances"], r["supports"]
    sessions = r.get("sessions", 250)
    if res:
        out.append("Resistance above: " + "; ".join(_level(l) for l in res) + ".")
    else:
        out.append(f"No resistance above in the last {sessions} sessions: the price is at its highs.")
    if sup:
        out.append("Support below: " + "; ".join(_level(l) for l in sup) + ".")
    else:
        out.append(f"No support below in the last {sessions} sessions: the price is at its lows.")
    if r["range"]:
        pos = r["range"]["position_pct"]
        where = "the top" if pos >= 66 else "the bottom" if pos <= 33 else "the middle"
        out.append(f"It is in {where} of the range {_p(r['range']['low'])} – {_p(r['range']['high'])} ({round(pos)}%).")

    for e in r["events"][-4:]:
        rsi = e.get("rsi") or [None, None]
        text = EVENT[e["kind"]].format(level=_p(e.get("level", 0)), price=_p(e["price"]), rsi0=rsi[0], rsi1=rsi[1])
        out.append(f"On {_d(e['time'])} it {text}.")

    if any(e["kind"] in ("sweep_high", "sweep_low", "false_breakout", "false_breakdown") for e in r["events"][-4:]):
        out.append("Note: sweeps and false breakouts are a trader-community idea without academic validation; "
                   "treat them as a hypothesis, not a signal.")

    rsi = r["rsi14"]
    if rsi >= 70:
        out.append(f"RSI(14) at {rsi}: overbought, better not to chase the price.")
    elif rsi <= 30:
        out.append(f"RSI(14) at {rsi}: oversold, it may bounce but the trend rules.")

    # What to watch next: the nearest level on each side.
    watch = []
    if res:
        watch.append(f"a close above {_p(res[0]['price'])} opens the way to "
                     + (_p(res[1]["price"]) if len(res) > 1 else "new highs"))
    if sup:
        watch.append(f"a close below {_p(sup[0]['price'])} points to "
                     + (_p(sup[1]["price"]) if len(sup) > 1 else "new lows"))
    if watch:
        out.append("What to watch: " + "; ".join(watch) + ".")
    return out
