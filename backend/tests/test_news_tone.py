from datetime import datetime, timedelta, timezone

import pytest

from app.agents.news_tone import own, signal, tone

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


@pytest.mark.parametrize(("headline", "names", "mark"), [
    ("Nvidia falls 4% as AMD wins a big contract", ["Nvidia"], "bad"),  # one headline, two companies
    ("Nvidia falls 4% as AMD wins a big contract", ["AMD"], "good"),
    ("BMO Adjusts Price Target on PayPal Holdings to $56 From $59", ["PayPal"], "bad"),
    ("Evercore Adjusts Moderna Price Target to $100 From $80", ["Moderna"], "good"),
    ("Salesforce Downgraded at KeyBanc", ["Salesforce"], "bad"),
    ("Ford Sued Over 2 Deaths Linked to Leak", ["Ford"], "bad"),
    ("Apple beats estimates and raises guidance", ["Apple"], "good"),
    ("Merck and Moderna Receive U.S. FDA Priority Review for Therapy", ["Moderna"], "good"),
    ("Dow, S&P 500, Nasdaq slip ahead of inflation data", ["S&P 500"], "bad"),
    ("BlackRock investors pour $101 million into Ethereum as its Bitcoin ETF loses $119 million", ["Ethereum"], "good"),
    ("BlackRock investors pour $101 million into Ethereum as its Bitcoin ETF loses $119 million", ["Bitcoin"], "bad"),
    ("Dow ends flat, Nasdaq sharply lower as chip stocks fall", ["Nasdaq"], "bad"),
    ("Can Caterpillar Stock Jump 50% From Here?", ["Caterpillar"], "neutral"),  # question
    ("Airbnb vs. Target: which stock rises faster", ["Airbnb"], "neutral"),  # comparison
    ("Bitcoin advances after inflation data", ["Bitcoin"], "good"),
    ("Bitcoin faces selling pressure", ["Bitcoin"], "bad"),
    ("Tesla could soar in 2027", ["Tesla"], "neutral"),  # forecast
    ("Nike Just Dropped NBA Star Kevin Durant", ["Nike"], "neutral"),  # not the price
    ("Strategy opposes a mandatory upgrade for Bitcoin", ["Strategy"], "neutral"),
    ("Microsoft sues a former supplier", ["Microsoft"], "neutral"),  # it acts, it is not hit
])
def test_mark_is_about_the_named_asset(headline, names, mark):
    assert tone(headline, names)["mark"] == mark


def test_a_ticker_is_not_an_ordinary_word():
    assert tone("Stocks now fall sharply", [], "NOW")["mark"] == "neutral"
    assert tone("NOW falls 5% after results", [], "NOW")["mark"] == "bad"


def test_a_fall_after_export_rules_is_an_event():
    t = tone("Nvidia, other chip stocks slide after Congress passes export-control legislation", ["Nvidia"])
    assert (t["mark"], t["event"]) == ("bad", True)


def news(headline, hours):
    return {"headline": headline, "url": None, "source": "X", "datetime": (NOW - timedelta(hours=hours)).isoformat(),
            "tone": tone(headline, ["Acme"])}


def test_signal_counts_recent_events_only():
    good, bad = news("Acme wins $5 million contract", 5), news("Acme sued by investors", 8)
    assert signal([good], NOW)["signal"] == "GOOD"
    assert signal([bad], NOW)["signal"] == "BAD"
    assert signal([good, bad], NOW)["signal"] == "MIXED"
    assert signal([news("Acme falls 5% on Monday", 2), news("Acme sued by investors", 100)], NOW)["signal"] == "NONE"


def test_signal_names_each_reason_once():
    s = signal([news("Acme sued by investors", 1), news("Acme sued by shareholders", 2), news("Acme recalls cars", 3)], NOW)
    assert s["bad"] == 3
    assert [n["headline"] for n in s["headlines"]] == ["Acme sued by investors", "Acme recalls cars"]


def test_marks_set_by_hand_count_and_are_all_named():
    a, b = (news(h, 1) | {"tone": own("good")} for h in ("Acme opens a shop", "Acme hires a chef"))
    hidden = news("Acme sued by investors", 2) | {"tone": own("neutral")}
    s = signal([a, b, hidden], NOW)
    assert (s["signal"], len(s["headlines"])) == ("GOOD", 2)


@pytest.mark.parametrize(("headline", "name", "tag"), [
    ("Nvidia CEO Jensen Huang resigns over code of conduct violations", "Nvidia", "CEO change"),
    ("NVIDIA Board Reinstates Jensen Huang as President, CEO and Board Director", "Nvidia", "CEO change"),
    ("Anthropic releases new Sonnet and Opus models with enhanced 3D skills", "Anthropic", "New product"),
    ("SpaceX Discontinues Evaluation of Potential Tesla Combination", "SpaceX", "Deal called off"),
    ("SpaceX recovered Starship and its booster together for the first time", "SpaceX", "Milestone"),
    ("Nvidia to acquire Hugging Face for $11.9 billion", "Nvidia", "Merger or takeover"),
    ("SpaceX launches 23 Starlink satellites", "SpaceX", None),
    ("Trump's Team Bought Nvidia Stock 29 Times This Year Ahead of the Intervention to Get Jensen Huang Reinstated as CEO", "Nvidia", None),
    ("Anthropic unveils hundreds of potential biological AI discoveries", "Anthropic", None),
    ("NVIDIA Open Models Advance Frontier for Enterprises and Industries", "Nvidia", None),
    ("'Bitcoin Doesn't Break Under Pressure..It hardens': Anthony Scaramucci", "Bitcoin", None),
    ("Nvidia rival launches new AI chip", "Nvidia", None),
    ("Bitcoin Core 31.3 released", "Bitcoin", None),  # routine software version
    ("Nvidia CEO Jensen Huang named Person of the Year", "Nvidia", None),
    ("3 Reasons Nvidia Is a Stock to Buy", "Nvidia", None),
    ("Anthropic's Claude Finds Bitcoin's Post-Quantum Key Upgrade Tough to Crack", "Anthropic", None),
])
def test_important_news_without_a_direction(headline, name, tag):
    t = tone(headline, [name])
    assert t == {"mark": "neutral", "tag": tag, "event": tag is not None}
    assert signal([{"headline": headline, "url": None, "source": "X", "datetime": NOW.isoformat(), "tone": t}], NOW)["signal"] == "NONE"
