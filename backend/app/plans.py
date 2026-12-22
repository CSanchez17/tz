"""What each subscription plan allows (docs/MONETIZATION.md §4, docs/USER_MANAGEMENT.md §5).

Limits apply only with AUTH_MODE=on; the single-user install has none. Checked on the server, never only in the UI.
"""

from dataclasses import asdict, dataclass

from app.config import AssetClass


@dataclass(frozen=True)
class Limits:
    label: str
    symbols: int  # watchlist size
    crypto: bool  # crypto pairs allowed


PLANS: dict[str, Limits] = {
    "free": Limits("Free", 3, False),
    "pro": Limits("Pro", 30, False),
    "premium": Limits("Premium", 100, True),
}
PLAN_NAMES = tuple(PLANS)


def limits(plan: str) -> Limits:
    return PLANS.get(plan, PLANS["free"])


def as_dict(plan: str) -> dict:
    return {"plan": plan} | asdict(limits(plan))


def allowed(asset_class: str, plan: str) -> bool:
    return asset_class != "CRYPTO" or limits(plan).crypto


def active(watchlist: dict[str, AssetClass], plan: str) -> set[str]:
    """Symbols the plan covers, in list order. The rest stay on the list but are paused (not scanned) until the
    user upgrades or removes some, e.g. after a downgrade."""
    lim = limits(plan)
    ok = [s for s, ac in watchlist.items() if allowed(ac, plan)]
    return set(ok[: lim.symbols])


def check_add(watchlist: dict[str, AssetClass], asset_class: str, plan: str) -> str | None:
    """Why this plan cannot add one more symbol of this class, or None."""
    lim = limits(plan)
    if not allowed(asset_class, plan):
        return f"Crypto needs the Premium plan. Your plan: {lim.label}."
    if len(watchlist) >= lim.symbols:
        more = {"free": " Upgrade to Pro for 30.", "pro": " Upgrade to Premium for 100."}.get(plan, "")
        return f"Your {lim.label} plan allows {lim.symbols} symbols.{more} Or remove one first."
    return None
