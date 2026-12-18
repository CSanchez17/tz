import pandas as pd
import pytest

from app.services import fx


def test_factors_use_each_days_rate(monkeypatch):
    rates = pd.Series([1.10, 1.20], index=pd.to_datetime(["2026-01-01", "2026-01-02"], utc=True))
    monkeypatch.setattr(fx, "eurusd", lambda: rates)
    bars = pd.to_datetime(["2025-12-31", "2026-01-01 15:00", "2026-01-03"], utc=True, format="mixed")
    assert fx.factors(bars, "EUR", "USD").round(4).tolist() == [1.10, 1.10, 1.20]
    assert fx.factors(bars, "USD", "EUR").round(4).tolist() == [round(1 / 1.1, 4), round(1 / 1.1, 4), round(1 / 1.2, 4)]
    assert fx.factors(bars, "USD", "USD").tolist() == [1.0, 1.0, 1.0]
    with pytest.raises(ValueError):
        fx.factors(bars, "USD", "GBP")
