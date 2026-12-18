from datetime import datetime, timezone

from app.core.indicators import add_features
from app.core.playbook import EventContext, build_signal, checklist
from app.services.market_provider import demo_bars

NOW = datetime(2026, 12, 15, 15, 30, tzinfo=timezone.utc)


def frames(symbol):
    return add_features(demo_bars(symbol, "1d", 300, NOW)), add_features(demo_bars(symbol, "1h", 300, NOW))


def test_long_setup_passes_every_gate():
    daily, intraday = frames("DEMO")
    assert build_signal("DEMO", "STOCK", daily, intraday).signal is not None
    assert all(c["ok"] for c in checklist("STOCK", daily, intraday, EventContext()))


def test_checklist_names_the_gate_that_blocks():
    daily, intraday = frames("CHOP")
    assert build_signal("CHOP", "ETF", daily, intraday).status == "NO_TRADE"
    failed = [c["rule"] for c in checklist("ETF", daily, intraday, EventContext()) if not c["ok"]]
    assert failed, "a NO_TRADE bar must show at least one failed gate"

    daily, intraday = frames("DEMOCOIN/USD")
    failed = [c["rule"] for c in checklist("CRYPTO", daily, intraday, EventContext()) if not c["ok"]]
    assert "Long-only (crypto spot)" in failed


def test_index_and_short_history_never_produce_a_ticket():
    daily, intraday = frames("DEMO")  # a setup that passes every gate as a stock
    assert build_signal("DEMO", "INDEX", daily, intraday).signal is None
    short = build_signal("DEMO", "STOCK", daily.tail(20), intraday)
    assert short.signal is None and "only 20 daily bars" in short.reasons[0]
