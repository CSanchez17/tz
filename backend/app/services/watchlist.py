"""Each user's watchlist, stored in the database so symbols can be added and removed from the UI.

A user's list is seeded from the configured defaults (settings.watchlist()) the first time it is read while empty.
Removing a symbol only removes it from the list: its signals and strategy alerts stay in the database (market data
is shared by all users). Every request looks the watchlist up, so each user's list is kept in memory and reloaded
only after a change (single process). The scanner scans the symbols of all users (`all_symbols`).
"""

import re
import threading
from dataclasses import dataclass

from sqlalchemy import func, select

from app import plans
from app.config import SYMBOL_NAMES, AssetClass, settings
from app.core.holding import Holding
from app.db.models import User, WatchlistItem
from app.db.session import SessionLocal
from app.services.market_provider import get_bars
from app.services.source import SourceDown

# Tickers as yfinance / Kraken spell them: AAPL, BRK-B, EUNL.DE, ^GSPC, BTC/USD.
SYMBOL_RE = re.compile(r"^\^?[A-Z0-9][A-Z0-9.\-=]{0,15}(/[A-Z]{2,5})?$")
MIN_DAILY_BARS = 5


@dataclass(frozen=True)
class Entry:
    symbol: str
    asset_class: AssetClass
    name: str
    holding: Holding | None = None


class WatchlistError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


_lock = threading.RLock()
_entries: dict[int, list[Entry]] = {}
_all: dict[str, AssetClass] | None = None


# Earlier default names, replaced by the current SYMBOL_NAMES so the S&P 500 index is not confused with the funds.
# A name the user chose is left alone.
_OLD_DEFAULT_NAMES = {
    "SPY": "SPDR S&P 500 ETF",
    "SXR8.DE": "iShares Core S&P 500 UCITS ETF USD (Acc)",
    "^GSPC": "S&P 500 index",
}


def _rename_old_defaults(db, user_id: int) -> None:
    for symbol, old in _OLD_DEFAULT_NAMES.items():
        row = db.get(WatchlistItem, (user_id, symbol))
        if row is not None and row.name == old and symbol in SYMBOL_NAMES:
            row.name = SYMBOL_NAMES[symbol]
    db.commit()


def _load(user_id: int) -> list[Entry]:
    with _lock:
        if user_id not in _entries:
            with SessionLocal() as db:
                mine = select(WatchlistItem).where(WatchlistItem.user_id == user_id)
                if not db.scalar(select(func.count()).select_from(mine.subquery())):
                    defaults = settings.watchlist()
                    if settings.auth_mode == "on":  # a new account gets the defaults its plan covers
                        plan = db.scalar(select(User.plan).where(User.id == user_id)) or "free"
                        defaults = {s: ac for s, ac in defaults.items() if s in plans.active(defaults, plan)}
                    for pos, (symbol, asset_class) in enumerate(defaults.items()):
                        db.add(WatchlistItem(user_id=user_id, symbol=symbol, asset_class=asset_class,
                                             name=SYMBOL_NAMES.get(symbol, symbol), position=pos))
                    db.commit()
                    _reset_all()
                _rename_old_defaults(db, user_id)
                rows = db.scalars(mine.order_by(WatchlistItem.position, WatchlistItem.added_at))
                _entries[user_id] = [Entry(r.symbol, r.asset_class, r.name, r.holding) for r in rows]  # type: ignore[arg-type]
        return _entries[user_id]


def entries(user_id: int) -> list[Entry]:
    return list(_load(user_id))


def current(user_id: int) -> dict[str, AssetClass]:
    """Symbol -> asset class of one user's list, in display order."""
    return {e.symbol: e.asset_class for e in _load(user_id)}


def names(user_id: int) -> dict[str, str]:
    return {e.symbol: e.name for e in _load(user_id)}


def holdings(user_id: int) -> dict[str, Holding | None]:
    """How long the user wants to hold each asset; None until they choose."""
    return {e.symbol: e.holding for e in _load(user_id)}


def set_holding(user_id: int, symbol: str, holding: Holding | None) -> None:
    with _lock:
        if symbol not in current(user_id):
            raise WatchlistError(404, f"{symbol} is not on the watchlist")
        with SessionLocal() as db:
            db.get(WatchlistItem, (user_id, symbol)).holding = holding
            db.commit()
        _entries.pop(user_id, None)


def all_symbols() -> dict[str, AssetClass]:
    """Every symbol on any user's list that their plan covers: what the scanner and the warm-up fetch."""
    global _all
    with _lock:
        if _all is None:
            with SessionLocal() as db:
                rows = db.execute(select(WatchlistItem.user_id, WatchlistItem.symbol, WatchlistItem.asset_class, User.plan)
                                  .join(User, User.id == WatchlistItem.user_id)
                                  .where(User.disabled.is_(False))
                                  .order_by(WatchlistItem.position, WatchlistItem.added_at))
                lists: dict[int, dict[str, AssetClass]] = {}
                plan_of: dict[int, str] = {}
                for user_id, symbol, asset_class, plan in rows:
                    lists.setdefault(user_id, {})[symbol] = asset_class
                    plan_of[user_id] = plan
                _all = {}
                for user_id, wl in lists.items():
                    covered = plans.active(wl, plan_of[user_id]) if settings.auth_mode == "on" else set(wl)
                    for symbol, asset_class in wl.items():
                        if symbol in covered:
                            _all.setdefault(symbol, asset_class)
        return dict(_all)


def _reset_all() -> None:
    global _all
    _all = None


def reset_cache() -> None:
    with _lock:
        _entries.clear()
        _reset_all()


def infer_asset_class(symbol: str) -> AssetClass | None:
    if "/" in symbol:
        return "CRYPTO"
    if symbol.startswith("^"):
        return "INDEX"
    return None


def add(user_id: int, symbol: str, asset_class: str | None = None, name: str | None = None,
        plan: str | None = None) -> Entry:
    """Add a symbol to one user's list. `plan` set (AUTH_MODE=on): refused with 403 beyond the plan's limits."""
    symbol = symbol.strip().upper()
    if not SYMBOL_RE.match(symbol):
        raise WatchlistError(400, f"'{symbol}' is not a valid ticker (examples: AAPL, EUNL.DE, ^GSPC, BTC/USD)")
    inferred = infer_asset_class(symbol)
    if inferred:
        if asset_class and asset_class != inferred:
            raise WatchlistError(400, f"{symbol} is a {inferred} symbol, not {asset_class}")
        asset_class = inferred
    elif asset_class not in ("STOCK", "ETF"):
        raise WatchlistError(400, "choose STOCK or ETF for this symbol")
    if symbol in current(user_id):
        raise WatchlistError(409, f"{symbol} is already on the watchlist")
    if plan and (why := plans.check_add(current(user_id), asset_class, plan)):
        raise WatchlistError(403, why)
    try:  # outside the lock: a download can take seconds
        daily = get_bars(symbol, asset_class, "1d", 30)  # type: ignore[arg-type]
    except SourceDown as e:
        raise WatchlistError(503, f"no connection to the price source, {symbol} was not added") from e
    except Exception as e:  # provider errors: unknown ticker, delisted, network
        raise WatchlistError(400, f"no price data for {symbol}: {e}") from e
    if len(daily) < MIN_DAILY_BARS:
        raise WatchlistError(400, f"no price data for {symbol} (found {len(daily)} daily bars)")
    entry = Entry(symbol, asset_class, (name or "").strip()[:120] or SYMBOL_NAMES.get(symbol, symbol))  # type: ignore[arg-type]
    with _lock:
        if symbol in current(user_id):
            raise WatchlistError(409, f"{symbol} is already on the watchlist")
        with SessionLocal() as db:
            last = db.scalar(select(func.max(WatchlistItem.position)).where(WatchlistItem.user_id == user_id))
            db.add(WatchlistItem(user_id=user_id, symbol=entry.symbol, asset_class=entry.asset_class, name=entry.name,
                                 position=(last or 0) + 1))
            db.commit()
        _entries.pop(user_id, None)
        _reset_all()
    return entry


def remove(user_id: int, symbol: str) -> None:
    with _lock:
        if symbol not in current(user_id):
            raise WatchlistError(404, f"{symbol} is not on the watchlist")
        if len(current(user_id)) <= 1:
            raise WatchlistError(400, "the watchlist needs at least one symbol")
        with SessionLocal() as db:
            item = db.get(WatchlistItem, (user_id, symbol))
            if item:
                db.delete(item)
                db.commit()
        _entries.pop(user_id, None)
        _reset_all()
