"""Scan pipeline: data -> features -> playbook -> (triage, audit) -> risk -> persist."""

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import forensic_auditor
from app.agents.triage import triage
from app.config import BROAD_INDEX, AssetClass, settings
from app.core import combined, dip, extreme_fear
from app.core.holding import ID_LONG, ID_MONTHLY
from app.core.indicators import add_features
from app.core.outcome import simulate
from app.core.playbook import EventContext, build_signal
from app.core.strategies import BY_ID, DEEP_FALL, current_states, deep_fall_state
from app.core.risk_engine import evaluate
from app.db.models import SignalRecord, StrategyAlert
from app.schemas.trade_signal import TradeSignal
from app.services import holding, news_provider, sec_collector
from app.services.market_hours import calendar_code
from app.services.market_provider import get_bars, is_current

log = logging.getLogger(__name__)
ACTIONABLE = {"LONG", "SHORT"}
TRACKED = ACTIONABLE | {"VETOED"}  # vetoed signals are tracked too, to measure whether the veto helps


def scan_strategies(db: Session, symbol: str, asset_class: AssetClass) -> list[StrategyAlert]:
    """Store a BUY/SELL alert when a strategy changes state on the last closed daily bar. Returns the new alerts."""
    daily = get_bars(symbol, asset_class, "1d", 1500)
    bar_ts = daily.index[-1].to_pydatetime()
    close = float(daily["close"].iloc[-1])
    new = []
    for st in current_states(daily):
        if st["action"] not in ("BUY", "SELL"):
            continue
        exists = db.scalar(
            select(StrategyAlert).where(
                StrategyAlert.strategy == st["id"], StrategyAlert.symbol == symbol, StrategyAlert.bar_ts == bar_ts
            )
        )
        if exists:
            continue
        alert = StrategyAlert(
            strategy=st["id"],
            symbol=symbol,
            asset_class=asset_class,
            bar_ts=bar_ts,
            action=st["action"],
            price=close,
            guidance=st["guidance"][:400],
        )
        db.add(alert)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        new.append(alert)
    return new


def record_test_signal(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Record the rule on trial for the paper record; it sends no alert.

    A buy counts only on the day it appears. A sale is also recorded late, at the latest close, if the app was off on
    the day itself, so that no pretend trade stays open by mistake.
    """
    daily = get_bars(symbol, asset_class, "1d", 1500)
    st = deep_fall_state(daily, asset_class)
    if st is None:
        return
    last = _last_record(db, DEEP_FALL.id, symbol)
    is_open = last is not None and last.action == "BUY"
    if st["started"] and not is_open:
        action = "BUY"
    elif is_open and not st["in_position"]:
        action = "SELL"
    else:
        return
    _record(db, DEEP_FALL.id, symbol, asset_class, daily, action, f"Test signal, not advice. 14-day RSI {st['rsi']:.0f}.")


def record_combined(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Record the combined signal on trial for the paper record; it sends no alert.

    The first record starts at the latest close, also when the signal has been long for a while: its trades last for
    years, so waiting for a new one would leave the record empty.
    """
    if symbol not in BROAD_INDEX:
        return
    daily, market = get_bars(symbol, asset_class, "1d", 1500), get_bars("^GSPC", "INDEX", "1d", 1500)
    if not is_current("^GSPC", "1d") or (st := combined.state(daily, market)) is None:
        return
    last = _last_record(db, combined.ID, symbol)
    owned = last.share if last is not None and last.action != "SELL" else 0.0
    if st["share"] == owned:
        return
    action = "BUY" if not owned else "SIZE" if st["share"] else "SELL"
    _record(db, combined.ID, symbol, asset_class, daily, action, f"Test signal, not advice. {st['text']}", st["share"])


def record_extreme_fear(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Record the extreme-fear signal on trial for the paper record; it sends no alert."""
    if asset_class == "CRYPTO" or symbol == "^VIX":
        return
    daily, vix = get_bars(symbol, asset_class, "1d", 5), get_bars("^VIX", "INDEX", "1d", 1500)["close"]
    if not is_current("^VIX", "1d"):
        return
    # Only VIX closes known at this asset's close: exchanges outside the US close before the VIX does.
    known = daily.index[-1].date() - timedelta(days=int(calendar_code(symbol) != "XNYS"))
    if (st := extreme_fear.state(vix[vix.index.date <= known])) is None:
        return
    last = _last_record(db, extreme_fear.ID, symbol)
    is_open = last is not None and last.action == "BUY"
    if st["in_position"] == is_open or (st["in_position"] and st["bars"] > extreme_fear.LATE_BARS):
        return
    _record(db, extreme_fear.ID, symbol, asset_class, daily, "SELL" if is_open else "BUY", f"Test signal, not advice. VIX {st['vix']}.")


def record_dip(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Record the dip trade on trial for the paper record; it sends no alert.

    The rule is fixed, so days missed while the app was off are filled in from the daily bars.
    """
    if symbol not in dip.SYMBOLS:
        return
    daily = get_bars(symbol, asset_class, "1d", 1500)
    if len(daily) < dip.MIN_BARS:
        return
    for sid, depth in dip.DEPTHS.items():
        last = _last_record(db, sid, symbol)
        known = (last.action, _utc(last.bar_ts), last.price) if last is not None else None
        for e in dip.replay(daily, depth, known)[0]:
            _record(db, sid, symbol, asset_class, daily, e["action"], f"Test signal, not advice. {e['text']}",
                    at=(e["ts"].to_pydatetime(), e["price"]))


def _utc(ts: datetime) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def record_holding_rules(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Record the monthly and the long-term rule for the paper record; they send no alert.

    Like the combined signal, a record starts at the latest close even when its rule has said buy for a while.
    """
    daily = get_bars(symbol, asset_class, "1d", 1500)
    rules = holding.rules(symbol, asset_class, daily)
    for sid, rule in ((ID_MONTHLY, rules["monthly"]), (ID_LONG, rules["long"])):
        last = _last_record(db, sid, symbol)
        owned = last.share if last is not None and last.action != "SELL" else 0.0
        # N/A changes nothing; WAIT means keep, but don't buy
        share = {"BUY / HOLD": 1.0, "KEEP HALF": 0.5, "STAY OUT": 0.0}.get(rule["action"], owned)
        if share == owned:
            continue
        action = "BUY" if not owned else "SIZE" if share else "SELL"
        _record(db, sid, symbol, asset_class, daily, action, f"Test signal, not advice. {rule['text']}", share)


def _last_record(db: Session, strategy: str, symbol: str) -> StrategyAlert | None:
    q = select(StrategyAlert).where(StrategyAlert.strategy == strategy, StrategyAlert.symbol == symbol)
    return db.scalar(q.order_by(StrategyAlert.bar_ts.desc()).limit(1))


def _record(
    db: Session, strategy: str, symbol: str, asset_class: AssetClass, daily: pd.DataFrame, action: str, guidance: str,
    share: float | None = None, at: tuple[datetime, float] | None = None,
) -> None:
    """`at` is the time and price of the pretend trade; without it, the latest close."""
    ts, price = at or (daily.index[-1].to_pydatetime(), float(daily["close"].iloc[-1]))
    db.add(
        StrategyAlert(
            strategy=strategy,
            symbol=symbol,
            asset_class=asset_class,
            bar_ts=ts,
            action=action,
            price=price,
            share=share,
            guidance=guidance,
        )
    )
    try:
        db.commit()
    except IntegrityError:  # this bar is already recorded
        db.rollback()


def alert_text(a: StrategyAlert) -> str:
    return f"{a.action} {a.symbol} · {BY_ID[a.strategy].name}\n{a.guidance}"


def scan_symbol(db: Session, symbol: str, asset_class: AssetClass) -> tuple[SignalRecord, bool]:
    """Evaluate the last closed bar. Returns (record, created); created=False when the bar was already evaluated."""
    tf = settings.entry_timeframe
    daily = add_features(get_bars(symbol, asset_class, "1d", 300))
    intraday = add_features(get_bars(symbol, asset_class, "1h", 300))
    bar_ts = intraday.index[-1].to_pydatetime()

    existing = _find(db, symbol, tf, bar_ts)
    if existing:
        return existing, False

    has_news = asset_class in ("STOCK", "ETF") and not any(c in symbol for c in ".^")  # Finnhub: US tickers
    events = EventContext(
        earnings_dates=news_provider.earnings_dates(symbol) if asset_class == "STOCK" else [],
        macro_events=news_provider.macro_events(),
    )
    ev = build_signal(symbol, asset_class, daily, intraday, events, tf)
    rec = SignalRecord(symbol=symbol, asset_class=asset_class, timeframe=tf, bar_ts=bar_ts, status=ev.status, reasons=ev.reasons)

    if ev.signal:
        last = intraday.iloc[-1]
        news = news_provider.company_news(symbol) if has_news else []
        tri = triage(symbol, news)
        filings = sec_collector.recent_filings(symbol, days=2) if asset_class == "STOCK" else []
        move = float(last["close"] - intraday["close"].iloc[-6])
        divergence = bool(tri and abs(move) > last["atr14"] and (tri.sentiment > 0) != (move > 0))
        now = datetime.now(timezone.utc)
        earnings_recent = any(timedelta(0) <= now - d <= timedelta(days=2) for d in events.earnings_dates)
        audit = None
        if forensic_auditor.should_audit(bool(filings), earnings_recent, float(last["rvol"]), divergence, db):
            market = {"close": float(last["close"]), "move_5_bars": move, "rvol": float(last["rvol"]), "atr14": float(last["atr14"])}
            audit = forensic_auditor.audit(symbol, market, news, filings, db)

        risk = evaluate(ev.signal, float(last["atr14"]), audit)
        if risk.approved:
            rec.status = ev.signal.action
        else:
            rec.status = "VETOED" if any(r.startswith("narrative veto") for r in risk.reasons) else "REJECTED"
        rec.reasons = risk.reasons
        rec.signal = ev.signal.model_dump(mode="json")
        rec.risk = risk.model_dump()
        rec.triage = tri.model_dump() if tri else None
        rec.audit = audit.model_dump() if audit else None
        rec.outcome = "OPEN" if rec.status in TRACKED else None

    db.add(rec)
    try:
        db.commit()
    except IntegrityError:  # another worker evaluated the same bar
        db.rollback()
        return _find(db, symbol, tf, bar_ts), False
    return rec, True


def update_outcomes(db: Session) -> int:
    """Grade OPEN signals against the bars that closed after them."""
    open_recs = db.scalars(select(SignalRecord).where(SignalRecord.outcome == "OPEN")).all()
    by_symbol: dict[str, list[SignalRecord]] = defaultdict(list)
    for r in open_recs:
        by_symbol[r.symbol].append(r)
    changed = 0
    for symbol, recs in by_symbol.items():
        bars = get_bars(symbol, recs[0].asset_class, "1h", 300)
        for r in recs:
            ts = r.to_dict()["bar_ts"]
            res = simulate(TradeSignal(**r.signal), bars[bars.index > ts], settings.signal_expiry_bars)
            if res.outcome != "OPEN":
                r.outcome, r.outcome_r = res.outcome, res.r
                changed += 1
    db.commit()
    return changed


def _find(db: Session, symbol: str, tf: str, bar_ts: datetime) -> SignalRecord | None:
    return db.scalar(
        select(SignalRecord).where(SignalRecord.symbol == symbol, SignalRecord.timeframe == tf, SignalRecord.bar_ts == bar_ts)
    )
