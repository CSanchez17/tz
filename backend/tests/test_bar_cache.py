import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import session as db_session
from app.services import bar_store
from app.services import market_provider as mp
from app.services import source as src_calls

NOW = pd.Timestamp("2026-12-18 12:00", tz="UTC")


def bars(start: str, periods: int, close: float = 100.0) -> pd.DataFrame:
    idx = pd.date_range(start, periods=periods, freq="D", tz="UTC")
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e3}, index=idx)


class Source:
    """Stands in for yfinance/Kraken: knows a history and records what it was asked for."""

    def __init__(self, history: pd.DataFrame):
        self.history, self.calls = history, []

    def __call__(self, symbol, asset_class, timeframe, limit, since=None):
        self.calls.append(since)
        df = self.history
        return df[df.index >= since] if since is not None else df.tail(limit)


@pytest.fixture
def source(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'bars.db'}")
    db_session.migrate(engine)
    monkeypatch.setattr(db_session, "SessionLocal", sessionmaker(engine))
    monkeypatch.setattr(mp.settings, "data_mode", "live")
    monkeypatch.setattr(mp, "drop_open_bar", lambda df, tf, now=None: df[df.index + mp.TF_DELTA[tf] <= NOW])
    src = Source(bars("2025-01-01", 600))
    monkeypatch.setattr(mp, "_fetch_bars", src)
    monkeypatch.setattr(mp, "_estimate_missing_days", lambda symbol, asset_class, df, wait: df)  # its own tests cover it
    mp._cache.clear()
    src_calls.reset()
    yield src
    mp._cache.clear()
    src_calls.reset()


def test_first_read_stores_history_then_only_new_bars_are_fetched(source):
    assert len(mp.get_bars("NVDA", "STOCK", "1d", 300)) == 300
    assert len(mp.get_bars("NVDA", "STOCK", "1d", 10)) == 10
    assert source.calls == [None]  # one download serves every limit until the cache expires
    assert len(bar_store.load("NVDA", "1d")) == 600

    recheck = source.history.index[-mp.RECHECK["1d"]]
    source.history = pd.concat([source.history, bars("2026-08-24", 2, close=105.0)])
    mp._cache.clear()  # e.g. after a restart: the stored bars are read back from the database
    df = mp.get_bars("NVDA", "STOCK", "1d", 1000)
    assert source.calls == [None, recheck]  # asked only for the last days, not for the whole history
    assert len(df) == 602 and df["close"].iloc[-1] == 105.0
    assert bar_store.load("NVDA", "1d").equals(df)


def test_split_or_gap_fetches_the_whole_history_again(source):
    mp.get_bars("NVDA", "STOCK", "1d")
    source.history = bars("2025-01-01", 601, close=10.0)  # 10:1 split re-based every price
    mp._cache.clear()
    df = mp.get_bars("NVDA", "STOCK", "1d", 1000)
    assert source.calls[-2:] == [source.history.index[-1 - mp.RECHECK["1d"]], None]
    assert len(df) == 601 and (bar_store.load("NVDA", "1d")["close"] == 10.0).all()


def test_a_day_the_source_left_out_is_filled_in_later(source):
    complete = source.history
    late, dropped = complete.index[-2], complete.index[-4]
    source.history = complete.drop(late)
    assert late not in mp.get_bars("SPY", "ETF", "1d", 1000).index
    source.history = complete.drop(dropped)  # the late day has arrived; a stored one is missing now
    mp._cache.clear()
    df = mp.get_bars("SPY", "ETF", "1d", 1000)
    assert df.index.equals(complete.index)
    assert None not in source.calls[1:]  # without downloading the whole history again
    assert bar_store.load("SPY", "1d").equals(df)


def test_stored_bars_are_served_when_the_source_fails(source, monkeypatch):
    mp.get_bars("NVDA", "STOCK", "1d")
    mp._cache.clear()

    def down(*a, **k):
        raise ConnectionError("401 Invalid Crumb")

    monkeypatch.setattr(mp, "_fetch_bars", down)
    assert len(mp.get_bars("NVDA", "STOCK", "1d", 1000)) == 600
    with pytest.raises(ConnectionError):  # nothing stored for this one
        mp.get_bars("AAPL", "STOCK", "1d")


def test_one_crypto_client_serves_every_call(monkeypatch):
    import ccxt

    made = []
    monkeypatch.setattr(ccxt, "kraken", lambda cfg: made.append(cfg) or object())
    mp._exchange.cache_clear()
    assert mp._exchange("kraken") is mp._exchange("kraken")
    assert len(made) == 1  # the market list is loaded once per process, not per call
    mp._exchange.cache_clear()
