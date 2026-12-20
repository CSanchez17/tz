import threading
import time

from app.services import analysis


def test_requests_arriving_together_share_one_calculation(monkeypatch):
    calls = []

    def slow_row(symbol, asset_class):
        calls.append(symbol)
        time.sleep(0.2)
        return {"symbol": symbol, "error": None}

    monkeypatch.setattr(analysis, "_row", slow_row)
    analysis._cache.clear()
    wl = {"AAPL": "STOCK", "BTC/USD": "CRYPTO"}
    threads = [threading.Thread(target=analysis.overview, args=(wl,)) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(calls) == ["AAPL", "BTC/USD"]
    analysis._cache.clear()


def test_warm_up_fills_the_overview_and_survives_errors(monkeypatch):
    monkeypatch.setattr(analysis, "_row", lambda s, ac: {"symbol": s, "error": None})
    analysis._cache.clear()
    analysis.warm_up(lambda: {"AAPL": "STOCK"})
    assert "AAPL" in analysis._cache
    analysis.warm_up(lambda: 1 / 0)  # a failing watchlist read is logged, not raised
    analysis._cache.clear()
