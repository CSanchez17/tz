"""Runs scans for the watchlist, sends alerts and pushes updates. Used by the scheduler and the API."""

import logging
import threading

from app import auth
from app.config import settings
from app.db.session import SessionLocal
from app.pipeline import ACTIONABLE, alert_text, scan_strategies, scan_symbol, update_outcomes
from app.realtime import broadcaster
from app.services import smart_alerts, telegram_notifier
from app.services import watchlist as wl_service
from app.services.market_hours import stock_scan_due

log = logging.getLogger(__name__)
_scan_lock = threading.Lock()  # a manual scan waits for a running scheduled scan instead of fetching twice


def scan(symbols: list[str] | None = None, respect_market_hours: bool = False) -> list[dict]:
    with _scan_lock:
        return _scan(symbols, respect_market_hours)


def _scan(symbols: list[str] | None, respect_market_hours: bool) -> list[dict]:
    watchlist = wl_service.all_symbols()  # every user's symbols; market data is shared
    results = []
    with SessionLocal() as db:
        for symbol in [s for s in symbols if s in watchlist] if symbols else list(watchlist):
            asset_class = watchlist[symbol]
            if respect_market_hours and asset_class != "CRYPTO" and settings.data_mode == "live" and not stock_scan_due(symbol):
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
    scheduler.start()
    return scheduler
