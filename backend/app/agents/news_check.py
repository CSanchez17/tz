"""Rule-based news check: reads headlines for warning signs, good news and hype, and compares them with price and
volume. Works without any AI model or API key ("simulated" audit provider). Every result comes from a word list or a
number, so it is repeatable and explainable; it does not read the articles themselves.
"""

import math
import re

from app.config import settings
from app.schemas.narrative_audit import NarrativeAudit, RedFlag

# (tag shown to the user, severity, pattern). Severity HIGH can veto a trade together with other signs.
WARNINGS = [
    ("Dilution risk", "HIGH", r"\b(share|stock|equity|secondary|public|direct|atm)\s+offering|\bdilut\w*"),
    ("Going-concern risk", "HIGH", r"going concern|bankrupt\w*|chapter 11|delist\w*|insolven\w*"),
    ("Fraud or accounting risk", "HIGH", r"\bfraud\w*|restat\w*|accounting (irregularit|error)|auditor resign\w*"),
    ("Short-seller report", "HIGH", r"short[- ]seller|short report|hindenburg|muddy waters"),
    ("Regulator probe", "HIGH", r"\bsec (probe|investigation|charges|subpoena)|subpoena\w*|doj (probe|investigation)"),
    ("Lawsuit", "MEDIUM", r"lawsuit|class action|\bsued\b|\bsues\b"),
    ("Investigation", "MEDIUM", r"investigat\w*|\bprobe\b"),
    ("Weak results", "MEDIUM", r"\bmiss(es|ed)\b.*(estimate|expectation|forecast)|(cuts|lowers|slashes|withdraws) (its )?(guidance|outlook|forecast)"),
    ("Downgrade", "MEDIUM", r"\bdowngrade\w*"),
    ("Management exit", "MEDIUM", r"\b(ceo|cfo|chief executive|chief financial officer)\b.*\b(resign\w*|steps down|exit\w*|depart\w*|ousted)"),
]
GOOD = [
    ("Strong results", r"\b(beats?|tops?|surpass\w*)\b.*(estimate|expectation|forecast)|record (revenue|sales|profit)"),
    ("Raised outlook", r"(raises|lifts|boosts|ups) (its )?(guidance|outlook|forecast)"),
    ("Upgrade", r"\bupgrade\w*"),
    ("Buyback", r"buyback|share repurchase"),
]
HYPE = r"\bsoar\w*|skyrocket\w*|\bexplod\w*|to the moon|\bmeme\b|short squeeze|\b\d{2,}x\b|millionaire|get rich|next nvidia|once-in-a-generation|can't miss"


GENERIC = {"the", "ishares", "spdr", "invesco", "vanguard", "s&p", "core"}


def _names(symbol: str | None, name: str | None) -> list[str]:
    """Words that show a headline is about this company: the ticker and the first word of its name."""
    out = []
    if symbol:
        out.append(re.split(r"[./]", symbol.lstrip("^"))[0])
    if name and (first := name.split()[0]).lower() not in GENERIC and len(first) > 2:
        out.append(first)
    return [n for n in out if n]


def tag(headline: str, symbol: str | None = None, name: str | None = None) -> dict | None:
    """The first rule a headline matches: {"tag", "kind": warning|good|hype|other, "severity"}; None when nothing
    matches. With a symbol or name, a warning that names neither is about another company: kind "other", not counted
    (e.g. a supplier's bankruptcy in a headline listed under NVDA)."""
    h = headline.lower()
    names = _names(symbol, name)
    for label, severity, pattern in WARNINGS:
        if re.search(pattern, h):
            if names and not any(re.search(rf"\b{re.escape(n.lower())}\b", h) for n in names):
                return {"tag": f"{label} (other company)", "kind": "other", "severity": None}
            return {"tag": label, "kind": "warning", "severity": severity}
    for label, pattern in GOOD:
        if re.search(pattern, h):
            return {"tag": label, "kind": "good", "severity": None}
    if re.search(HYPE, h):
        return {"tag": "Hype", "kind": "hype", "severity": None}
    return None


def check(symbol: str, market: dict, news: list[dict], name: str | None = None) -> NarrativeAudit:
    """`market`: close, move_5_bars, rvol, atr14. `news`: items with headline (and url)."""
    tagged = [(n, t) for n in news if n.get("headline") and (t := tag(n["headline"], symbol, name))]
    warnings = [(n, t) for n, t in tagged if t["kind"] == "warning"]
    good = sum(t["kind"] == "good" for _, t in tagged)
    hype = sum(t["kind"] == "hype" for _, t in tagged)
    high = sum(t["severity"] == "HIGH" for _, t in warnings)

    move_atr = market["move_5_bars"] / market["atr14"] if market["atr14"] else 0.0
    rvol = market["rvol"]
    if move_atr > 2 and (rvol < 1 or (hype and rvol < 1.5)):
        divergence = "EUPHORIA_NO_VOLUME"  # price up on little volume (and loud headlines): possible distribution
    elif move_atr < -2 and rvol >= 2:
        divergence = "PANIC_AT_SUPPORT"
    elif move_atr > 3 and rvol >= 4:
        divergence = "SELL_THE_NEWS"
    else:
        divergence = "ALIGNED"

    risk = 2 + 3 * (divergence != "ALIGNED") + 3 * (divergence == "EUPHORIA_NO_VOLUME") + 2 * min(high, 2) \
        + (len(warnings) > high) + (hype >= 2)
    risk = min(risk, 10)
    verdict = "VETO_NARRATIVE_RISK" if risk >= settings.veto_manipulation_risk else ("CAUTION" if risk >= 5 else "RELIABLE")
    scored = good + len(warnings) + hype
    sentiment = (good - len(warnings)) / scored if scored else math.tanh(move_atr / 3)

    parts = [f"{len(news)} headlines: {len(warnings)} warning{'s' * (len(warnings) != 1)}"]
    if warnings:
        parts[0] += " (" + ", ".join(dict.fromkeys(t["tag"] for _, t in warnings)) + ")"
    parts.append(f"{good} good news, {hype} hype")
    summary = (f"Rule-based news check (no AI): {'; '.join(parts)}. Last 5 bars moved {move_atr:+.1f} ATR "
               f"on {rvol:.1f}x normal volume. Headlines only; read the articles before acting.")
    return NarrativeAudit(
        symbol=symbol,
        net_sentiment=round(max(-1.0, min(1.0, sentiment)), 2),
        manipulation_risk=max(risk, 1),
        price_narrative_divergence=divergence,
        red_flags=[RedFlag(claim=n["headline"], contradicting_fact=f"{t['tag']} (word match in the headline, not checked "
                           "against filings)", source_url=n.get("url") or "", severity=t["severity"])
                   for n, t in warnings],
        integrity_verdict=verdict,
        forensic_summary=summary,
    )
