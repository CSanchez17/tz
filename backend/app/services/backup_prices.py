"""Second source for daily prices: Twelve Data fills the days that the usual source left out or could not deliver.

Used when TWELVE_DATA_API_KEY is set. The free plan has US stocks and funds only (800 calls a day, one per symbol and
gap) and is for personal use, so it is off with AUTH_MODE=on.
"""

from datetime import datetime, timezone

import httpx
import pandas as pd

from app.config import AssetClass, settings
from app.services.market_hours import sessions
from app.services.source import SourceDown

COLUMNS = ["open", "high", "low", "close", "volume"]
SAME_PRICE = 0.01  # closes of both sources differ by more than 1 % on a shared day: other split or other security
SHARED_DAYS = 5  # days before the gap that are compared


def covers(symbol: str, asset_class: AssetClass) -> bool:
    if settings.data_mode == "demo" or settings.auth_mode == "on" or not settings.twelve_data_api_key:
        return False
    return asset_class in ("STOCK", "ETF") and not any(c in symbol for c in ".^")


def missing_days(symbol: str, daily: pd.DataFrame, last: int, now: datetime | None = None) -> pd.DatetimeIndex:
    """Trading days without a bar among the `last` finished ones, never before the first bar."""
    if daily.empty:
        return pd.DatetimeIndex([], tz="UTC")
    today = pd.Timestamp(now or datetime.now(timezone.utc)).normalize()
    days = sessions(symbol, today - pd.Timedelta(days=2 * last + 7), today - pd.Timedelta(days=1))[-last:]
    have = daily.index.normalize()
    return days[(days >= have[0]) & ~days.isin(have)]


def fill(symbol: str, daily: pd.DataFrame, missing: pd.DatetimeIndex) -> pd.DataFrame:
    """`daily` plus the missing days the second source has. Raises SourceDown when it has none that can be used."""
    before = daily[daily.index < missing[0]]
    start = before.index[-min(SHARED_DAYS, len(before))].normalize()
    bars = _twelve_data(symbol, start)
    closes = daily["close"].set_axis(daily.index.normalize())
    shared = bars.index.intersection(closes.index)
    if shared.empty or ((bars["close"][shared] / closes[shared] - 1).abs() > SAME_PRICE).any():
        raise SourceDown(f"backup prices for {symbol} do not match the saved ones")
    new = bars[bars.index.isin(missing)]
    if new.empty:
        raise SourceDown(f"no backup prices for {symbol}")
    return pd.concat([daily, new]).sort_index()


def _twelve_data(symbol: str, start: pd.Timestamp) -> pd.DataFrame:
    r = httpx.get(
        "https://api.twelvedata.com/time_series",
        params={"symbol": symbol.replace("-", "."), "country": "United States", "interval": "1day",
                "start_date": start.date().isoformat(), "adjust": "splits"},
        headers={"Authorization": f"apikey {settings.twelve_data_api_key}"},  # not in the URL: URLs are logged
        timeout=10,
    )
    r.raise_for_status()
    answer = r.json()
    if answer.get("status") != "ok":  # e.g. wrong key or limit reached, sent with HTTP 200
        raise SourceDown(answer.get("message", "Twelve Data refused the request"))
    df = pd.DataFrame(answer["values"], columns=["datetime", *COLUMNS])
    index = pd.DatetimeIndex(pd.to_datetime(df.pop("datetime"), format="%Y-%m-%d", utc=True))
    return df.set_axis(index).astype(float).sort_index()
