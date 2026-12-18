"""Hand-entered positions with personal guidance from the daily strategy verdict. For the user's own holdings only."""

from collections import defaultdict

import logging

from app.config import AssetClass, symbol_info
from app.core import exit_plan
from app.db.models import Position
from app.services import analysis
from app.services.market_provider import get_bars
from app.services.quotes import quotes


def advice(action: str, verdict: dict, currency: str) -> str:
    cur = "" if currency == "USD" else f" {currency}"
    sell, buy = verdict.get("next_sell"), verdict.get("next_buy")
    stop = f" Sell if a day closes below {sell['price']:,.2f}{cur} ({sell['change']})." if sell else ""
    back = f" The rules turn positive above {buy['price']:,.2f}{cur} ({buy['change']})." if buy else ""
    if action in ("BUY / HOLD", "HOLD"):
        return "Keep it." + stop
    if action == "WAIT":
        return "Don't add: the trend is weak. Consider reducing or a tight stop." + stop + back
    if action == "STAY OUT":
        return "The rules are out of this market. Consider selling or protecting it with a stop." + back
    return "Not enough price history for advice yet."


log = logging.getLogger(__name__)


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


def enrich(rows: list[Position], watchlist: dict[str, AssetClass]) -> dict:
    """Positions with last price, value, profit/loss and what to do, plus totals per currency."""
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
        verdict = st.get("verdict")
        if verdict:
            row |= {"action": verdict["action"], "advice": advice(verdict["action"], verdict, info["currency"])}
            row["stop"] = verdict["next_sell"]["price"] if verdict.get("next_sell") else None
        if asset_class is not None:
            row["plan"] = position_plan(p, asset_class, row["stop"])
        out.append(row)
    total_rows = [
        {"currency": c, "cost": round(t["cost"], 2), "value": round(t["value"], 2), "pnl": round(t["value"] - t["cost"], 2),
         "pnl_pct": round((t["value"] / t["cost"] - 1) * 100, 2) if t["cost"] else None}
        for c, t in sorted(totals.items())
    ]
    return {"positions": out, "totals": total_rows}
