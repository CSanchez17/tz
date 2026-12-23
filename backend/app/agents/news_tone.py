"""Is a headline good or bad news for one asset, and what do its latest headlines say together?

Rules, not AI: every mark comes from a word pattern around the asset's name, so it is repeatable and explains itself.
Some news is important although nobody can tell its direction from the headline: a new product, a new chief executive, a
merger. It gets a reason and stays neutral; the chart colors it by what the price did afterwards.
A headline is marked only when it says something about this asset: "Nvidia falls as AMD wins a contract" is bad for
Nvidia and good for AMD. Questions, comparisons and forecasts ("could soar") stay neutral.

For people to read. The veto of a signal (agents/news_check.py) and the advice do not use it.
"""

import re
from datetime import datetime, timedelta
from functools import lru_cache

from app.agents import news_check

SIGNAL_DAYS = 3
SHOWN = 3  # headlines named behind a signal

# {N} = the asset, {G} = up to six words that stay in the same statement about it.
_STOP = r"as|after|while|amid|despite|even|but|and|on|to|with|by|for|from|if|when|before|could|would|may|might|will|can|should|not|sees?|says?|said|thinks?|expects?|consider(?:s|ed)?|vs\.?|versus"
_GAP = rf"(?:\s+(?!(?:{_STOP})\b)[\w$%.&’'()/+-]+){{0,6}}?\s+"
_LIST = (r"(?:(?:,| and| &)\s+(?:the\s+)?(?:s&p 500|nasdaq|dow(?: jones)?|ethereum|ether|bitcoin|futures"
         r"|other(?:\s+[\w-]+){1,3}?(?=\s+(?:stocks|shares))))*")
_RESULT = r"(?:revenues?|sales|profits?|earnings|income|margins?|cash flow|deliveries|bookings)"
_CUTS = r"(?:cuts?|lowers?|lowered|slashe[sd]|slash|trims?|trimmed|reduces?|reduced)"
_RAISES = r"(?:raises?|raised|lifts?|lifted|boosts?|boosted|hikes?|hiked|increases?|increased|ups)"
_OUTLOOK = r"(?:guidance|outlook|forecasts?|guide)"

_CEO = r"(?:CEO|chief executive)"
_LOOKS_BACK = r"(?<!.)(?!.*\b(?:ahead of|since|before|months?|weeks?|years?|times)\b).*?"  # tells an older story
# Not a product: a rocket's cargo, a probe, a report, a campaign.
_NOT_PRODUCT = (r"(?!.*\b(?:satellites?|starlinks?|rockets?|missions?|astronauts?|crew|probe|investigation|inquiry|lawsuit|report|results|earnings|statement"
                r"|details|transcript|letter|video|trailer|campaign|foundation|fund|etf|bonds?|notes|offering|sale|tender|buyback|patch|research|study|paper|findings|discover(?:y|ies)|security updates?|emergency)\b)")

_OTHERS = r"(?!(?:\s+[\w-]+){0,3}?\s+(?:rivals?|partners?|suppliers?|competitors?|investors?|founders?|alumni|core)\b)"  # "Nvidia rival launches", "Bitcoin Core 31.3 released"

# (mark, tag, pattern), first match wins. mark "neutral" = important, direction unknown; None = not news about the asset.
EVENTS = [
    ("neutral", "Deal called off", r"{N}.*\b(?:ends?|ended|scraps?|scrapped|calls? off|called off|abandons?|abandoned|discontinues?|discontinued|terminates?|terminated|drops|dropped|walks? away from)\b"
                                   r".*\b(?:merger|combination|takeover|acquisition)\b|\b(?:merger|combination|takeover|acquisition|deal)\b.*{N}.*\b(?:called off|scrapped|abandoned|falls apart|collapses?)\b"),
    (None, "", r"{N}{G}(?:sues|suing|files? (?:a )?(?:lawsuit|suit)|downgrades|upgrades)\b"),  # the asset acts on others
    ("bad", "Dilution risk", r"{N}.{0,60}\b(?:to|plans?)\b.{0,15}\b(?:sell|issue|offer)\b.{0,30}\bshares\b|{N}.*\bprivate sale of shares"
                             r"|{N}.*\b(?:share|stock|equity|secondary|public) offering"),
    ("bad", "Rating or target cut", r"\bdowngrades? {N}|{N}{G}downgraded\b|{N}{G}downgrade\b|{N}.*\bafter\b.*\bdowngrade"
                                    rf"|\b{_CUTS} (?:its |the )?(?:price )?target (?:on|for) {{N}}|\b{_CUTS} (?:its )?{{N}}{{G}}(?:rating|(?:price )?target)"
                                    r"|{N}.*\bcuts?\b.*\bcredit rating|{N}{G}gets? (?:a )?lower\b.*\btarget"),
    ("good", "Rating or target raised", r"\bupgrades? {N}|{N}{G}gets? (?:a )?higher\b.*\btarget|{N}{G}upgraded\b|{N}(?:\s+(?:stock|shares?|gets?|wins?|receives?|scores?|earns?|lands?|an?|rare|double|analyst))+\s+upgrade\b(?! for\b)"
                                        rf"|\b{_RAISES} (?:its |the )?(?:price )?target (?:on|for) {{N}}|\b{_RAISES} (?:its )?{{N}}{{G}}(?:rating|(?:price )?target)"),
    ("bad", "Dividend cut", rf"{{N}}{{G}}{_CUTS} (?:its )?(?:quarterly )?dividend|{{N}}{{G}}suspends? (?:its )?dividend"),
    ("good", "Dividend raised", rf"{{N}}{{G}}{_RAISES} (?:its )?(?:quarterly )?dividend"),
    ("bad", "Weak results", rf"{{N}}{{G}}(?:miss(?:es|ed)?)\b.*\b(?:estimates?|expectations?|forecasts?|targets?)"
                            rf"|{{N}}{{G}}{_CUTS} (?:its )?(?:[\w-]+ ){{0,3}}{_OUTLOOK}|{{N}}{{G}}(?:warns (?:of|on|about) .*\b(?:results|sales|profits?|revenue|demand|outlook)|profit warning|loss widens)\b"
                            rf"|{{N}}{{G}}{_RESULT} (?:fell|falls?|drops?|dropped|declines?|declined|slumps?|plunges?|tumbles?|shrinks?|shrank|slides?|slid|miss(?:es|ed)?)\b"),
    ("good", "Strong results", rf"{{N}}{{G}}(?:beats?|tops?|topped|surpass(?:es|ed)?|smashe[sd]|crushe[sd])\b.*\b(?:estimates?|expectations?|forecasts?)"
                               rf"|{{N}}{{G}}{_RAISES} (?:its )?(?:[\w-]+ ){{0,3}}{_OUTLOOK}|{{N}}{{G}}(?:record|blowout|strong|upbeat) (?:quarterly |annual )?(?:{_RESULT}|results|quarter)\b"
                               rf"|{{N}}{{G}}(?:grew|grows) (?:its )?{_RESULT}"
                               rf"|{{N}}{{G}}{_RESULT} (?:rises?|rose|jumps?|jumped|surges?|surged|soars?|soared|climbs?|climbed|grew|grows?|beats?|doubles?|doubled)\b"),
    ("good", "Approval", r"{N}.*\b(?:gets?|wins?|won|receives?|secures?|granted)\b.*\b(?:approval|clearance|priority review|go-ahead|green light)"
                         r"|{N}.*\bapproved by\b.*\b(?:fda|eu|faa)\b|{N}.*\b(?:fda|eu|faa) (?:grants|gives)\b.*\bapproval"
                         r"|\b(?:fda|eu|regulators?|european commission|faa) (?:approves?|clears?) (?:\w+ ){0,2}?{N}"),
    ("good", "Court win", r"\bwin for (?:[\w.]+, )?{N}|{N}{G}(?:wins|won)\b.*\b(?:case|lawsuit|appeal|ruling|dismissal|trial)\b"
                          r"|\b(?:judge|court) (?:dismisses|rejects|throws out|halts|blocks)\b.*\bafter\b.*{N}.*\bchallenge"),
    ("bad", "Court loss or fine", r"\bfines {N}|\b(?:fine|penalty|injunction|penalties|ruling|verdict)\b.{0,30}\b(?:on|against|for) {N}|{N}{G}(?:fined|ordered to pay|found liable)\b"
                                  r"|{N}{G}(?:loses|lost)\b.*\b(?:case|lawsuit|appeal|ruling|challenge|trial)\b|{N}{G}agrees? to pay\b|{N}.*\b(?:agrees?|to pay)\b.*\b(?:settle(?:ment)?|fine|penalty)\b"),
    ("bad", "Lawsuit or probe", r"{N}{G}(?:sued|faces?|facing|draws|hit with|under|accused|charged)\b.*\b(?:lawsuit|suit|sued|class action|charges|probe|investigation|scrutiny|antitrust|fine|ban|inquiry|accused of|charged with)\b"
                                r"|{N}{G}(?:sued|accused)\b|\b(?:sues?|suing|probes?|investigates?|probe (?:of|into)|investigation (?:of|into)|(?:lawsuits?|suits?|class action|complaint|case|charges) against|antitrust case against) {N}|{N} scandal\b"),
    ("bad", "Recall or safety", r"{N}{G}(?:recalls?|recalled|recalling)\b|\brecall of {N}|\b(?:grounds|crash of an?) {N}"),
    ("bad", "Hack or outage", r"{N}{G}(?:hacked|hack|data breach|breach|outage|cyberattack|exploit)\b"),
    ("bad", "Ban or limit", r"\b(?:bans?|blocks?|curbs?|restricts?) (?:the )?(?:sale of |sales of |exports? of )?{N}|{N}{G}(?:banned|blocked|barred)\b"
                            r"|{N}{L}{G}(?:slides?|falls?|sinks?|drops?|slips?|tumbles?)\b.*\bexport[- ](?:controls?|curbs?|limits?|rules?|bill|legislation)\b"),
    ("bad", "Write-down or restructuring", r"{N}.*\b(?:write-?down|writedown|restructuring costs|impairment)\b"),
    ("bad", "Delay or stop", r"{N}{G}(?:delays?|delayed|postpones?|postponed|scraps?|scrapped|suspends?|suspended|pauses?|paused|halts?|halted)\b"),
    ("good", "Joins an index", r"{N}{G}(?:joins?|added to|to join)\b.*\b(?:s&p|nasdaq|dow)\b"),
    ("good", "Buyback", r"{N}{G}(?:announces?|launches?|approves?|expands?|boosts?|authorizes?|unveils?|plans?|completes?)\b.*\b(?:buybacks?|repurchase)\b"),
    ("good", "Contract or deal", r"{N}{G}(?:wins?|won|lands?|landed|secures?|secured|signs?|signed|inks?|inked|awarded|clinches|clinched)\b.*\b(?:contracts?|deals?|orders?|award|roles?|agreements?|pledges|commitments|partnership)\b"
                                 r"|\b(?:contract|order) (?:to|for) {N}"),
    ("bad", "Money flowing out", r"{N}.*\boutflows?\b|{N} etfs? (?:are )?(?:losing|loses?|lost|shed)\b"),
    ("good", "Money flowing in", r"{N}.*\binflows?\b|\bpours? \$?[\w.,]+ (?:million |billion )?into {N}"),
    ("bad", "Bad news", r"\b(?:bad news|threat|blow) (?:for|to) {N}|{N}{G}(?:bad|terrible|awful) news\b|{N}(?!.*\w[’']t\b){G}(?:under|faces?|facing)\b.*\bpressure|\b(?:shorts?|shorting|bets? against) {N}"),
    ("good", "Good news", r"\b(?:(?:good|great) news|boost|great shield) for (?:[\w.]+ and )?{N}|{N}.*\b(?:milestone|breakthrough|successfully)\b|{N}.*\bsets?\b.*\brecord\b"),
    # Important, direction unknown.
    ("neutral", "CEO change", rf"{_LOOKS_BACK}{{N}}.*\b{_CEO}\b.{{0,60}}\b(?:resigns?|resigned|resignation|steps? down|stepped down|stepping down|to step down|retires?|to retire|quits?|ousted|fired|departs?|reinstated|replaced)\b"
                              rf"|{_LOOKS_BACK}{{N}}.*\b(?:names?|named|appoints?|appointed|reinstates?|reinstated|ousts?|ousted|fires?|fired|replaces?|replaced|brings? back|hires?|taps|picks?)\b.{{0,60}}\b{_CEO}\b"
                              rf"|\b(?:resigns?|resigned|steps? down|stepped down|quits?|ousted|fired|returns?|reinstated|named|appointed|takes over)\b.{{0,30}}\b(?:as|from) {{N}}.{{0,20}}\b{_CEO}\b"),
    ("neutral", "Merger or takeover", r"{N}{G}(?:acquires?|agrees? to (?:buy|acquire|merge)|(?:to|will) acquire|merges? with|merger with|takeover of|completes? (?:its |the )?(?:acquisition|purchase|merger))\b|{N}\s+(?:to acquire|will acquire|agrees? to (?:buy|acquire|merge))\b"),
    ("neutral", "New product", rf"{{N}}{_OTHERS}{{G}}(?:launches|launched|unveils|unveiled|introduces|introduced|releases|released|debuts|debuted|rolls out|rolled out)\b{_NOT_PRODUCT}"
                               rf"|{{N}}{_OTHERS}\s+(?:launches|launched|unveils|unveiled|introduces|introduced|releases|released|debuts|debuted|rolls out|rolled out)\b{_NOT_PRODUCT}"),
    ("neutral", "Milestone", r"{N}(?!.*\b(?:stock|shares|price|market cap|valuation|trillion|billion|worst|best)\b).*\b(?:for the first time|together for first time|first-ever)\b"),
]
PRICE = [
    ("bad", "Price fell", r"{N}{L}{G}(?:falls?|fell|falling|dropp?(?:s|ed|ing)?(?=\s*(?:$|[,:;.%\d]|(?:as|after|on|in|amid|more|despite|today|than|for|sharply|by|from|again|premarket)\b))|sinks?|sank|sinking|slides?|slid|sliding|slips?|slipped|slipping|plunges?|plunged|plunging|tumbles?"
                          r"|tumbled|tumbling|slumps?|slumped|plummets?|plummeted|declines?|declined|crash(?:es|ed)?|dips?|dipped|sell-?off|retreats?|down (?:by )?\d+|heads? for (?:its )?worst|los(?:es|ing) ground|(?:edges?|moves?|trades?|ends?|closes?|sharply) lower|(?:hits?|near) (?:an? )?[\w-]* ?low)\b"),
    ("good", "Price rose", r"{N}{L}{G}(?:rises?|rose|rising|gains?|gained|gaining|jumps?|jumped|jumping|climbs?|climbed|climbing|soars?|soared|soaring|surges?|surged|surging|rall(?:y|ies|ied)(?! could)"
                           r"|advance[sd]?(?=\s*(?:$|[,:;.%\d]|(?:as|after|on|in|amid|to|for|by|from|despite|more|again|today)\b))|ascends?|rebounds?|rebounded|pops?|popped|spikes?|spiked|skyrockets?|(?:edges?|moves?|trades?|ends?|closes?|sharply) higher|up \d+|reclaims?|heads? for (?:its )?best|(?:hits?|record) (?:an? )?[\w-]* ?high)\b"),
]
TARGET = re.compile(r"target.*?\bto \$?([\d,.]*\d).*?\bfrom \$?([\d,.]*\d)", re.I)
SPLIT = re.compile(r"(?<=[?!:;])\s+|(?<!U\.S)\.\s+|\s+[—–|-]\s+|\s*[—–]\s*")
COMPARES = re.compile(r"\b(?:vs|versus)\b", re.I)


@lru_cache(maxsize=512)
def _rules(names: tuple[str, ...], ticker: str) -> tuple[re.Pattern, list[tuple[str | None, str, bool, re.Pattern]]]:
    options = [re.escape(n) for n in names] + ([rf"(?-i:{re.escape(ticker)})"] if ticker else [])  # "NOW" is not "now"
    named = rf"(?<!\w)(?<!since )(?:{'|'.join(options)})(?:[’']s?)?(?!\w)"

    def build(pattern: str) -> re.Pattern:
        return re.compile(pattern.replace("{N}", named).replace("{G}", _GAP).replace("{L}", _LIST), re.I)

    return build("{N}"), [(m, t, True, build(p)) for m, t, p in EVENTS] + [(m, t, False, build(p)) for m, t, p in PRICE]


def tone(headline: str, names: list[str], ticker: str = "") -> dict:
    """{"mark": good|bad|neutral, "tag", "event"}. `names`, `ticker`: the headline must name one of them.
    `event`: it reports something that happened, not only that the price moved."""
    neutral = {"mark": "neutral", "tag": None, "event": False}
    if not names and not ticker:
        return neutral
    named, rules = _rules(tuple(names), ticker)
    if not named.search(headline):
        return neutral
    # A question says nothing; "Why did X fall?" does.
    parts = [p for p in SPLIT.split(headline) if p and not COMPARES.search(p)
             and (not p.rstrip("\"'”’ ").endswith("?") or re.match(r"\W*(why|how)\b", p, re.I))]
    for part in parts:
        if named.search(part) and (t := TARGET.search(part)):
            new, old = (float(x.replace(",", "")) for x in t.groups())
            if new != old:
                up = new > old
                return {"mark": "good" if up else "bad", "tag": "Rating or target raised" if up else "Rating or target cut", "event": True}
    for mark, tag, event, pattern in rules:
        if any(pattern.search(p) for p in parts):
            return {"mark": mark, "tag": tag, "event": event} if mark else neutral
    for p in parts:  # serious warnings of the signal's news check, when the same statement names the asset
        if named.search(p) and not re.search(r"\b(?:avoid|could|should|if)\b", p, re.I) and (w := news_check.tag(p)) and w["severity"] == "HIGH":
            return {"mark": "bad", "tag": w["tag"], "event": True}
    return neutral


def important(tag: str) -> dict:
    """The tone of an event whose direction the text does not tell."""
    return {"mark": "neutral", "tag": tag, "event": True}


def own(mark: str) -> dict:
    """The tone of a headline the user marked by hand. It counts in the signal unless it is neutral."""
    return {"mark": mark, "tag": "Your mark", "event": mark != "neutral", "manual": True}


def signal(news: list[dict], now: datetime) -> dict:
    """What the marked headlines of the last days say together: GOOD, BAD, MIXED or NONE, and the headlines behind it.
    Headlines that only report a price move do not count: the price rules already see the move."""
    since = now - timedelta(days=SIGNAL_DAYS)
    counted = [n for n in news if n["tone"]["event"] and n["tone"]["mark"] != "neutral" and n["datetime"]
               and since <= datetime.fromisoformat(n["datetime"].replace("Z", "+00:00")) <= now]
    marks = {n["tone"]["mark"] for n in counted}
    kind = "NONE" if not marks else "MIXED" if len(marks) == 2 else marks.pop().upper()
    # One headline per reason first, so that five reports of one event do not hide another one.
    seen: set[str] = set()
    first = []
    for n in counted:
        reason = n["headline"] if n["tone"].get("manual") else n["tone"]["tag"]
        if reason not in seen:
            seen.add(reason)
            first.append(n)
    return {"signal": kind, "days": SIGNAL_DAYS,
            "good": sum(n["tone"]["mark"] == "good" for n in counted),
            "bad": sum(n["tone"]["mark"] == "bad" for n in counted),
            "headlines": [{k: n[k] for k in ("headline", "url", "source", "datetime", "tone")} for n in first[:SHOWN]]}
