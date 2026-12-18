"""The user's watchlist, stored in the database so symbols can be added and removed from the UI.

The table is seeded from the configured defaults (settings.watchlist()) the first time it is read while empty.
Removing a symbol only removes it from the list: its signals and strategy alerts stay in the database.
Every request looks the watchlist up, so it is kept in memory and reloaded only after a change (single process).
"""

import re
import threading
from dataclasses import dataclass

from sqlalchemy import func, select

from app.config import SYMBOL_NAMES, AssetClass, settings
from app.db.models import WatchlistItem
from app.db.session import SessionLocal
from app.services.market_provider import get_bars

# Tickers as yfinance / Kraken spell them: AAPL, BRK-B, EUNL.DE, ^GSPC, BTC/USD.
SYMBOL_RE = re.compile(r"^\^?[A-Z0-9][A-Z0-9.\-=]{0,15}(/[A-Z]{2,5})?$")
MIN_DAILY_BARS = 5


@dataclass(frozen=True)
class Entry:
    symbol: str
    asset_class: AssetClass
    name: str


class WatchlistError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


_lock = threading.RLock()
_entries: list[Entry] | None = None


# Earlier default names, replaced by the current SYMBOL_NAMES so the S&P 500 index is not confused with the funds.
# A name the user chose is left alone.
_OLD_DEFAULT_NAMES = {
    "SPY": "SPDR S&P 500 ETF",
    "SXR8.DE": "iShares Core S&P 500 UCITS ETF USD (Acc)",
    "^GSPC": "S&P 500 index",
}


def _rename_old_defaults(db) -> None:
    for symbol, old in _OLD_DEFAULT_NAMES.items():
        row = db.get(WatchlistItem, symbol)
        if row is not None and row.name == old and symbol in SYMBOL_NAMES:
            row.name = SYMBOL_NAMES[symbol]
    db.commit()


def _load() -> list[Entry]:
    global _entries
    with _lock:
        if _entries is None:
            with SessionLocal() as db:
                if not db.scalar(select(func.count()).select_from(WatchlistItem)):
                    for pos, (symbol, asset_class) in enumerate(settings.watchlist().items()):
                        db.add(WatchlistItem(symbol=symbol, asset_class=asset_class, name=SYMBOL_NAMES.get(symbol, symbol), position=pos))
                    db.commit()
                _rename_old_defaults(db)
                rows = db.scalars(select(WatchlistItem).order_by(WatchlistItem.position, WatchlistItem.added_at))
                _entries = [Entry(r.symbol, r.asset_class, r.name) for r in rows]  # type: ignore[arg-type]
        return _entries


def entries() -> list[Entry]:
    return list(_load())


def current() -> dict[str, AssetClass]:
    """Symbol -> asset class, in display order. Drop-in replacement for settings.watchlist()."""
    return {e.symbol: e.asset_class for e in _load()}


def names() -> dict[str, str]:
    return {e.symbol: e.name for e in _load()}


def reset_cache() -> None:
    global _entries
    with _lock:
        _entries = None


def infer_asset_class(symbol: str) -> AssetClass | None:
    if "/" in symbol:
        return "CRYPTO"
    if symbol.startswith("^"):
        return "INDEX"
    return None


def add(symbol: str, asset_class: str | None = None, name: str | None = None) -> Entry:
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
    if symbol in current():
        raise WatchlistError(409, f"{symbol} is already on the watchlist")
    try:  # outside the lock: a download can take seconds
        daily = get_bars(symbol, asset_class, "1d", 30)  # type: ignore[arg-type]
    except Exception as e:  # provider errors: unknown ticker, delisted, network
        raise WatchlistError(400, f"no price data for {symbol}: {e}") from e
    if len(daily) < MIN_DAILY_BARS:
        raise WatchlistError(400, f"no price data for {symbol} (found {len(daily)} daily bars)")
    entry = Entry(symbol, asset_class, (name or "").strip()[:120] or SYMBOL_NAMES.get(symbol, symbol))  # type: ignore[arg-type]
    with _lock:
        if symbol in current():
            raise WatchlistError(409, f"{symbol} is already on the watchlist")
        with SessionLocal() as db:
            last = db.scalar(select(func.max(WatchlistItem.position)))
            db.add(WatchlistItem(symbol=entry.symbol, asset_class=entry.asset_class, name=entry.name, position=(last or 0) + 1))
            db.commit()
        reset_cache()
    return entry


def remove(symbol: str) -> None:
    with _lock:
        if symbol not in current():
            raise WatchlistError(404, f"{symbol} is not on the watchlist")
        if len(current()) <= 1:
            raise WatchlistError(400, "the watchlist needs at least one symbol")
        with SessionLocal() as db:
            item = db.get(WatchlistItem, symbol)
            if item:
                db.delete(item)
                db.commit()
        reset_cache()
