import pandas as pd
from test_bar_cache import bars, source  # noqa: F401  (fixture)

from app.services import market_provider as mp
from app.services import source as src_calls


class Feed:
    """Daily bars for 1d; for 1w the closed weeks, or nothing for a new listing."""

    def __init__(self, daily: pd.DataFrame, weekly: pd.DataFrame):
        self.frames, self.calls = {"1h": daily, "1d": daily, "1w": weekly}, []

    def __call__(self, symbol, asset_class, timeframe, limit, since=None):
        self.calls.append((timeframe, since))
        df = self.frames[timeframe]
        return df[df.index >= since] if since is not None else df.tail(limit)


def weeks(start: str, periods: int) -> pd.DataFrame:
    df = bars(start, periods)
    df.index = pd.date_range(start, periods=periods, freq="7D", tz="UTC")
    return df


def test_all_history_is_weekly_and_ends_at_the_last_daily_close(source, monkeypatch):  # noqa: F811
    daily = bars("2026-01-01", 351)  # up to Thu 2026-12-17
    daily.iloc[-1, daily.columns.get_loc("close")] = 100.7
    feed = Feed(daily, weeks("2006-12-11", 1044))  # Mondays, the last closed week opened on 2026-12-07
    monkeypatch.setattr(mp, "_fetch_bars", feed)
    df = mp.all_history("NVDA", "STOCK", 5000)
    assert len(df) == 1045 and df.index.is_monotonic_increasing
    assert df.index[-1] == pd.Timestamp("2026-12-14", tz="UTC")  # the running week, from 4 daily bars
    assert df["close"].iloc[-1] == 100.7 and df["volume"].iloc[-1] == 4e3
    mp.all_history("NVDA", "STOCK", 5000)
    assert feed.calls.count(("1w", None)) == 1  # kept, not downloaded again


def test_refreshing_the_watchlist_never_downloads_the_weekly_history(source, monkeypatch):  # noqa: F811
    feed = Feed(bars("2026-01-01", 351), weeks("2006-12-11", 1044))
    monkeypatch.setattr(mp, "_fetch_bars", feed)
    assert mp.refresh({"NVDA": "STOCK"}) == {"NVDA"}
    assert {tf for tf, _ in feed.calls} == {"1h", "1d"}


def test_a_listing_without_a_closed_week_is_built_from_its_days(source, monkeypatch):  # noqa: F811
    src_calls.reset()
    monkeypatch.setattr(mp, "_fetch_bars", Feed(bars("2026-12-15", 3), bars("2026-12-15", 0)))
    df = mp.all_history("ANT", "STOCK", 5000)
    assert len(df) == 1 and df["volume"].iloc[0] == 3e3
