import pandas as pd
import pytest

from app.services import economy


def bls(values: list[str]) -> dict:
    """The answer of the BLS, newest month first, ending in November 2026."""
    months = pd.period_range(end="2026-11", periods=len(values), freq="M")
    return {"Results": {"series": [{"data": [{"year": str(m.year), "period": f"M{m.month:02d}", "value": v}
                                             for m, v in zip(months, values, strict=True)][::-1]}]}}


# January 2025 to November 2026 as published; October 2025 had no survey.
REAL = "4.0 4.2 4.2 4.2 4.3 4.1 4.3 4.3 4.4 - 4.5 4.4 4.3 4.4 4.3 4.3 4.3 4.2 4.1 4.1 4.2 4.1 4.0".split()


def test_real_unemployment_shows_no_recession():
    rate = economy.parse_unemployment(bls(REAL))
    assert rate.index[-1] == pd.Period("2026-11") and rate.isna().sum() == 1
    assert economy.sahm(rate) == pytest.approx(-0.03, abs=0.02)  # St. Louis Fed: -0.03


@pytest.mark.parametrize(("last", "state", "label"), [("4.4 4.5 4.6", "no", "Not yet"), ("4.5 4.7 4.9", "yes", "Visible")])
def test_rising_unemployment(monkeypatch, last, state, label):
    monkeypatch.setattr(economy, "unemployment", lambda: economy.parse_unemployment(bls(["4.1"] * 20 + last.split())))
    out = economy._recession()
    assert (out["state"], out["label"]) == (state, label)


def test_fed_direction_and_last_change(monkeypatch):
    days = pd.bdate_range(end="2026-12-23", periods=250)
    rows = [{"effectiveDate": f"{d:%Y-%m-%d}", "targetRateTo": 3.75 if d < pd.Timestamp("2026-09-17") else
             4.0 if d < pd.Timestamp("2026-12-10") else 4.25} for d in days][::-1]
    monkeypatch.setattr(economy, "fed_target", lambda: economy.parse_fed({"refRates": rows}))
    out = economy._fed()
    assert out["state"] == "raising"
    assert "4.25%, against 3.75% six months ago. Last change: 10 Dec 2026" in out["text"]
    monkeypatch.setattr(economy, "fed_target", lambda: pd.Series(4.0, index=days))
    assert economy._fed()["state"] == "steady"


def test_warning_stays_for_a_year(monkeypatch):
    days = pd.bdate_range(end="2026-12-23", periods=280)
    gap = pd.Series(0.5, index=days)
    monkeypatch.setattr(economy, "curve", lambda: gap)
    assert economy._warning()["state"] == "no"
    gap.iloc[60:100] = -0.5
    out = economy._warning()
    assert out["state"] == "yes" and "0.5 points above" in out["text"]


def test_a_missing_source_leaves_the_others(monkeypatch):
    def down():
        raise ConnectionError

    monkeypatch.setattr(economy, "unemployment", down)
    monkeypatch.setattr(economy, "curve", lambda: economy._demo("curve"))
    monkeypatch.setattr(economy, "fed_target", lambda: economy._demo("fed"))
    out = economy.background()
    assert [p["state"] for p in out["parts"]] == [None, "no", "raising"]
    assert out["summary"] == "No data on a US recession; the Fed is raising rates, so a W may take longer."
