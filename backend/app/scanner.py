"""Runs scans for the watchlist, sends alerts and pushes updates. Used by the scheduler and the API."""

import logging
import threading
from datetime import datetime, timedelta, timezone

from app import auth
from app.config import settings
from app.db.session import SessionLocal
from app.pipeline import (
    ACTIONABLE, alert_text, record_combined, record_dip, record_extreme_fear, record_holding_rules, record_test_signal,
    scan_strategies, scan_symbol, update_outcomes,
)
from app.realtime import broadcaster
from app.services import auto_trade, chart_news, market_scan, model_portfolios, news_scores, simulation, smart_alerts, telegram_notifier
from app.services import watchlist as wl_service
from app.services.market_hours import stock_scan_due
from app.services.market_provider import refresh

log = logging.getLogger(__name__)
_scan_lock = threading.Lock()  # a manual scan waits for a running scheduled scan instead of fetching twice


def scan(symbols: list[str] | None = None, respect_market_hours: bool = False) -> list[dict]:
    with _scan_lock:
        return _scan(symbols, respect_market_hours)


def _scan(symbols: list[str] | None, respect_market_hours: bool) -> list[dict]:
    watchlist = wl_service.all_symbols()  # every user's symbols; market data is shared
    results = []
    due = {
        s: watchlist[s] for s in symbols or watchlist
        if s in watchlist and not (respect_market_hours and watchlist[s] != "CRYPTO" and settings.data_mode == "live" and not stock_scan_due(s))
    }
    # Signals and alerts come from up-to-date bars only: saved bars would turn an old setup into a new alert.
    current = refresh(due)
    if due and not current:
        log.warning("scan skipped: no connection to the price sources")
        return []
    with SessionLocal() as db:
        for symbol, asset_class in due.items():
            if symbol not in current:
                log.warning("scan skipped for %s: its bars are not up to date", symbol)
                continue
            try:
                rec, created = scan_symbol(db, symbol, asset_class)
            except Exception:
                log.exception("scan failed for %s", symbol)
                continue
            try:
                for alert in scan_strategies(db, symbol, asset_class):
                    broadcaster.publish({"type": "alert", "data": alert.to_dict()}, symbol=symbol)
                    telegram_notifier.send(f"{alert_text(alert)}\n\n{telegram_notifier.DISCLAIMER}")
            except Exception:
                log.exception("strategy scan failed for %s", symbol)
            for record_trial in (record_test_signal, record_combined, record_extreme_fear, record_dip, record_holding_rules,
                                 news_scores.record):
                try:
                    record_trial(db, symbol, asset_class)
                except Exception:
                    log.exception("%s.%s failed for %s", record_trial.__module__, record_trial.__name__, symbol)
            data = rec.to_dict()
            results.append(data)
            if created:
                broadcaster.publish({"type": "signal", "data": data}, symbol=symbol)
                if rec.status in ACTIONABLE:
                    telegram_notifier.send(telegram_notifier.format_ticket(data))
        try:
            if update_outcomes(db):
                broadcaster.publish({"type": "outcomes"})
        except Exception:
            log.exception("outcome update failed")
        for alert in smart_alerts.run(db, watchlist):
            broadcaster.publish({"type": "smart_alert", "data": alert.to_dict()}, user_id=alert.user_id, symbol=alert.symbol)
            if alert.user_id in (None, auth.owner_id()):  # the Telegram chat is the owner's: no other user's holdings
                telegram_notifier.send(f"{alert.title}\n{alert.body}\n\n{telegram_notifier.DISCLAIMER}")
    return results


def start_scheduler():
    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler(timezone="UTC")
    # A few minutes after each quarter hour so hourly bars are closed and published by the provider.
    scheduler.add_job(scan, "cron", minute="2,17,32,47", kwargs={"respect_market_hours": True}, max_instances=1, coalesce=True)
    scheduler.add_job(chart_news.record_all, "cron", minute="9,39", max_instances=1, coalesce=True,
                      next_run_time=datetime.now(timezone.utc) + timedelta(minutes=3))
    # Hourly, not at a fixed time after the close: the PC may be asleep then. It does nothing when the last session is done.
    if market_scan.enabled():
        soon = datetime.now(timezone.utc) + timedelta(minutes=2)
        scheduler.add_job(market_scan.run, "cron", minute=40, max_instances=1, coalesce=True, next_run_time=soon)
    if model_portfolios.enabled():
        soon = datetime.now(timezone.utc) + timedelta(minutes=1)
        scheduler.add_job(model_portfolios.run, "cron", minute=50, max_instances=1, coalesce=True, next_run_time=soon)
    if simulation.enabled():
        soon = datetime.now(timezone.utc) + timedelta(minutes=1)
        scheduler.add_job(simulation.run, "cron", minute="5,20,35,50", max_instances=1, coalesce=True, next_run_time=soon)
    scheduler.add_job(auto_trade.run, "cron", minute="5,20,35,50", max_instances=1, coalesce=True)
    scheduler.start()
    return scheduler
