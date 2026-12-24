"""Hand-entered positions with personal guidance from the daily strategy verdict. For the user's own holdings only."""

from collections import defaultdict

import logging

import pandas as pd

from app.config import AssetClass, settings, symbol_info
from app.core import exit_plan
from app.core.strategies import sell_trigger
from app.db.models import Position
from app.services import analysis, fx
from app.services.market_provider import get_bars
from app.services.quotes import quotes


def advice(action: str, verdict: dict, currency: str) -> str:
    cur = "" if currency == "USD" else f" {currency}"
    sell, buy = sell_trigger(verdict), verdict.get("next_buy")
    stop = f" Sell if a day closes below {sell['price']:,.2f}{cur} ({sell['change']})." if sell else " Sell only at STAY OUT."
    back = f" The rules turn positive above {buy['price']:,.2f}{cur} ({buy['change']})." if buy else ""
    if action in ("BUY / HOLD", "HOLD"):
        return "Keep it." + stop
    if action == "WAIT":
        return "Don't add, but keep what you own." + stop + back
    if action == "STAY OUT":
        return "The rules are out of this market. Consider selling." + back
    return "Not enough price history for advice yet."


def longer_advice(holding: str, longer: dict) -> str:
    """For an asset held for months or for years: its own rule, without the daily sell levels."""
    rule = longer[holding]
    if rule["action"] == "N/A":
        return "No move yet: " + rule["text"]
    do = {"BUY / HOLD": "Keep it.", "WAIT": "Keep it, but don't add.", "KEEP HALF": "Keep only half.", "STAY OUT": "Consider selling."}
    return f"{do[rule['action']]} {rule['text']} The next check is at the end of the month."


log = logging.getLogger(__name__)
INDEX_FUND = "SPY"


def position_plan(p: Position, asset_class: AssetClass, rule_exit: float | None) -> dict | None:
    """Stop, targets and trailing stop for one position (None when the price history is too short)."""
    try:
        daily = get_bars(p.symbol, asset_class, "1d", 400)
        if len(daily) < 30:
            return None
        return exit_plan.plan(daily, p.entry_price, p.opened_at, rule_exit)
    except Exception:
        log.warning("exit plan failed for %s", p.symbol, exc_info=True)
        return None


def to_base(amount: float, currency: str) -> float | None:
    """Convert an amount into the base currency with the latest EUR/USD rate (None for other currencies)."""
    base = settings.base_currency
    if currency == base:
        return amount
    if {currency, base} != {"USD", "EUR"}:
        return None
    rate = float(fx.eurusd().iloc[-1])  # USD per EUR
    return amount / rate if base == "EUR" else amount * rate


def allocation(rows: list[dict], targets: dict[str, float]) -> dict:
    """Weight of each symbol in the portfolio vs its target; outside the band means rebalance."""
    base, band = settings.base_currency, settings.rebalance_band_pp
    values: dict[str, float] = defaultdict(float)
    for r in rows:
        v = to_base(r["value"], r["currency"]) if r["value"] is not None else None
        if v is not None:
            values[r["symbol"]] += v
    total = sum(values.values())
    out = []
    for symbol in sorted(set(values) | set(targets)):
        weight = values.get(symbol, 0.0) / total * 100 if total else 0.0
        target = targets.get(symbol)
        drift = weight - target if target is not None else None
        if drift is None:
            status, text = "none", "No target set."
        elif abs(drift) <= band:
            status, text = "ok", f"Within the ±{band:g} pp band."
        else:
            amount = abs(drift) / 100 * total
            status = "over" if drift > 0 else "under"
            verb = "sell" if drift > 0 else "buy"
            text = (f"{'Over' if drift > 0 else 'Under'} target by {abs(drift):.1f} pp: {verb} about "
                    f"{amount:,.0f} {base} to get back to {target:g}%.")
        out.append({"symbol": symbol, "value": round(values.get(symbol, 0.0), 2), "weight_pct": round(weight, 2),
                    "target_pct": target, "drift_pp": round(drift, 2) if drift is not None else None,
                    "status": status, "text": text})
    return {"base_currency": base, "band_pp": band, "total": round(total, 2), "rows": out}


def compare_with_index(rows: list[dict]) -> dict | None:
    """What the same money would be worth in an S&P 500 fund (SPY) bought at the close of the same days, in the base
    currency. Positions without a price or a buy day in the price history are left out. Dividends count on neither side."""
    dated = [r for r in rows if r["opened_at"] and r["value"] is not None]
    if not dated:
        return None
    base = settings.base_currency
    close = get_bars(INDEX_FUND, "ETF", "1d", 1500)["close"]
    quote = quotes({INDEX_FUND: "ETF"}).get(INDEX_FUND)
    last = quote["last"] if quote else float(close.iloc[-1])
    invested = own = index = 0.0
    used = 0
    for r in dated:
        day = pd.Timestamp(r["opened_at"], tz="UTC")
        after = close[close.index >= day]
        value = to_base(r["value"], r["currency"])
        if value is None or after.empty or close.index[0] > day:
            continue
        that_day = pd.DatetimeIndex([day])
        cost = r["cost"] * float(fx.factors(that_day, r["currency"], base).iloc[0])
        dollars = r["cost"] * float(fx.factors(that_day, r["currency"], "USD").iloc[0])
        invested, own, used = invested + cost, own + value, used + 1
        index += to_base(dollars * last / float(after.iloc[0]), "USD")
    if not invested:
        return None
    return {"currency": base, "invested": round(invested, 2), "value": round(own, 2), "index_value": round(index, 2),
            "pct": round((own / invested - 1) * 100, 2), "index_pct": round((index / invested - 1) * 100, 2),
            "difference": round(own - index, 2), "left_out": len(rows) - used}


def enrich(rows: list[Position], watchlist: dict[str, AssetClass], targets: dict[str, float] | None = None,
           holdings: dict[str, str | None] | None = None) -> dict:
    """Positions with last price, value, profit/loss and what to do, plus totals per currency. `holdings`: the chosen
    holding times; the exit plan and the daily sell level are only for assets followed daily."""
    held = {p.symbol: watchlist[p.symbol] for p in rows if p.symbol in watchlist}
    states = {r["symbol"]: r for r in analysis.overview(held)} if held else {}
    prices = quotes(held) if held else {}
    out, totals = [], defaultdict(lambda: {"cost": 0.0, "value": 0.0})
    for p in rows:
        asset_class = watchlist.get(p.symbol)
        info = symbol_info(p.symbol, asset_class or "STOCK")
        st = states.get(p.symbol, {})
        q = prices.get(p.symbol)
        last = q["last"] if q else st.get("close")
        cost = p.quantity * p.entry_price
        row = p.to_dict() | {
            "name": info["name"],
            "currency": info["currency"],
            "on_watchlist": asset_class is not None,
            "last": last,
            "cost": round(cost, 2),
            "value": None,
            "pnl": None,
            "pnl_pct": None,
            "action": None,
            "advice": "Add the symbol to the watchlist to get prices and advice." if asset_class is None else "",
            "stop": None,
            "plan": None,
        }
        if last is not None:
            value = p.quantity * last
            row |= {"value": round(value, 2), "pnl": round(value - cost, 2), "pnl_pct": round((last / p.entry_price - 1) * 100, 2)}
            totals[info["currency"]]["cost"] += cost
            totals[info["currency"]]["value"] += value
        holding, verdict = (holdings or {}).get(p.symbol) or "daily", st.get("verdict")
        if verdict and holding != "daily":
            row |= {"action": st["longer"][holding]["action"], "advice": longer_advice(holding, st["longer"])}
        elif verdict:
            row |= {"action": verdict["action"], "advice": advice(verdict["action"], verdict, info["currency"])}
            sell = sell_trigger(verdict)
            row["stop"] = sell["price"] if sell else None
        if asset_class is not None and holding == "daily":
            row["plan"] = position_plan(p, asset_class, row["stop"])
        if not settings.personal_advice:
            row |= {"action": None, "advice": "", "stop": None, "plan": None}
        out.append(row)
    total_rows = [
        {"currency": c, "cost": round(t["cost"], 2), "value": round(t["value"], 2), "pnl": round(t["value"] - t["cost"], 2),
         "pnl_pct": round((t["value"] / t["cost"] - 1) * 100, 2) if t["cost"] else None}
        for c, t in sorted(totals.items())
    ]
    alloc = None
    if settings.personal_advice:  # "sell about 7,000 EUR" is computed from the user's own holdings
        try:
            alloc = allocation(out, targets or {})
        except Exception:
            log.warning("allocation failed", exc_info=True)
    try:
        benchmark = compare_with_index(out)
    except Exception:
        log.warning("comparison with the S&P 500 failed", exc_info=True)
        benchmark = None
    return {"positions": out, "totals": total_rows, "allocation": alloc, "benchmark": benchmark,
            "personal_advice": settings.personal_advice}
