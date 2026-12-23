"""Important news for the dots on the chart: saved headlines, the company's SEC filings and its results days.

News sources only give the last days, so the headlines of the watched assets are saved every half hour, day and night. Before the first saved
day only US companies have dots, from their filings and results of the last years. Information only."""

import logging
import time
from datetime import datetime, timezone

import pandas as pd

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import AssetClass, settings, symbol_info
from app.db.models import ArchivedNews
from app.db.session import SessionLocal
from app.services import background, filings, news_sources, source
from app.services import watchlist as wl_service
from app.services.market_provider import get_bars

log = logging.getLogger(__name__)
FILINGS_TTL = 1800.0
FILING = "SEC filing"
SMALL_MOVE = 1.0  # percent: a smaller reaction to results is neither good nor bad
_filings: dict[str, tuple[float, list[dict]]] = {}


def _save(db: Session, symbol: str, news: list[dict]) -> None:
    saved = set(db.scalars(select(ArchivedNews.headline).where(ArchivedNews.symbol == symbol)))
    for n in news:
        if n["source"] == FILING or not n["datetime"] or (title := n["headline"][:500]) in saved:
            continue  # filings are always available from the SEC
        saved.add(title)
        db.add(ArchivedNews(symbol=symbol, headline=title, source=(n["source"] or "")[:100] or None, url=n["url"],
                            published_at=datetime.fromisoformat(n["datetime"].replace("Z", "+00:00"))))
    try:
        db.commit()
    except IntegrityError:  # another request saved them meanwhile
        db.rollback()


def record_all() -> None:
    """Save the headlines of all watched assets and read new SEC filings. Runs on its own, not with the scans: news also
    comes out when the exchange is closed."""
    if settings.data_mode == "demo":
        return
    with SessionLocal() as db:
        for symbol, asset_class in wl_service.all_symbols().items():
            try:
                record(db, symbol, asset_class)
                if asset_class == "STOCK" and filings.read_new(db, symbol):
                    _filings.pop(symbol, None)
            except source.SourceDown as e:
                log.warning("filings of %s not read: %s", symbol, e)
            except Exception:
                db.rollback()
                log.exception("news not saved for %s", symbol)


def record(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Save the current headlines."""
    try:
        news = news_sources.headlines(symbol, asset_class, symbol_info(symbol, asset_class)["name"])
    except source.SourceDown as e:
        log.warning("no headlines to save for %s: %s", symbol, e)
        return
    _save(db, symbol, news)


def _archive(db: Session, symbol: str) -> list[dict]:
    rows = db.scalars(select(ArchivedNews).where(ArchivedNews.symbol == symbol))
    # The feeds may only be shown to their reader for personal use.
    hidden = news_sources.PERSONAL_ONLY if settings.auth_mode == "on" else {}
    return [{"headline": r.headline, "source": r.source, "url": r.url,
             "datetime": (r.published_at if r.published_at.tzinfo else r.published_at.replace(tzinfo=timezone.utc)).isoformat()}
            for r in rows if r.source not in hidden]


def _past_filings(symbol: str) -> list[dict]:
    if settings.data_mode == "demo":
        return []
    hit = _filings.get(symbol)
    if hit and time.monotonic() - hit[0] < FILINGS_TTL:
        return hit[1]
    try:
        out = source.call("sec", ("past filings", symbol), lambda: filings.news(symbol, filings.DAYS))
    except source.SourceDown as e:
        log.warning("past filings failed for %s: %s", symbol, e)
        return hit[1] if hit else []
    _filings[symbol] = (time.monotonic(), out)
    return out


def _results(symbol: str) -> list[dict]:
    """Each results day, good or bad by what the price did on the first close after it."""
    close = get_bars(symbol, "STOCK", "1d", 1500)["close"]
    change = close.pct_change() * 100
    out = []
    for t in background.results_times(symbol):
        if at := background.reaction_bars([t], close.index):
            move = float(change.iloc[at[0]])
            mark = "neutral" if abs(move) < SMALL_MOVE else "good" if move > 0 else "bad"
            out.append({"headline": f"{symbol} published its results. First close after them: {move:+.1f}%.", "source": FILING,
                        "url": None, "datetime": t.tz_convert("UTC").isoformat(),
                        "tone": {"mark": mark, "tag": "Results", "event": True}})
    return out


def _once(news: list[dict]) -> list[dict]:
    """A CEO change or a merger comes from the company, the SEC and many sites: the first report of a day stands for it.
    Several products can come out on one day, so those all stay."""
    first: dict[tuple[str, str], dict] = {}
    for n in sorted(news, key=lambda n: n["datetime"]):
        t = n["tone"]
        several = t["mark"] != "neutral" or t.get("manual") or t["tag"] == "New product"
        first.setdefault((n["datetime"][:10], n["headline"] if several else t["tag"]), n)
    return list(first.values())


def _color(news: list[dict], symbol: str, asset_class: AssetClass) -> list[dict]:
    """Important news without a direction gets the color of the first close after it, when that move was larger than a
    normal day. The move is shown with it: other news of the day may be the reason."""
    if not any(n["tone"]["mark"] == "neutral" and not n["tone"].get("manual") for n in news):
        return news
    close = get_bars(symbol, asset_class, "1d", 1500)["close"]
    change = close.pct_change() * 100
    normal = change.rolling(60, min_periods=10).std().shift(1)
    out = []
    for n in news:
        if n["tone"]["mark"] == "neutral" and not n["tone"].get("manual"):
            at = pd.Timestamp(n["datetime"])
            # A coin's day ends at midnight UTC, a US stock's at 16:00 in New York.
            at = at.tz_convert("UTC").normalize() if asset_class == "CRYPTO" else at.tz_convert(background.NY)
            if bar := background.reaction_bars([at], close.index):
                move, usual = float(change.iloc[bar[0]]), float(normal.iloc[bar[0]])
                text = f"First close after it: {move:+.1f}%."
                if usual == usual:  # not NaN: enough bars before it
                    text += f" A normal day is up to {usual:.1f}% either way. Other news may have moved it too."
                    if abs(move) > usual:
                        n = n | {"tone": n["tone"] | {"mark": "good" if move > 0 else "bad"}}
                n = n | {"reaction": text}
        out.append(n)
    return out


def history(db: Session, symbol: str, asset_class: AssetClass, name: str | None, own: dict[str, str] | None) -> list[dict]:
    """Important news of the asset, oldest first. Headlines that only report a price move are left out."""
    try:
        _save(db, symbol, news_sources.headlines(symbol, asset_class, name))
    except source.SourceDown as e:
        log.warning("no new headlines for %s: %s", symbol, e)
    stock = asset_class == "STOCK"
    news = _archive(db, symbol) + (_past_filings(symbol) if stock else [])
    events = [n for n in news_sources.with_tone(news, symbol, asset_class, name, own) if n["tone"]["event"]]
    events = _once(news_sources.merge([events]))
    try:
        events = _color(events, symbol, asset_class)
    except Exception:
        log.warning("price moves after the news failed for %s", symbol, exc_info=True)
    results = []
    if stock:
        try:
            results = _results(symbol)
        except Exception:
            log.warning("results days failed for %s", symbol, exc_info=True)
    return sorted(events + results, key=lambda n: n["datetime"])
