from datetime import date, datetime, timedelta, timezone

import pytest

from app.core.brief import brief, next_event
from app.core.strategies import _classify, _scenarios
from app.services import events

TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 15, 30, tzinfo=timezone.utc)


def state(longs: int, stale: bool = False, today: list[str] | None = None) -> dict:
    action, headline, detail = _classify(longs, 4)
    buy = {"price": 110.0, "change": "+10.0%", "rule": "Trend"} if longs < 4 else None
    sell = {"price": 95.0, "change": "-5.0%", "rule": "Breakout"} if longs == 4 else None
    return {
        "verdict": {"action": action, "headline": headline, "detail": detail, "today": today or [], "next_buy": buy,
                    "next_sell": sell, "scenarios": _scenarios(action, longs, 4, buy, sell)},
        "stale": stale, "bar_ts": "2026-12-11T00:00:00+00:00", "long_count": longs, "ready_count": 4,
    }


def say(s: dict, **kw) -> str:
    return " ".join(brief("Apple", "STOCK", "USD", s, TODAY, **kw)["sentences"])


@pytest.mark.parametrize("longs,expected", [
    (4, "Apple: buy or hold. 4 of 4 rules are positive. The trend is up: holding, or buying with a stop, fits the rules. "
        "A daily close below 95.00, 5.0 percent lower, would be a sell signal, but the verdict would stay buy or hold."),
    (2, "Apple: hold. 2 of 4 rules are positive. Keep what you own, no new buy. "
        "A daily close above 110.00, 10.0 percent higher, would change it to buy or hold."),
    (1, "Apple: wait. 1 of 4 rules is positive. Don't buy yet. "
        "A daily close above 110.00, 10.0 percent higher, would change it to hold, not yet to buy."),
    (0, "Apple: stay out. 0 of 4 rules are positive. Don't buy until the rules turn. "
        "A daily close above 110.00, 10.0 percent higher, would change it to wait, not yet to buy."),
])
def test_wording_of_each_verdict(longs, expected):
    assert say(state(longs)) == expected


def test_saved_prices_give_no_action():
    text = say(state(4, stale=True), pnl_pct=5.0)
    assert text == ("Apple: the prices are saved ones from Friday, not current. The verdict then was buy or hold. "
                    "Don't buy or sell on it until the connection is back.")


def test_position_signals_and_sold_edition():
    text = say(state(1, today=["SELL: RSI2"]), pnl_pct=-3.21)
    assert "The last close gave a sell signal." in text
    assert text.endswith("You own it, down 3.2 percent. Don't add to it, and protect it with a stop.")
    sold = say(state(1), pnl_pct=-3.21, personal=False)
    assert sold.startswith("Apple: the rules say wait.") and "You own" not in sold


def test_events_are_picked_for_the_asset():
    fed = date(2027, 1, 27)
    now = datetime(2027, 1, 26, 12, tzinfo=timezone.utc)
    upcoming = events.calendar({}, now.date(), now.date() + timedelta(days=3))
    event = next_event(upcoming, "BTC/USD", "CRYPTO", now)
    assert event["kind"] == "fed"
    text = " ".join(brief("Bitcoin", "CRYPTO", "USD", state(4), now.date(), event)["sentences"])
    assert "Coming up tomorrow: the Fed rate decision. Wait with new buys until it has passed." in text
    assert next_event(upcoming, "BTC/USD", "CRYPTO", datetime(fed.year, 1, 27, 20, tzinfo=timezone.utc)) is None

    # Quad witching on 2026-12-18 is a US stock market event: not for crypto or Xetra funds.
    upcoming = events.calendar({}, TODAY, TODAY + timedelta(days=3))
    assert next_event(upcoming, "AAPL", "STOCK", NOW)["kind"] == "quad_witching"
    assert next_event(upcoming, "BTC/USD", "CRYPTO", NOW) is None
    assert next_event(upcoming, "EUNL.DE", "ETF", NOW) is None


def test_new_listing_and_no_history():
    s = state(4)
    s["verdict"] |= {"young": True, "action": "HOLD", "headline": "New listing: uptrend since the listing",
                     "scenarios": [], "next_buy": {"price": 120.0, "change": "+4.0%", "rule": "High"}}
    assert say(s) == ("Apple: hold. New listing: uptrend since the listing. Keep what you own, no new buy. "
                      "A daily close above 120.00, 4.0 percent higher, is the next level to watch.")
    s["verdict"] |= {"action": "N/A"}
    assert say(s) == "Apple: not enough price history yet, nothing to act on."
