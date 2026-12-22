"""Paper record: every BUY and SELL strategy alert the app gave, replayed as pretend trades.

A BUY opens a trade at that day's close; the next SELL of the same strategy and symbol closes it. A SELL with nothing
open and a BUY while a trade is open are ignored. Fees + slippage are paid on each side, like the backtests.
A record with a share owns only that part of the planned amount; SIZE changes the share of an open trade.
Unlike a backtest, this only contains alerts given live, so it cannot be fitted to the past.
"""

from app.config import settings


def _net(entry: float, exit_: float) -> float:
    cost = (settings.fee_bps + settings.slippage_bps) / 10_000
    return round(((exit_ * (1 - cost)) / (entry * (1 + cost)) - 1) * 100, 2)


def _net_shares(steps: list[tuple[float, float]]) -> float:
    """Result on the planned amount from (price, share owned from there on); the rest earns nothing."""
    cost = (settings.fee_bps + settings.slippage_bps) / 10_000
    value, price, share = 1.0, steps[0][0], 0.0
    for px, new in steps:
        value *= (1 + share * (px / price - 1)) * (1 - cost * abs(new - share))
        price, share = px, new
    return round((value - 1) * 100, 2)


def record(alerts: list[dict], last_price: dict[str, float | None], names: dict[str, str]) -> dict:
    """`alerts` oldest first (strategy, symbol, action, price, bar_ts). Returns trades newest first and a summary per strategy."""
    open_: dict[tuple[str, str], dict] = {}
    trades: list[dict] = []
    steps: dict[tuple[str, str], list[tuple[float, float]]] = {}  # open trades that own a share
    for a in alerts:
        key = (a["strategy"], a["symbol"])
        if a["action"] == "BUY" and key not in open_:
            open_[key] = {"strategy": a["strategy"], "strategy_name": names.get(a["strategy"], a["strategy"]),
                          "symbol": a["symbol"], "entry_date": a["bar_ts"], "entry_price": a["price"],
                          "entry_given_at": a.get("created_at"), "exit_date": None, "exit_price": None,
                          "exit_given_at": None, "open": True, "return_pct": None}
            trades.append(open_[key])
            if a.get("share") is not None:
                steps[key] = [(a["price"], a["share"])]
        elif a["action"] == "SIZE" and key in steps:
            steps[key].append((a["price"], a["share"]))
        elif a["action"] == "SELL" and key in open_:
            t = open_.pop(key)
            t.update(exit_date=a["bar_ts"], exit_price=a["price"], exit_given_at=a.get("created_at"), open=False,
                     return_pct=_net_shares([*steps.pop(key), (a["price"], 0.0)]) if key in steps
                     else _net(t["entry_price"], a["price"]))
    for key, t in open_.items():  # still open: marked at the latest close, without the exit costs being final
        px = last_price.get(t["symbol"])
        result = _net_shares([*steps[key], (px, 0.0)]) if px and key in steps else _net(t["entry_price"], px) if px else None
        t["return_pct"] = result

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
