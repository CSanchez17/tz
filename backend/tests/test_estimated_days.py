"""Daily bars built from hourly ones while no daily source has the day."""

import pandas as pd
import pytest

from app.services import analysis, bar_store
from app.services import backup_prices as bp
from app.services import market_provider as mp
from app.services.market_hours import session_hours
from test_backup_prices import DAYS, TODAY, frame
from test_bar_cache import source  # noqa: F401

ESTIMATE = mp._estimate_missing_days


def hours(symbol, days, close=100.0):
    index = [t for d in days for t in pd.date_range(*session_hours(symbol, d), freq="h", inclusive="left")]
    df = frame(pd.DatetimeIndex(index), close)
    df["close"] = [close + 0.01 * i for i in range(len(df))]
    return df


@pytest.fixture
def feed(source, monkeypatch):  # noqa: F811
    """The daily bars lack two days, the hourly bars have them."""
    data = {"1d": frame(DAYS).drop([DAYS[-1], DAYS[-3]]), "1h": hours("SPY", DAYS[-10:])}

    def fetch(symbol, asset_class, timeframe, limit, since=None):
        df = data[timeframe]
        return df[df.index >= since] if since is not None else df

    monkeypatch.setattr(mp, "_fetch_bars", fetch)
    monkeypatch.setattr(mp, "_estimate_missing_days", ESTIMATE)
    monkeypatch.setattr(bp, "missing_days", lambda s, d, n, f=bp.missing_days: f(s, d, n, TODAY))
    return data


def test_missing_days_are_estimated_marked_and_never_saved(feed):
    df = mp.get_bars("SPY", "ETF", "1d", 1000)
    assert list(df.index) == list(DAYS)
    assert mp.estimated("SPY", df) == [DAYS[-3], DAYS[-1]]
    last = feed["1h"][feed["1h"].index >= DAYS[-1]]
    assert df.loc[DAYS[-1]].tolist() == [100.0, 101.0, 99.0, last["close"].iloc[-1], 7000.0]
    assert analysis.strategy_states("SPY", "ETF")["estimated_days"] == [d.date().isoformat() for d in (DAYS[-3], DAYS[-1])]
    assert DAYS[-1] not in bar_store.load("SPY", "1d").index

    feed["1d"] = frame(DAYS)  # the real bars arrive
    mp._cache.clear()
    df = mp.get_bars("SPY", "ETF", "1d", 1000)
    assert mp.estimated("SPY", df) == [] and df["close"].iloc[-1] == 100.0


def test_an_old_gap_before_the_hourly_history_does_not_stop_the_estimate(feed):
    feed["1d"] = feed["1d"].drop(DAYS[5])
    assert mp.estimated("SPY", mp.get_bars("SPY", "ETF", "1d", 1000)) == [DAYS[-3], DAYS[-1]]


def test_the_advice_names_only_days_that_can_still_arrive(feed):
    feed["1d"] = frame(DAYS).drop([DAYS[-20], DAYS[-1]])
    feed["1h"] = hours("SPY", DAYS[-30:])
    assert mp.estimated("SPY", mp.get_bars("SPY", "ETF", "1d", 1000)) == [DAYS[-20], DAYS[-1]]
    assert analysis.strategy_states("SPY", "ETF")["estimated_days"] == [DAYS[-1].date().isoformat()]


def test_no_estimate_from_incomplete_hours_or_other_prices(feed):
    feed["1h"] = feed["1h"].drop(feed["1h"].index[-1])  # the last hour before the close is missing
    df = mp.get_bars("SPY", "ETF", "1d", 1000)
    assert mp.estimated("SPY", df) == [DAYS[-3]]
    feed["1h"] = hours("SPY", DAYS[-10:], 50.0)  # not adjusted for a split
    mp._cache.clear()
    bar_store.save("SPY", "1h", feed["1h"], replace_all=True)
    assert mp.estimated("SPY", mp.get_bars("SPY", "ETF", "1d", 1000)) == []
