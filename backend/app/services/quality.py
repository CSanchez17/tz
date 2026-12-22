"""How healthy a US company is, from the numbers it files with the SEC. Background only, never part of the advice."""

import logging
import time
from datetime import date, datetime, timedelta, timezone

from app.config import settings
from app.services import sec_collector, source
from app.services.market_provider import get_bars

log = logging.getLogger(__name__)
TTL = 24 * 3600.0
MAX_AGE = 550  # days since the end of the last reported year; older means the company stopped reporting
MIN_CHECKS = 5
_cache: dict[str, tuple[float, dict | None]] = {}

INCOME = ("NetIncomeLoss", "ProfitLoss")
CASH_FLOW = ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")
REVENUE = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")
COST = ("CostOfRevenue", "CostOfGoodsAndServicesSold")
DEBT = ("LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations")
PRETAX = ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments")
SHARES = ("WeightedAverageNumberOfDilutedSharesOutstanding",)
Fact = tuple[date | None, date, float]  # start (None for a balance), end, value


def _facts(data: dict, concept: str) -> list[Fact]:
    """Reported values of one item, the latest filing of each period, oldest first."""
    units = data.get("facts", {}).get("us-gaap", {}).get(concept, {}).get("units", {})
    rows = units.get("USD") or units.get("shares") or []
    periods: dict[tuple, dict] = {}
    for r in rows:
        key = (r["end"], r.get("start"))
        if key not in periods or r["filed"] >= periods[key]["filed"]:
            periods[key] = r
    day = date.fromisoformat
    return sorted(((day(r["start"]) if r.get("start") else None, day(r["end"]), float(r["val"])) for r in periods.values()),
                  key=lambda f: f[1])


def _is_year(f: Fact) -> bool:
    return f[0] is not None and 340 <= (f[1] - f[0]).days <= 380


def _near(a: date | None, b: date) -> bool:
    return a is not None and abs((a - b).days) <= 10


def measure(data: dict, price: float, today: date) -> dict | None:
    """The numbers of the last reported year and up to nine checks (Piotroski score). None when too little is reported."""
    ends = [f[1] for c in INCOME[:1] for f in _facts(data, c) if _is_year(f)]
    if not ends or (today - ends[-1]).days > MAX_AGE:
        return None
    end, before = ends[-1], ends[-1] - timedelta(days=365)

    def pair(*concepts: str) -> tuple[float | None, float | None]:
        """Value of the last year and of the year before, both from the first item that is reported for the last year."""
        for c in concepts:
            facts = [f for f in _facts(data, c) if f[0] is None or _is_year(f)]
            now = next((f[2] for f in reversed(facts) if _near(f[1], end)), None)
            if now is not None:
                return now, next((f[2] for f in reversed(facts) if _near(f[1], before)), None)
        return None, None

    income, cash, assets, revenue, debt = pair(*INCOME), pair(*CASH_FLOW), pair("Assets"), pair(*REVENUE), pair(*DEBT)
    current, short, shares, equity = pair("AssetsCurrent"), pair("LiabilitiesCurrent"), pair(*SHARES), pair("StockholdersEquity")
    gross = pair("GrossProfit")
    if gross[0] is None:
        gross = tuple(r - c if r is not None and c is not None else None for r, c in zip(revenue, pair(*COST)))

    def share(a: tuple, b: tuple) -> tuple:
        return tuple(x / y if x is not None and y else None for x, y in zip(a, b))

    def test(ok, *values) -> bool | None:
        return None if any(v is None for v in values) else bool(ok(*values))

    profit, owed, cover, margin, sales = share(income, assets), share(debt, assets), share(current, short), share(gross, revenue), share(revenue, assets)
    checks = [
        ("It made a profit", test(lambda a: a > 0, income[0])),
        ("Its business brought in cash", test(lambda a: a > 0, cash[0])),
        ("More profit from what it owns than a year before", test(lambda a, b: a > b, *profit)),
        ("More cash came in than the profit it reported", test(lambda a, b: a > b, cash[0], income[0])),
        ("No more long-term debt, measured against its size", test(lambda a, b: a <= b, *owed)),
        ("Better able to pay the bills of the next 12 months", test(lambda a, b: a > b, *cover)),
        ("No new shares worth mentioning", test(lambda a, b: a <= b * 1.01, *shares)),
        ("It keeps more of each sale", test(lambda a, b: a > b, *margin)),
        ("More sales from what it owns", test(lambda a, b: a > b, *sales)),
    ]
    # Banks and insurers report no current assets. The checks and the return on capital are not made for them.
    bank_like = current[0] is None
    known = [] if bank_like else [{"text": t, "ok": ok} for t, ok in checks if ok is not None]
    if not bank_like and len(known) < MIN_CHECKS:
        return None

    on_capital = None
    if not bank_like and equity[0] is not None:
        operating = pair("OperatingIncomeLoss")[0]
        if operating is None and (pretax := pair(*PRETAX)[0]) is not None:
            operating = pretax + (pair("InterestExpense")[0] or 0.0)
        capital = equity[0] + (debt[0] or 0.0)
        if operating is not None and equity[0] > 0:
            on_capital = round(operating / capital * 100, 1)
    earned = _last_four_quarters(data, end)
    count = _facts(data, SHARES[0])
    pe = price * min((f for f in count if f[1] == count[-1][1]), key=lambda f: f[1] - f[0])[2] / earned if count and earned else None
    return {
        "year_end": end.isoformat(),
        "passed": sum(c["ok"] for c in known), "known": len(known), "checks": known,
        "return_on_capital_pct": on_capital,
        "debt_pct": round(owed[0] * 100, 1) if owed[0] is not None and not bank_like else None,
        "loss": earned is not None and earned <= 0,
        # below 1: the share count belongs to another share class than the price
        "price_to_profit": round(pe, 1) if pe is not None and pe >= 1 else None,
    }


def _last_four_quarters(data: dict, year_end: date) -> float | None:
    """Net income of the last twelve months: the last year, plus this year so far, minus the same months a year ago."""
    facts = [f for f in _facts(data, INCOME[0]) if f[0] is not None]
    year = next(f[2] for f in reversed(facts) if _is_year(f) and f[1] == year_end)
    so_far = [f for f in facts if f[1] > year_end and _near(f[0], year_end + timedelta(days=1))]
    if not so_far:
        return year
    start, end, value = so_far[-1]
    ago = next((f[2] for f in facts if _near(f[0], start - timedelta(days=365)) and _near(f[1], end - timedelta(days=365))), None)
    return year + value - ago if ago is not None else None


DEMO = {
    "year_end": "2025-12-31", "passed": 7, "known": 9, "return_on_capital_pct": 18.4, "debt_pct": 12.5, "loss": False,
    "price_to_profit": 24.3,
    "checks": [{"text": t, "ok": ok} for t, ok in (
        ("It made a profit", True), ("Its business brought in cash", True),
        ("More profit from what it owns than a year before", True), ("More cash came in than the profit it reported", True),
        ("No more long-term debt, measured against its size", False), ("Better able to pay the bills of the next 12 months", True),
        ("No new shares worth mentioning", True), ("It keeps more of each sale", False), ("More sales from what it owns", True))],
}


def check(symbol: str) -> dict | None:
    """None for companies that do not file yearly numbers with the SEC."""
    if settings.data_mode == "demo":
        return DEMO if symbol == "DEMO" else None
    hit = _cache.get(symbol)
    if hit and time.monotonic() - hit[0] < TTL:
        return hit[1]

    def fetch() -> dict | None:
        data = sec_collector.company_facts(symbol)
        out = None
        if data:
            price = float(get_bars(symbol, "STOCK", "1d", 10)["close"].iloc[-1])
            out = measure(data, price, datetime.now(timezone.utc).date())
        _cache[symbol] = (time.monotonic(), out)
        return out

    try:
        return source.call("sec", ("facts", symbol), fetch, source.FIRST_WAIT)
    except source.SourceDown as e:
        log.warning("company numbers failed for %s: %s", symbol, e.__cause__ or e)
        return hit[1] if hit else None
