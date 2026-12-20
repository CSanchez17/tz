import pandas as pd
from fastapi.testclient import TestClient

from app import main


def test_checks_say_no_data_instead_of_crashing(monkeypatch):
    monkeypatch.setattr(main.wl_service, "current", lambda: {"AAPL": "STOCK"})
    monkeypatch.setattr(main, "get_bars", lambda *a, **k: pd.DataFrame())
    res = TestClient(main.app).get("/api/checks?symbol=AAPL")  # no `with`: startup (DB, scheduler) is not needed
    assert res.status_code == 503
    assert res.json()["detail"].startswith("No price data right now")
