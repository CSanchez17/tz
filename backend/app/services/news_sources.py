"""Headlines for people to read, from several sources: the usual one (Yahoo or Finnhub), the RSS feeds of well-known
English news sites, and the company's own SEC filings.

Shown in the News card, as the reason of a large move, and as the note of a gap when the usual source is down. The news
check of a signal and the news score on trial keep using news_provider.headlines alone, so these sources never change
them.

Only feeds that their publisher offers for personal, non-commercial reading; pages are not read, because the terms of
most sites forbid robots. They are therefore off with AUTH_MODE=on (docs/MONETIZATION.md §2). SEC filings are free for
any use.
"""

import logging
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import httpx

from app.agents import news_tone
from app.config import AssetClass, settings
from app.services import news_provider, sec_collector, source

log = logging.getLogger(__name__)
FEEDS = {
    "MarketWatch": ["https://feeds.content.dowjones.io/public/rss/mw_topstories",
                    "https://feeds.content.dowjones.io/public/rss/mw_bulletins"],
    "Fox Business": ["https://moxie.foxbusiness.com/google-publisher/latest.xml",
                     "https://moxie.foxbusiness.com/google-publisher/markets.xml",
                     "https://moxie.foxbusiness.com/google-publisher/technology.xml",
                     "https://moxie.foxbusiness.com/google-publisher/economy.xml"],
    "The New York Times": ["https://rss.nytimes.com/services/xml/rss/nyt/Business.xml",
                           "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml",
                           "https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml"],
    "BBC": ["https://feeds.bbci.co.uk/news/business/rss.xml", "https://feeds.bbci.co.uk/news/technology/rss.xml"],
    "TechCrunch": ["https://techcrunch.com/feed/"],
    "CryptoSlate": ["https://cryptoslate.com/feed/", "https://cryptoslate.com/feed/dailyfeed/"],
}
FEEDS_TTL = 900.0
FEED_DAYS = 7  # feeds of quiet sections go back months
FILING_DAYS = 30
FROM_FEEDS = 10  # headlines shown at most
FILINGS = 3
STORY_DAYS = timedelta(days=3)

# What a headline must name when the asset's own name does not fit.
US_MARKET = ["S&P 500", "Wall Street", "Dow", "US stocks", "stock market"]
SUBJECTS = {
    **dict.fromkeys(["^GSPC", "SPY", "VOO", "IVV", "VTI", "SXR8.DE"], US_MARKET),
    **dict.fromkeys(["EUNL.DE", "URTH", "VT"], [*US_MARKET, "global stocks", "world stocks", "global markets"]),
    "QQQ": ["Nasdaq", "tech stocks"], "DIA": ["Dow"], "IWM": ["Russell 2000", "small caps"], "^GDAXI": ["DAX"],
    "BTC/USD": ["Bitcoin", "BTC"], "ETH/USD": ["Ethereum", "Ether", "ETH"], "GOOGL": ["Alphabet", "Google"],
    "GOOG": ["Alphabet", "Google"], "META": ["Meta", "Facebook", "Instagram"],
}
LEGAL = re.compile(r"[\s,]+(incorporated|inc|corporation|corp|company|co|holdings?|group|limited|ltd|plc|pbc|llc|n\.?v|s\.?a|se"
                   r"|ag|technologies|platforms|class [a-c]|common stock)\.?$|\s*[(/\\].*$", re.I)

_found: dict[str, dict] = {}  # url -> headline, of the last FEED_DAYS days
_asked = float("-inf")


def subject(symbol: str, asset_class: AssetClass, name: str | None) -> list[str]:
    """What a headline must name to be about this asset; empty when nothing fits."""
    if symbol in SUBJECTS:
        return SUBJECTS[symbol]
    if asset_class in ("ETF", "INDEX"):
        return []
    if not name or name.upper() == symbol.upper():  # added without a name
        name = sec_collector.company_name(symbol) if asset_class == "STOCK" else symbol.split("/")[0]
    clean = (name or "").strip()
    while (shorter := LEGAL.sub("", clean).strip()) and shorter != clean:
        clean = shorter
    return [clean] if len(clean) > 1 else []


def _read(site: str, url: str) -> list[dict]:
    r = httpx.get(url, timeout=10, follow_redirects=True, headers={"User-Agent": "Traderz news reader"})
    r.raise_for_status()
    out = []
    for item in ElementTree.fromstring(r.content).iter("item"):
        title, link, when = (" ".join((item.findtext(k) or "").split()) for k in ("title", "link", "pubDate"))
        if title and when and link.startswith("https://"):
            at = parsedate_to_datetime(when).astimezone(timezone.utc)
            out.append({"headline": title, "source": site, "url": link, "datetime": at.isoformat()})
    return out


def _read_all() -> None:
    """Reads all feeds at once. One that fails is left out until the next time."""
    global _asked
    jobs = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [(url, pool.submit(_read, site, url)) for site, urls in FEEDS.items() for url in urls]
    failed = 0
    for url, job in jobs:
        try:
            _found.update({n["url"]: n for n in job.result()})
        except Exception as e:
            failed += 1
            log.warning("news feed failed: %s: %s", url, e)
    if failed == len(jobs):
        raise ConnectionError("no news feed answered")
    since = datetime.now(timezone.utc) - timedelta(days=FEED_DAYS)
    for url in [u for u, n in _found.items() if _time(n) < since]:
        del _found[url]
    _asked = time.monotonic()


def from_feeds(symbol: str, asset_class: AssetClass, name: str | None) -> list[dict]:
    """Headlines of the news sites that name the asset, newest first."""
    if settings.auth_mode == "on":
        return []
    if time.monotonic() - _asked >= FEEDS_TTL:
        try:
            source.call("feeds", "all", _read_all)
        except source.SourceDown:
            if not _found:
                raise
    names = subject(symbol, asset_class, name)
    if not names:
        return []
    named = re.compile(rf"(?<!\w)({'|'.join(re.escape(n) for n in names)})(?!\w)", re.I)
    return merge([[n for n in list(_found.values()) if named.search(n["headline"])]])[:FROM_FEEDS]


def _filings(symbol: str) -> list[dict]:
    return source.call("sec", ("news", symbol), lambda: sec_collector.filing_news(symbol, FILING_DAYS))[:FILINGS]


def _time(n: dict) -> datetime:
    return datetime.fromisoformat(n["datetime"]) if n["datetime"] else datetime.min.replace(tzinfo=timezone.utc)


def merge(lists: list[list[dict]]) -> list[dict]:
    """All headlines, newest first; the same story from two sources within three days is shown once."""
    out: list[dict] = []
    seen: list[tuple[datetime, set[str]]] = []
    for n in sorted((n for items in lists for n in items if n["headline"]), key=_time, reverse=True):
        words = set(re.findall(r"\w+", n["headline"].lower()))
        at = _time(n)
        seen = [(t, s) for t, s in seen if t - at <= STORY_DAYS]
        if not any(len(words & s) >= 0.7 * len(words | s) for _, s in seen):
            seen.append((at, words))
            out.append(n)
    return out


def _collect(asks: list[Callable[[], list[dict]]]) -> list[dict]:
    """Asks all sources at once. One that does not answer is left out; fails only when nothing came and one failed."""
    out, errors = [], []
    with ThreadPoolExecutor(max_workers=len(asks)) as pool:
        for job in [pool.submit(ask) for ask in asks]:
            try:
                out.append(job.result())
            except Exception as e:
                errors.append(e)
    if errors and not any(out):
        raise errors[0]
    return merge(out)


def _asks(symbol: str, asset_class: AssetClass, name: str | None) -> list[Callable[[], list[dict]]]:
    asks = [lambda: from_feeds(symbol, asset_class, name)]
    if asset_class == "STOCK":
        asks.append(lambda: _filings(symbol))
    return asks


def others(symbol: str, asset_class: AssetClass, name: str | None = None) -> list[dict]:
    """Headlines without the usual source, for when it is down."""
    return _collect(_asks(symbol, asset_class, name))


def headlines(symbol: str, asset_class: AssetClass, name: str | None = None) -> list[dict]:
    """Headlines of all sources, newest first."""
    if settings.data_mode == "demo":
        when = ((settings.demo_now or datetime.now(timezone.utc)) - timedelta(hours=30)).isoformat()
        filing = {"headline": f"{symbol} reported a major agreement (8-K)", "source": "SEC filing", "url": None, "datetime": when}
        order = {"headline": f"{symbol} wins $900 million order (demo)", "source": "Demo", "url": None, "datetime": when}
        return merge([news_provider.headlines(symbol), [filing] if asset_class == "STOCK" else [], [order] if symbol == "BREAKOUT" else []])
    return _collect([lambda: news_provider.headlines(symbol), *_asks(symbol, asset_class, name)])


def marked(symbol: str, asset_class: AssetClass, name: str | None = None, own: dict[str, str] | None = None) -> list[dict]:
    """Headlines of all sources, each with its `tone`: good, bad or neutral for this asset. `own`: headline -> mark the
    user set by hand, which goes before the rules."""
    return with_tone(headlines(symbol, asset_class, name), symbol, asset_class, name, own)


def with_tone(news: list[dict], symbol: str, asset_class: AssetClass, name: str | None, own: dict[str, str] | None) -> list[dict]:
    own = own or {}
    names: list[str] = []
    if settings.data_mode != "demo":
        try:
            names = subject(symbol, asset_class, name)
        except Exception as e:  # the company list did not answer: the ticker still works
            log.warning("name of %s unavailable: %s", symbol, e)
    ticker = "" if asset_class == "INDEX" else re.split(r"[./]", symbol)[0]
    return [n | {"tone": news_tone.own(own[n["headline"]]) if n["headline"] in own
                 else news_tone.tone(n["headline"], names, ticker)} for n in news]
