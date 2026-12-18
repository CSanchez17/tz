from app.services.positions import advice

VERDICT = {"next_sell": {"price": 95.0, "change": "-5.0%"}, "next_buy": {"price": 110.0, "change": "+10.0%"}}


def test_advice_follows_the_verdict():
    assert advice("HOLD", VERDICT, "USD") == "Keep it. Sell if a day closes below 95.00 (-5.0%)."
    assert "Consider selling" in advice("STAY OUT", VERDICT, "EUR") and "110.00 EUR" in advice("STAY OUT", VERDICT, "EUR")
    assert advice("WAIT", VERDICT, "USD").startswith("Don't add")
    assert advice("N/A", {}, "USD").startswith("Not enough")
