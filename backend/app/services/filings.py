"""What a company tells the SEC in its own words: the sentence of an 8-K that says who leaves or joins, or which deal
was made or ended.

The item number alone is vague: 5.02 is a new CEO as well as a bonus plan, and 8.01 is anything. So the text of these two
items is read once per filing and saved (table filing_texts). The rules below run when the news is read, so better rules
also apply to old filings. A filing they do not recognise keeps its headline by item number.
"""

import logging
import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import FilingText
from app.db.session import SessionLocal
from app.services import sec_collector, source

log = logging.getLogger(__name__)
READ_ITEMS = ("5.02", "8.01")
DAYS = 1500
PER_RUN = 25  # filings read per company and run; the rest follow in the next run
SAVED = 2000  # characters kept per item
SHOWN = 230

_texts: dict[str, dict[str, str]] | None = None  # url -> item -> text

_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
_SENTENCE = re.compile(r"(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bDr)(?<!\bInc)(?<!\bCorp)(?<!\bCo)(?<!\bLtd)(?<!\bJr)(?<!\bSr)(?<!\bNo)(?<!U\.S)(?<!\b[A-Z])"
                       r"\s?\.[”\"]?\s+(?=[A-Z(“])")
_HEADING = re.compile(r"^[\s.:–-]*(?:O ?ther Events[\s.:]*|(?:(?:Departure|Election|Appointment|Compensatory Arrangements) of (?:Certain |Principal )?"
                      r"(?:Directors|Officers)(?: or (?:Certain |Principal )?Officers)?\s*[;.,]?\s*(?:and\s+)?)+)", re.I)
_CHANGE = re.compile(r"\b(?:resign(?:s|ed|ation)?|retir(?:es?|ed|ing|ement)|step(?:s|ped|ping)? down|depart(?:s|ed|ure|ing)?|terminat(?:ed|ion)|cease[sd]? to|"
                     r"transition(?:s|ed)? from|will transition|separat(?:ed|ion)|will separate|will join|(?<!newly )appoint(?:s|ed|ment)|elected|named|promoted|reinstated|succeed(?:s|ed)?"
                     r"|will become|passed away|not (?:to )?stand for re-?election)\b", re.I)
_OFFICER = (r"(?:chief [\w &,-]{3,40}? officer|chief executive|president|general counsel|treasurer|controller|c[eft]o)\b")
# Not the chief of a division: "Chief Executive Officer of Intel Products", "CEO, North America".
_CEO = re.compile(r"\b(?:Chief Executive(?: Officer)?+|CEO)\b(?! of (?!the (?:Company|Corporation|Firm)\b)|, [A-Z][a-z]+ [A-Z])")
_BOARD = re.compile(r"\bboard\b|\bdirectors?\b", re.I)
_BOARD_ACTS = re.compile(r"\b(?:the|’s) board(?: of directors)?\b[^,]{0,60}?\b(?:appointed|accepted|approved|elected|promoted|reinstated)\b", re.I)
_REPORTS_TO = re.compile(r"\b(?:report(?:ing|s)?|advis[eo]r) to\b[^.]*", re.I)
_ROLE = re.compile(rf"\b(?:as(?! of\b| previously| part\b| described| reported)|become|becomes|role of|from (?:his|her|their) (?:role|position))\b(?=[^.;]{{0,110}}?\b{_OFFICER})[^.;]{{0,140}}", re.I)
_PAY = re.compile(r"\b(?:compensation|incentive|bonus|equity|stock|retention|severance|cash) (?:plan|program|award|agreement|changes)|\bsalary\b"
                  r"|\bapproved .{0,60}\b(?:compensation|award|salar)", re.I)

# Of item 8.01, in this order: (tag, pattern one sentence must match).
OTHER = [
    ("Deal called off", r"\b(?:terminat\w+|discontinu\w+|abandon\w*|withdr[ae]w\w*|call(?:ed)? off|unable to reach)\b.{0,160}\b(?:combination|merger|acquisition|takeover)\b"),
    ("Merger or takeover", r"\b(?:agreement|agreed|offer) to (?:acquire|be acquired|purchase all|merge)\b|\bmerger agreement\b"
                           r"|\bcompleted (?:its |the )?(?:previously announced )?(?:acquisition|merger)\b"),
    ("Export limit", r"\blicen[sc]e\b.{0,80}\bexport|\bexport\b.{0,80}\b(?:licen[sc]e|restrict\w+|controls?)\b"),
    ("Job cuts", r"\breduc\w+\b.{0,80}\b(?:headcount|workforce|positions|employees)\b|\b(?:headcount|workforce) reduction\b|\blayoffs?\b"),
    ("Legal case", r"\b(?:jury|court|judge)\b.{0,120}\b(?:verdict|ruled|ruling|judgment|dismiss\w+|injunction)\b|\b(?:subpoena|indict\w+)\b"
                   r"|\b(?:agreed|agreement) to (?:settle|pay)\b|\bsettlement agreement\b"),
    ("Buyback", r"(?<!previously )\b(?:authoriz\w+|approv\w+)\b.{0,120}\b(?:repurchase|buyback)\b"),
    ("Share split", r"\b(?:stock|share|forward|reverse|\w+-for-\w+) split\b"),
    ("Stock market debut", r"\bcompleted (?:its|the) (?:IPO|initial public offering)\b"),
]
_OTHER = [(tag, re.compile(p, re.I)) for tag, p in OTHER]


def _sentences(text: str) -> list[str]:
    text = re.split(r"Forward[- ]Looking Statements", text)[0]
    text = re.sub(r"\s*\((?:the |“|\"|collectively|each)[^()]{0,120}\)", "", text)  # (the “Company”)
    text = re.sub(r",? or (?:the|our) (?:Board|Company|Committee|\d{4} Plan),", "", text)
    text = _HEADING.sub("", text)
    text = re.sub(r"(?<![\w)])(?:\([a-e]\)[, ]*)+", "", text)
    return [s.strip(" .") for s in _SENTENCE.split(text) if len(s) > 30 and not s.startswith(("There are no", "There is no"))]


def _short(sentence: str) -> str:
    """Without a heading and the date in front, cut at a word."""
    if (m := re.search(rf"\b(?:Effective |On |As of ){_MONTH} \d+, \d{{4}},? ", sentence)) and m.start() < 130:
        sentence = sentence[m.end():]
    sentence = sentence.removeprefix("Accordingly, ")
    sentence = re.sub(r"\s+([,.;’])", r"\1", sentence).strip()
    sentence = sentence[:1].upper() + sentence[1:]
    return sentence if len(sentence) <= SHOWN else sentence[:SHOWN].rsplit(" ", 1)[0].rstrip(",;") + "…"


def describe(item: str, text: str) -> tuple[str, str | None] | None:
    """(the sentence that says what happened, its tag) or None. The tag is None for changes that rarely matter: board
    members and pay."""
    sentences = _sentences(text)[:6]
    if item == "8.01":
        for tag, pattern in _OTHER:
            for s in sentences:
                if pattern.search(s):
                    return _short(s), tag
        return None
    for n, s in enumerate(sentences):
        said = _REPORTS_TO.sub("", s)
        if _PAY.search(said) and not re.search(r"\b(?:appointed|resign|reinstated|will become)", said):
            return _short(s), None
        if not _CHANGE.search(said):
            continue
        on_board = _BOARD.search(_BOARD_ACTS.sub("", said))
        roles = " ".join(_ROLE.findall(said))
        officer = re.search(_OFFICER, said, re.I)
        # "elected Jane Doe, chief executive of another company, to the Board" is a board change.
        if roles or (officer and not on_board):
            return _short(s), "CEO change" if _CEO.search(roles or said) else "Top manager change"
        # "She informed the company of her decision to resign. She will cease to serve as …"
        if not on_board and n + 1 < len(sentences) and _ROLE.search(_REPORTS_TO.sub("", sentences[n + 1])):
            return _short(s), "Top manager change"
        return _short(s), None
    return None


def _known(db: Session | None = None) -> dict[str, dict[str, str]]:
    global _texts
    if _texts is None:
        out: dict[str, dict[str, str]] = {}
        with SessionLocal() as own:
            for r in (db or own).scalars(select(FilingText)):
                out.setdefault(r.url, {})[r.item] = r.text
        _texts = out
    return _texts


def read_new(db: Session, symbol: str) -> int:
    """Read and save the texts of this company's filings that are not saved yet, newest first. Returns how many."""
    known = _known(db)
    news = source.call("sec", ("filings", symbol), lambda: sec_collector.filing_news(symbol, DAYS), source.FIRST_WAIT)
    todo = [n for n in news if n["url"] not in known and set(READ_ITEMS) & set(n["items"])][:PER_RUN]
    done = 0
    for n in todo:
        try:
            page = sec_collector.filing_text(n["url"], 1_000_000)
        except Exception as e:  # tried again in the next run
            log.warning("filing not read: %s: %s", n["url"], e)
            break
        found = {i: section(page, i) for i in READ_ITEMS if i in n["items"]}
        db.add_all(FilingText(url=n["url"], item=i, text=t) for i, t in found.items())
        try:
            db.commit()
        except IntegrityError:  # another run saved it meanwhile
            db.rollback()
        known[n["url"]] = found
        done += 1
    return done


def section(page: str, item: str) -> str:
    """The text under one item number; empty when it is not found."""
    number = re.escape(item)
    parts = re.findall(rf"\bItem\s*{number}\s*\.?\s*(.*?)(?=\bItem\s*\d\.\d\d\b|\bSIGNATURES?\b|$)", page, re.I | re.S)
    return max(parts, key=len, default="")[:SAVED].strip()


def news(symbol: str, days: int) -> list[dict]:
    """The company's filings as headlines, newest first. `tag`: what kind of important event the text reports."""
    known = _known()
    out = []
    for n in sec_collector.filing_news(symbol, days):
        texts = known.get(n["url"], {})
        found = [d for i in READ_ITEMS if i in texts and (d := describe(i, texts[i]))]
        best = next((d for d in found if d[1]), found[0] if found else None)
        plain = {k: n[k] for k in ("headline", "source", "datetime", "url")}
        if best and (best[1] or n["items"] == ["5.02"] or not n["headline"]):
            out.append(plain | {"headline": f"{symbol}: {best[0]} (8-K)", "tag": best[1]})
        elif n["headline"]:
            out.append(plain)
    return out
