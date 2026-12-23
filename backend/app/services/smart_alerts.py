"""Alerts beyond single strategy signals: exit levels of held positions, changes of "What to do now", earnings of
held stocks, large gaps and high-impact market days. Runs after each scan; `key` makes every alert fire once.
Alerts about holdings belong to the user who holds them (`user_id`); verdict and calendar alerts are shared."""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import AssetClass, settings
from app.core.strategies import sell_trigger
from app.db.models import Position, SmartAlert, TargetWeight, VerdictState
from app.services import analysis, background, events
from app.services.market_provider import get_bars
from app.services import positions as positions_service
from app.services.positions import position_plan

log = logging.getLogger(__name__)


def _today():
    return (settings.demo_now or datetime.now(timezone.utc)).date()


def _add(db: Session, key: str, kind: str, severity: str, symbol: str | None, title: str, body: str,
         user_id: int | None = None) -> SmartAlert | None:
    if db.scalar(select(SmartAlert.id).where(SmartAlert.key == key)):
        return None
    alert = SmartAlert(key=key, kind=kind, severity=severity, symbol=symbol, title=title[:160], body=body[:600],
                       user_id=user_id)
    db.add(alert)
    try:
        db.commit()
    except IntegrityError:  # a parallel run stored it first
        db.rollback()
        return None
    return alert


def verdict_changes(db: Session, rows: list[dict]) -> list[SmartAlert]:
    new = []
    for r in rows:
        v = r.get("verdict")
        if r.get("error") or not v or v["action"] == "N/A":
            continue
        state = db.get(VerdictState, r["symbol"])
        if state is None:
            db.add(VerdictState(symbol=r["symbol"], action=v["action"], bar_ts=r["bar_ts"]))
            db.commit()
            continue
        if state.action == v["action"] or state.bar_ts == r["bar_ts"]:
            continue
        before = state.action
        state.action, state.bar_ts = v["action"], r["bar_ts"]
        db.commit()
        severity = "action" if v["action"] in ("STAY OUT", "BUY / HOLD") else "warn"
        a = _add(db, f"verdict:{r['symbol']}:{r['bar_ts'][:10]}", "VERDICT", severity, r["symbol"],
                 f"{r['symbol']}: {before} → {v['action']}", f"{v['headline']}. {v['detail']}")
        if a:
            new.append(a)
    return new


def position_alerts(db: Session, watchlist: dict[str, AssetClass], rows: dict[str, dict]) -> list[SmartAlert]:
    new = []
    today = _today()
    for p in db.scalars(select(Position)):
        ac = watchlist.get(p.symbol)
        if ac is None:
            continue
        v = (rows.get(p.symbol) or {}).get("verdict") or {}
        sell = sell_trigger(v)
        rule_exit = sell["price"] if sell else None
        plan = position_plan(p, ac, rule_exit)
        bar = (rows.get(p.symbol) or {}).get("bar_ts", today.isoformat())[:10]
        if plan:
            if plan["action"] == "SELL":
                a = _add(db, f"stop:{p.id}:{bar}", "STOP", "action", p.symbol, f"{p.symbol}: stop hit, sell",
                         plan["text"] + f" Position: {p.quantity:g} bought at {p.entry_price:,.2f}.", p.user_id)
                new += [a] if a else []
            if plan["reached_target_1"]:
                a = _add(db, f"t1:{p.id}", "TARGET", "action", p.symbol, f"{p.symbol}: target 1 reached",
                         f"Up {plan['r_multiple']:.1f}R. Consider selling part and moving the stop to "
                         f"{plan['stop']:,.2f}.", p.user_id)
                new += [a] if a else []
            if plan["action"] == "TAKE PROFIT" and plan["r_multiple"] >= 3:
                a = _add(db, f"t2:{p.id}", "TARGET", "action", p.symbol, f"{p.symbol}: target 2 reached", plan["text"],
                         p.user_id)
                new += [a] if a else []
        for day in events.earnings_dates(p.symbol) if ac == "STOCK" else []:
            if 0 <= (day - today).days <= 2:
                a = _add(db, f"earn:{p.user_id}:{p.symbol}:{day}", "EARNINGS", "warn", p.symbol,
                         f"{p.symbol} reports earnings {day:%a %b %d}",
                         "You own it. Results often gap the price 5-10% past any stop. Decide before the report: "
                         "keep, reduce or hedge." + (f" {size}" if (size := background.size_text(p.symbol)) else ""), p.user_id)
                new += [a] if a else []
        try:
            d = get_bars(p.symbol, ac, "1d", 30)
            gap = d["open"].iloc[-1] / d["close"].iloc[-2] - 1
            if abs(gap) >= 0.03:
                a = _add(db, f"gap:{p.user_id}:{p.symbol}:{d.index[-1].date()}", "GAP", "warn", p.symbol,
                         f"{p.symbol} gapped {gap * 100:+.1f}% at the open",
                         "A large gap usually follows news. Check the headlines and your stop before acting.",
                         p.user_id)
                new += [a] if a else []
        except Exception:
            log.warning("gap check failed for %s", p.symbol, exc_info=True)
    return new


def calendar_alerts(db: Session) -> list[SmartAlert]:
    today = _today()
    new = []
    for e in events.calendar({}, today, today + timedelta(days=1)):
        if e["impact"] != "high":
            continue
        when = "Today" if e["date"] == today.isoformat() else "Tomorrow"
        a = _add(db, f"event:{e['kind']}:{e['date']}", "EVENT", "info", None, f"{when}: {e['title']}",
                 f"{e['what']} {e['todo']}")
        new += [a] if a else []
    return new


def rebalance_alerts(db: Session, watchlist: dict[str, AssetClass]) -> list[SmartAlert]:
    """Per user: a holding drifted outside its target band."""
    targets: dict[int, dict[str, float]] = {}
    for t in db.scalars(select(TargetWeight)):
        targets.setdefault(t.user_id, {})[t.symbol] = t.weight_pct
    new = []
    for user_id, mine in targets.items():
        rows = list(db.scalars(select(Position).where(Position.user_id == user_id)))
        alloc = positions_service.enrich(rows, watchlist, mine)["allocation"] or {"rows": []}
        for r in alloc["rows"]:
            if r["status"] in ("over", "under"):
                a = _add(db, f"rebal:{user_id}:{r['symbol']}:{r['status']}:{_today()}", "REBALANCE", "warn",
                         r["symbol"], f"{r['symbol']}: {r['weight_pct']:.1f}% of the portfolio, target "
                         f"{r['target_pct']:g}%", r["text"], user_id)
                new += [a] if a else []
    return new


def run(db: Session, watchlist: dict[str, AssetClass]) -> list[SmartAlert]:
    rows = analysis.overview(watchlist)
    by_symbol = {r["symbol"]: r for r in rows}
    out: list[SmartAlert] = []
    steps = [lambda: verdict_changes(db, rows), lambda: calendar_alerts(db)]
    if settings.personal_advice:  # alerts about the user's own holdings are personal advice
        steps += [lambda: position_alerts(db, watchlist, by_symbol), lambda: rebalance_alerts(db, watchlist)]
    for step in steps:
        try:
            out += step()
        except Exception:
            log.exception("smart alert step failed")
            db.rollback()
    return out
