import pandas as pd

from app.services import market_provider as mp


def test_live_bars_are_cached_across_limits(monkeypatch):
    calls = []
    idx = pd.date_range("2025-01-01", periods=600, freq="D", tz="UTC")
    frame = pd.DataFrame({c: 1.0 for c in mp.COLUMNS}, index=idx)

    def fake_fetch(symbol, asset_class, timeframe, limit):
        calls.append((symbol, timeframe, limit))
        return frame

    monkeypatch.setattr(mp.settings, "data_mode", "live")
    monkeypatch.setattr(mp.settings, "alpaca_api_key", "")
    monkeypatch.setattr(mp, "_fetch_bars", fake_fetch)
    mp._cache.clear()
    assert len(mp.get_bars("NVDA", "STOCK", "1d", 300)) == 300
    assert len(mp.get_bars("NVDA", "STOCK", "1d", 10)) == 10
    assert len(calls) == 1  # yfinance-style source: one download serves every limit
    mp._cache.clear()
