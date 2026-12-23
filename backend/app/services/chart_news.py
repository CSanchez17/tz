"""Good and bad news for the dots on the chart: saved headlines, the company's SEC filings and its results days.

News sources only give the last days, so every scan saves the headlines of the watched assets. Before the first saved
day only US companies have dots, from their filings and results of the last years. Information only."""

import logging
import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import AssetClass, settings, symbol_info
from app.db.models import ArchivedNews
from app.services import background, news_sources, sec_collector, source
from app.services.market_provider import get_bars

log = logging.getLogger(__name__)
FILING_DAYS = 1500
FILINGS_TTL = 24 * 3600.0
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


def record(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Save the current headlines (every scan)."""
    try:
        news = news_sources.headlines(symbol, asset_class, symbol_info(symbol, asset_class)["name"])
    except source.SourceDown as e:
        log.warning("no headlines to save for %s: %s", symbol, e)
        return
    _save(db, symbol, news)


def _archive(db: Session, symbol: str) -> list[dict]:
    rows = db.scalars(select(ArchivedNews).where(ArchivedNews.symbol == symbol))
    # The feeds may only be shown to their reader for personal use.
    hidden = news_sources.FEEDS if settings.auth_mode == "on" else {}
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
        out = source.call("sec", ("filings", symbol), lambda: sec_collector.filing_news(symbol, FILING_DAYS))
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


def history(db: Session, symbol: str, asset_class: AssetClass, name: str | None, own: dict[str, str] | None) -> list[dict]:
    """Good and bad news of the asset, oldest first. Headlines that only report a price move are left out."""
    try:
        _save(db, symbol, news_sources.headlines(symbol, asset_class, name))
    except source.SourceDown as e:
        log.warning("no new headlines for %s: %s", symbol, e)
    stock = asset_class == "STOCK"
    news = _archive(db, symbol) + (_past_filings(symbol) if stock else [])
    events = [n for n in news_sources.with_tone(news, symbol, asset_class, name, own) if n["tone"]["event"]]
    results = []
    if stock:
        try:
            results = _results(symbol)
        except Exception:
            log.warning("results days failed for %s", symbol, exc_info=True)
    return sorted(news_sources.merge([events]) + results, key=lambda n: n["datetime"])
