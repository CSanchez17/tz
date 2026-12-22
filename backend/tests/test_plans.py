from app import plans

WL = {"AAPL": "STOCK", "BTC/USD": "CRYPTO", "SPY": "ETF", "MSFT": "STOCK", "QQQ": "ETF"}


def test_free_covers_the_first_three_non_crypto_symbols():
    assert plans.active(WL, "free") == {"AAPL", "SPY", "MSFT"}
    assert plans.active(WL, "premium") == set(WL)


def test_adding_beyond_the_limit_or_crypto_is_refused_with_the_reason():
    three = {"AAPL": "STOCK", "SPY": "ETF", "MSFT": "STOCK"}
    assert "allows 3 symbols" in plans.check_add(three, "STOCK", "free")
    assert "Premium" in plans.check_add({}, "CRYPTO", "pro")
    assert plans.check_add(three, "STOCK", "pro") is None
    assert plans.check_add(three, "CRYPTO", "premium") is None


def test_unknown_plan_falls_back_to_free():
    assert plans.limits("gold") == plans.PLANS["free"]
