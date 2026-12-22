from app.services.positions import advice

VERDICT = {"next_sell": {"price": 95.0, "change": "-5.0%"}, "next_buy": {"price": 110.0, "change": "+10.0%"}}


def test_advice_follows_the_verdict():
    assert advice("HOLD", VERDICT, "USD") == "Keep it. Sell if a day closes below 95.00 (-5.0%)."
    assert "Consider selling" in advice("STAY OUT", VERDICT, "EUR") and "110.00 EUR" in advice("STAY OUT", VERDICT, "EUR")
    assert advice("WAIT", VERDICT, "USD").startswith("Don't add, but keep what you own. Sell if a day closes below 95.00")
    assert advice("N/A", {}, "USD").startswith("Not enough")


def test_sell_level_only_when_the_verdict_becomes_stay_out():
    def verdict(after: str) -> dict:
        return VERDICT | {"scenarios": [{"case": "below", "action_after": after}]}

    assert "closes below 95.00" in advice("WAIT", verdict("STAY OUT"), "USD")
    for action, after in (("HOLD", "WAIT"), ("BUY / HOLD", "HOLD")):
        text = advice(action, verdict(after), "USD")
        assert "95.00" not in text and "Sell only at STAY OUT" in text


def test_personal_advice_can_be_switched_off(monkeypatch):
    from app.db.models import Position
    from app.services import positions

    verdict = {"action": "HOLD"} | VERDICT
    monkeypatch.setattr(positions.analysis, "overview", lambda held: [{"symbol": "AAPL", "verdict": verdict, "close": 100.0}])
    monkeypatch.setattr(positions, "quotes", lambda held: {"AAPL": {"last": 100.0}})
    monkeypatch.setattr(positions, "position_plan", lambda *a: {"action": "HOLD"})
    monkeypatch.setattr(positions, "allocation", lambda *a: {"rows": []})
    rows = [Position(id=1, symbol="AAPL", quantity=2, entry_price=90.0)]

    on = positions.enrich(rows, {"AAPL": "STOCK"})
    assert on["personal_advice"] and on["positions"][0]["advice"].startswith("Keep it")
    assert on["allocation"] == {"rows": []}

    monkeypatch.setattr(positions.settings, "personal_advice", False)
    off = positions.enrich(rows, {"AAPL": "STOCK"})
    row = off["positions"][0]
    assert off["personal_advice"] is False
    assert (row["action"], row["advice"], row["stop"], row["plan"]) == (None, "", None, None)
    assert off["allocation"] is None  # it says how much to sell or buy
    assert row["pnl"] == 20.0  # numbers the user typed in stay


def test_same_money_in_an_index_fund(monkeypatch):
    import pandas as pd

    from app.services import positions

    days = pd.date_range("2026-11-02", periods=5, freq="D", tz="UTC")
    monkeypatch.setattr(positions, "get_bars", lambda *a: pd.DataFrame({"close": [100.0, 105, 110, 115, 118]}, index=days))
    monkeypatch.setattr(positions, "quotes", lambda held: {"SPY": {"last": 120.0}})
    monkeypatch.setattr(positions.settings, "base_currency", "EUR")
    rates = pd.Series([1.0, 1.0, 1.0, 1.0, 1.25], index=days)  # USD per EUR
    monkeypatch.setattr(positions.fx, "eurusd", lambda: rates)

    def row(day, cost, value, currency="USD"):
        return {"opened_at": day, "cost": cost, "value": value, "currency": currency}

    out = positions.compare_with_index([
        row("2026-11-02", 1000.0, 1500.0), row("2026-11-02", 1000.0, 1000.0, "EUR"),
        row(None, 5.0, 5.0), row("2020-01-01", 5.0, 5.0), row("2026-11-20", 5.0, 5.0), row("2026-11-02", 5.0, None),
    ])
    assert out["invested"] == 2000.0 and out["value"] == 1500 / 1.25 + 1000
    assert out["index_value"] == 2 * 1200 / 1.25 and out["difference"] == 280.0
    assert (out["pct"], out["index_pct"], out["left_out"]) == (10.0, -4.0, 4)
    assert positions.compare_with_index([row(None, 5.0, 5.0)]) is None
