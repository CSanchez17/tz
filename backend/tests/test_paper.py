from app.core.paper import record


def alert(action: str, price: float, day: str, strategy: str = "trend_sma200") -> dict:
    return {"strategy": strategy, "symbol": "AAPL", "action": action, "price": price, "bar_ts": day}


def test_pairs_buy_and_sell_and_marks_open_trades():
    alerts = [
        alert("SELL", 90, "2026-01-02"),  # nothing open: ignored
        alert("BUY", 100, "2026-01-05"),
        alert("BUY", 105, "2026-01-06"),  # already open: ignored
        alert("SELL", 110, "2026-02-01"),
        alert("BUY", 120, "2026-03-01"),
        alert("SELL", 108, "2026-03-20"),
        alert("BUY", 50, "2026-04-01", "rsi2_meanrev"),
    ]
    r = record(alerts, {"AAPL": 55.0}, {"trend_sma200": "Trend filter"})
    first, second, still_open = r["trades"][2], r["trades"][1], r["trades"][0]
    assert (first["entry_price"], first["exit_price"]) == (100, 110) and 9.9 < first["return_pct"] < 10
    assert second["return_pct"] < -10 and not second["open"]
    assert still_open["open"] and 9.9 < still_open["return_pct"] < 10
    trend = r["summary"][0]
    assert trend["strategy_name"] == "Trend filter"
    assert (trend["closed"], trend["open"], trend["win_rate"]) == (2, 0, 0.5)
    assert r["summary"][1] == {"strategy": "rsi2_meanrev", "strategy_name": "rsi2_meanrev", "closed": 0, "open": 1,
                               "win_rate": None, "avg_return_pct": None, "total_return_pct": 0}
