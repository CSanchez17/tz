from datetime import date

from app.services import quality

TODAY = date(2026, 12, 22)


def facts(**changes) -> dict:
    """Two reported years and nine months of 2026. A value is (2024, 2025) or a list of raw rows."""
    values = {
        "NetIncomeLoss": [*years(80, 100), row("2025-01-01", "2025-09-30", 70), row("2026-01-01", "2026-09-30", 90)],
        "NetCashProvidedByUsedInOperatingActivities": years(90, 130), "Revenues": years(900, 1000),
        "CostOfRevenue": years(500, 540), "OperatingIncomeLoss": years(100, 150),
        "Assets": balances(1000, 1000), "AssetsCurrent": balances(300, 330), "LiabilitiesCurrent": balances(200, 200),
        "LongTermDebtNoncurrent": balances(210, 200), "StockholdersEquity": balances(500, 550),
        "WeightedAverageNumberOfDilutedSharesOutstanding": [*years(10, 10), row("2026-07-01", "2026-09-30", 20)],
    } | changes
    return {"facts": {"us-gaap": {k: {"units": {"USD": v}} for k, v in values.items() if v}}}


def row(start, end, val, filed="2026-02-01"):
    return {"start": start, "end": end, "val": val, "filed": filed} if start else {"end": end, "val": val, "filed": filed}


def years(before, last):
    return [row("2024-01-01", "2024-12-31", before), row("2025-01-01", "2025-12-31", last)]


def balances(before, last):
    return [row(None, "2024-12-31", before), row(None, "2025-12-31", last)]


def test_healthy_company():
    q = quality.measure(facts(), 60.0, TODAY)
    assert (q["passed"], q["known"], q["year_end"]) == (9, 9, "2025-12-31")
    assert q["return_on_capital_pct"] == 20.0  # 150 on 550 + 200
    assert q["debt_pct"] == 20.0
    assert q["price_to_profit"] == 10.0  # 60 x the 20 shares of today, over 100 + 90 - 70


def test_failed_and_missing_checks():
    q = quality.measure(facts(CostOfRevenue=None, NetCashProvidedByUsedInOperatingActivities=years(90, 50)), 60.0, TODAY)
    failed = [c["text"] for c in q["checks"] if not c["ok"]]
    assert q["known"] == 8 and failed == ["More cash came in than the profit it reported"]
    assert quality.measure(facts(NetIncomeLoss=years(80, -5)), 60.0, TODAY)["loss"]


def test_later_filing_replaces_the_number():
    q = quality.measure(facts(OperatingIncomeLoss=[*years(100, 150), row("2025-01-01", "2025-12-31", 75, "2026-08-01")]), 60.0, TODAY)
    assert q["return_on_capital_pct"] == 10.0


def test_banks_get_no_checks_and_old_filers_nothing():
    bank = quality.measure(facts(AssetsCurrent=None), 60.0, TODAY)
    assert bank["known"] == 0 and bank["return_on_capital_pct"] is None and bank["price_to_profit"] == 10.0
    assert quality.measure(facts(), 60.0, date(2028, 1, 1)) is None
    assert quality.measure({"facts": {}}, 60.0, TODAY) is None
