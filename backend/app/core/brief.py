"""Short spoken summary of one asset: what to do now, why, what would change it, what is coming up.

Only words what the verdict, the calendar and the user's positions already say; it adds no judgement or forecast of its
own. One list entry per sentence, because browsers cut off long speech.
"""

from datetime import date, datetime, timedelta

import pandas as pd

TREND_MONTHS = 10  # Faber's monthly trend rule: the month's close against the average of the last 10 month closes
CURRENCY_WORDS = {"EUR": "euros"}  # US dollar prices are read without a unit
BLOCKS_BUYS = {"fed", "cpi", "jobs", "earnings"}
EVENT_WORDS = {
    "fed": "the Fed rate decision",
    "cpi": "the US inflation report",
    "jobs": "the US jobs report",
    "earnings": "earnings",
    "quad_witching": "a big options expiry. Avoid market orders near the close",
}
DO = {
    "BUY / HOLD": "The trend is up: holding, or buying with a stop, fits the rules.",
    "HOLD": "Keep what you own, no new buy.",
    "WAIT": "Don't buy more, keep what you own.",
    "STAY OUT": "Don't buy until the rules turn.",
}
HOLDING = {
    "BUY / HOLD": "Keep it.",
    "HOLD": "Keep it.",
    "WAIT": "Keep it, but don't add to it.",
    "STAY OUT": "Consider selling.",
}


HELD = {"monthly": "months", "long": "the long term"}
LONGER = {  # advice for months and years, without knowing whether the asset is owned
    "BUY / HOLD": "keep it, or buy if you don't own it",
    "WAIT": "keep it, but don't buy",
    "KEEP HALF": "keep only half, and don't buy",
    "STAY OUT": "sell it, or stay out",
    "N/A": "no move yet",
}


def _say(action: str) -> str:
    return action.lower().replace(" / ", " or ")


def _price(p: float, currency: str) -> str:
    text = f"{p:,.0f}" if p >= 10_000 else f"{p:,.2f}" if p >= 1 else f"{p:.4g}"
    return f"{text} {CURRENCY_WORDS[currency]}" if currency in CURRENCY_WORDS else text


def _day(d: date, today: date) -> str:
    diff = (d - today).days
    if diff in (0, 1):
        return ("today", "tomorrow")[diff]
    return d.strftime("%A") if abs(diff) < 7 else f"{d:%B} {d.day}"


def _level(trigger: dict, side: str, currency: str) -> str:
    move = trigger["change"]
    return (f"A daily close {side} {_price(trigger['price'], currency)}, {move.strip('+-%')} percent "
            f"{'lower' if move.startswith('-') else 'higher'},")


def _change(verdict: dict, currency: str) -> str | None:
    """The nearest price level and the verdict after it."""
    steps = [s for s in verdict["scenarios"] if s["price"] is not None]
    if steps:
        s = min(steps, key=lambda s: abs(float(s["change"].rstrip("%"))))
        level, after = _level(s, s["case"], currency), s["action_after"]
        if after == verdict["action"]:
            signal = "buy" if s["case"] == "above" else "sell"
            return f"{level} would be a {signal} signal, but the verdict would stay {_say(after)}."
        not_yet = ", not yet to buy" if s["case"] == "above" and after != "BUY / HOLD" else ""
        return f"{level} would change it to {_say(after)}{not_yet}."
    # New listings have levels but no scenarios.
    if verdict["next_buy"]:
        return f"{_level(verdict['next_buy'], 'above', currency)} is the next level to watch."
    if verdict["next_sell"]:
        return f"{_level(verdict['next_sell'], 'below', currency)} would end the uptrend."
    return None


def _why(verdict: dict, long_count: int, ready_count: int) -> list[str]:
    if verdict.get("young"):
        return [f"{verdict['headline']}."]
    out = [f"{long_count} of {ready_count} rules {'is' if long_count == 1 else 'are'} positive."]
    for side in ("BUY", "SELL"):
        if n := sum(t.startswith(f"{side}:") for t in verdict["today"]):
            out.append(f"The last close gave {f'a {side.lower()} signal' if n == 1 else f'{n} {side.lower()} signals'}.")
    return out


def next_event(events: list[dict], symbol: str, asset_class: str, now: datetime) -> dict | None:
    """The event worth saying: the asset's own earnings first, then high impact before medium, then the nearest."""
    home = "Xetra" if symbol.endswith(".DE") else "US"

    def relevant(e: dict) -> bool:
        if e["time"] and datetime.fromisoformat(e["time"]) <= now:
            return False
        if e["kind"] in ("fed", "cpi", "jobs"):
            return e["impact"] == "high"
        if e["kind"] == "earnings":
            return e["symbol"] == symbol
        return e["kind"] in ("holiday", "quad_witching") and asset_class != "CRYPTO" and e["scope"] == home

    found = [e for e in events if relevant(e)]
    return min(found, key=lambda e: (e["kind"] != "earnings", e["impact"] != "high", e["date"]), default=None)


def _coming_up(event: dict, action: str, today: date) -> list[str]:
    what = EVENT_WORDS.get(event["kind"], event["title"])
    out = [f"Coming up {_day(date.fromisoformat(event['date']), today)}: {what}."]
    if event["kind"] in BLOCKS_BUYS and action == "BUY / HOLD":
        out.append("Wait with new buys until it has passed.")
    return out


def _holding(action: str, pnl_pct: float) -> str:
    result = f"{'up' if pnl_pct > 0 else 'down'} {abs(pnl_pct):.1f} percent" if abs(pnl_pct) >= 0.05 else "at your entry price"
    return f"You own it, {result}. {HOLDING.get(action, '')}".strip()


def spoken_name(name: str) -> str:
    return name.split(" (")[0]


def brief(name: str, asset_class: str, currency: str, state: dict, today: date, event: dict | None = None,
          pnl_pct: float | None = None, headwind: bool = False, personal: bool = True, holding: str = "daily") -> dict:
    """`state` is the result of analysis.strategy_states. `short` is for an asset already heard today; `key` changes
    when the full summary is worth hearing again."""
    v, action = state["verdict"], state["verdict"]["action"]
    key = f"{action}{' saved' if state['stale'] else ''}"
    if state["stale"]:
        day = _day(datetime.fromisoformat(state["bar_ts"]).date(), today)
        first = f"{name}: the prices are saved ones from {day}, not current."
        verdict = "There was not enough price history." if action == "N/A" else f"The verdict then was {_say(action)}."
        return {"key": key, "short": f"{first} {verdict}",
                "sentences": [first, verdict, "Don't buy or sell on it until the connection is back."]}
    if holding != "daily":
        rule = state["longer"][holding]
        lead = f"{name}, held for {HELD[holding]}: "
        what = f"{'' if personal else 'the rules say '}{LONGER[rule['action']]}."
        out = [f"{lead}{what}", rule["text"], "The next check is at the end of the month."]
        if personal and pnl_pct is not None:
            out.append(_holding("", pnl_pct))
        return {"key": f"{holding} {rule['action']} {rule['as_of']}", "short": f"{lead}still {what}", "sentences": out}
    if action == "N/A":
        text = f"{name}: not enough price history yet, nothing to act on."
        return {"key": key, "short": text, "sentences": [text]}

    out = [f"{name}: {_say(action)}." if personal else f"{name}: the rules say {_say(action)}."]
    out += _why(v, state["long_count"], state["ready_count"])
    out.append(DO[action])
    if action == "BUY / HOLD" and asset_class == "INDEX":
        out.append("An index can't be bought directly, only a fund that tracks it.")
    if action == "BUY / HOLD" and headwind:
        out.append("The broad market is weak, so the buy plan holds off on the first part.")
    out.append(_change(v, currency))
    if event:
        out += _coming_up(event, action, today)
    if personal and pnl_pct is not None:
        out.append(_holding(action, pnl_pct))
    return {"key": key, "short": f"{name}: still {_say(action)}.", "sentences": [s for s in out if s]}


def _moved(change: float, up: str, down: str, flat: str) -> str:
    return flat if abs(change) < 0.05 else f"{up if change > 0 else down} {abs(change):.1f} percent"


def month_part(daily: pd.DataFrame, action: str, today: date) -> dict:
    """Background from the last finished month: the long-term trend. `conflict` is said after the day part."""
    months = daily.index.tz_localize(None).to_period("M")
    closes = daily["close"].groupby(months).last()
    closes = closes[closes.index < pd.Period(today, "M")]
    if len(closes) < 2:
        return {"key": "none", "conflict": None,
                "sentences": ["Month: there are not enough finished months for a long-term trend yet."]}
    last = closes.index[-1]
    change = (closes.iloc[-1] / closes.iloc[-2] - 1) * 100
    moved = f"{last:%B} closed " + _moved(change, "up", "down", "unchanged")
    if len(closes) < TREND_MONTHS:
        return {"key": str(last), "conflict": None,
                "sentences": [f"Month: no long-term trend yet, that needs {TREND_MONTHS} finished months.", f"{moved}."]}
    up = closes.iloc[-1] > closes.tail(TREND_MONTHS).mean()
    conflict = None
    if not up and action == "BUY / HOLD":
        conflict = "But the long-term trend is down, so be careful with new buys."
    elif up and action in ("WAIT", "STAY OUT"):
        conflict = "The long-term trend is up, but most daily rules don't confirm it now."
    return {"key": str(last), "conflict": conflict,
            "sentences": [f"Month: the long-term trend is {'up' if up else 'down'}.",
                          f"{moved}, {'above' if up else 'below'} its {TREND_MONTHS}-month average."]}


def week_part(daily: pd.DataFrame, asset_class: str, currency: str, today: date) -> dict:
    """Background from the last finished week: change, high and low. Stock weeks are finished on Saturday."""
    weeks = daily.index.tz_localize(None).to_period("W-SUN")
    table = daily.groupby(weeks).agg({"high": "max", "low": "min", "close": "last"})
    current = today if asset_class == "CRYPTO" else today + timedelta(days=2)
    table = table[table.index < pd.Period(current, "W-SUN")]
    if len(table) < 2:
        return {"key": "none", "sentences": ["Week: there are not enough finished weeks yet."]}
    w = table.iloc[-1]
    change = (w["close"] / table["close"].iloc[-2] - 1) * 100
    place = (w["close"] - w["low"]) / (w["high"] - w["low"]) if w["high"] > w["low"] else 0.5
    near = " and closed near its high" if place >= 0.75 else " and closed near its low" if place <= 0.25 else ""
    return {"key": str(table.index[-1].start_time.date()),
            "sentences": [f"Week: last week {_moved(change, 'rose', 'fell', 'ended unchanged')}{near}.",
                          f"The high was {_price(w['high'], currency)}, the low {_price(w['low'], currency)}."]}
