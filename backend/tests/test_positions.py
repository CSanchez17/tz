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
