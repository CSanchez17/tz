"""Paper record: every BUY and SELL strategy alert the app gave, replayed as pretend trades.

A BUY opens a trade at that day's close; the next SELL of the same strategy and symbol closes it. A SELL with nothing
open and a BUY while a trade is open are ignored. Fees + slippage are paid on each side, like the backtests.
Unlike a backtest, this only contains alerts given live, so it cannot be fitted to the past.
"""

from app.config import settings


def _net(entry: float, exit_: float) -> float:
    cost = (settings.fee_bps + settings.slippage_bps) / 10_000
    return round(((exit_ * (1 - cost)) / (entry * (1 + cost)) - 1) * 100, 2)


def record(alerts: list[dict], last_price: dict[str, float | None], names: dict[str, str]) -> dict:
    """`alerts` oldest first (strategy, symbol, action, price, bar_ts). Returns trades newest first and a summary per strategy."""
    open_: dict[tuple[str, str], dict] = {}
    trades: list[dict] = []
    for a in alerts:
        key = (a["strategy"], a["symbol"])
        if a["action"] == "BUY" and key not in open_:
            open_[key] = {"strategy": a["strategy"], "strategy_name": names.get(a["strategy"], a["strategy"]),
                          "symbol": a["symbol"], "entry_date": a["bar_ts"], "entry_price": a["price"],
                          "entry_given_at": a.get("created_at"), "exit_date": None, "exit_price": None,
                          "exit_given_at": None, "open": True, "return_pct": None}
            trades.append(open_[key])
        elif a["action"] == "SELL" and key in open_:
            t = open_.pop(key)
            t.update(exit_date=a["bar_ts"], exit_price=a["price"], exit_given_at=a.get("created_at"), open=False,
                     return_pct=_net(t["entry_price"], a["price"]))
    for t in open_.values():  # still open: marked at the latest close, without the exit costs being final
        px = last_price.get(t["symbol"])
        t["return_pct"] = _net(t["entry_price"], px) if px else None

    summary = []
    for sid in dict.fromkeys(t["strategy"] for t in trades):
        mine = [t for t in trades if t["strategy"] == sid]
        closed = [t["return_pct"] for t in mine if not t["open"]]
        summary.append({
            "strategy": sid,
            "strategy_name": mine[0]["strategy_name"],
            "closed": len(closed),
            "open": len(mine) - len(closed),
            "win_rate": round(sum(r > 0 for r in closed) / len(closed), 3) if closed else None,
            "avg_return_pct": round(sum(closed) / len(closed), 2) if closed else None,
            "total_return_pct": round(sum(closed), 2),
        })
    return {"trades": trades[::-1], "summary": summary}
