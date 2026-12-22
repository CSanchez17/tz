from datetime import date

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.core import model_portfolios as core
from app.db.models import Base, ModelPortfolioDay
from app.services import model_portfolios as service


def closes(**daily) -> pd.DataFrame:
    """Funds growing by a fixed share each day until 15 December 2026; all others stay flat."""
    days = pd.bdate_range(end="2026-12-15", periods=400)
    return pd.DataFrame({f: 100 * (1 + daily.get(f, 0.0)) ** np.arange(400) for f in core.FUNDS}, index=days)


def test_dual_momentum():
    pick = lambda **d: core._target("dual_momentum", closes(**d), pd.Timestamp("2026-12-15"))  # noqa: E731
    assert pick(SPY=0.001, VEA=0.0005) == {"SPY": 1.0}
    assert pick(SPY=0.001, VEA=0.002) == {"VEA": 1.0}
    assert pick(SPY=-0.001, VEA=0.002) == {"AGG": 1.0}


def test_hybrid():
    pick = lambda **d: core._target("hybrid", closes(**d), pd.Timestamp("2026-12-15"))  # noqa: E731
    up = {"TIP": 0.0001, "BIL": 0.0001}
    assert pick(**up, SPY=0.004, VEA=0.003, VWO=0.002, DBC=0.001, VNQ=-0.001) == {f: 0.25 for f in ("SPY", "VEA", "VWO", "DBC")}
    assert pick(**up, SPY=0.004, VEA=0.003, IWM=-0.001, VWO=-0.001, DBC=-0.001, VNQ=-0.001, IEF=-0.001, TLT=-0.001) == {"SPY": 0.25, "VEA": 0.25, "BIL": 0.5}
    assert pick(TIP=-0.0001, SPY=0.004, IEF=0.001) == {"IEF": 1.0}


def test_choice_uses_the_month_end_and_trades_at_the_next_close():
    c = closes(SPY=0.001)
    c.loc["2026-12-01":, "VEA"] = 500.0  # jumps in December: too late for this month's choice
    rows = core.advance("dual_momentum", c, date(2026, 11, 27))
    assert rows[0][0] == date(2026, 11, 30) and rows[-1][2] == {"SPY": 1.0}
    c.loc["2026-11-30":, "VEA"] = 500.0
    after = dict((d, w) for d, _, w in core.advance("dual_momentum", c, date(2026, 11, 26)))
    assert after[date(2026, 11, 30)] == {"SPY": 1.0} and after[date(2026, 12, 1)] == {"VEA": 1.0}


def test_fixed_mix_drifts_until_january():
    c = closes(SPY=0.01)
    c.index = pd.bdate_range(end="2027-01-08", periods=400)
    rows = {d: (v, w) for d, v, w in core.advance("permanent", c, date(2026, 11, 26))}
    assert rows[date(2026, 12, 31)][1]["SPY"] > 0.28 and rows[date(2027, 1, 1)][1]["SPY"] == 0.25
    value = [v for v, _ in rows.values()]
    assert value[0] == pytest.approx(10_000 * (1 - core.COST)) and value[-1] > value[0]


def test_going_on_gives_the_same_as_one_run():
    c = service.demo_closes(date(2026, 12, 15))
    for p in core.PORTFOLIOS:
        whole = core.advance(p, c, date(2026, 9, 15))
        first = core.advance(p, c[c.index <= "2026-11-10"], date(2026, 9, 15))
        assert core.advance(p, c, *first[-1])[-1][1] == pytest.approx(whole[-1][1])


@pytest.fixture
def sessions(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine)
    monkeypatch.setattr(service, "SessionLocal", maker)
    monkeypatch.setattr(settings, "data_mode", "live")
    monkeypatch.setattr(settings, "auth_mode", "off")
    monkeypatch.setattr(settings, "market_scan", True)
    return maker


def test_record_starts_today_and_goes_on(sessions, monkeypatch):
    c = service.demo_closes(date(2026, 12, 15))
    monkeypatch.setattr(service, "_closes", lambda: c)
    monkeypatch.setattr(service, "last_session", lambda: date(2026, 12, 10))
    assert service.run() is True and service.run() is False
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(ModelPortfolioDay)) == len(core.PORTFOLIOS)
    monkeypatch.setattr(service, "last_session", lambda: date(2026, 12, 15))
    assert service.run() is True
    with sessions() as db:
        out = service.overview(db)
    assert (out["start"], out["day"], len(out["portfolios"])) == ("2026-12-10", "2026-12-15", 5)
    monkeypatch.setattr(service, "last_session", lambda: date(2026, 12, 16))
    assert service.run() is False  # prices of that day are not there yet


def test_off_for_the_multi_user_edition(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "on")
    assert service.run() is False
