"""What an 8-K says in its own words (services/filings.py). Texts from real filings."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base
from app.services import filings, news_sources, sec_collector, source

HEADING = ("Departure of Directors or Certain Officers; Election of Directors; Appointment of Certain Officers; "
           "Compensatory Arrangements of Certain Officers. ")
RESIGNED = (HEADING + "On November 11, 2026, the Board of Directors, or the Board, of NVIDIA Corporation accepted the resignation of Jen-Hsun Huang, "
            "as NVIDIA’s President, Chief Executive Officer and member of the Board, effective immediately. Following Mr. Huang’s resignation, "
            "the Board appointed Colette M. Kress to serve as interim Chief Executive Officer.")


@pytest.mark.parametrize(("item", "text", "tag"), [
    ("5.02", RESIGNED, "CEO change"),
    ("5.02", HEADING + "On November 22, 2026, the Board of Directors of NVIDIA Corporation reinstated Jen-Hsun Huang as NVIDIA’s President, "
     "Chief Executive Officer and member of the Board of Directors, effective immediately.", "CEO change"),
    ("5.02", HEADING + "(e) On December 7, 2026, the Compensation Committee of the Board of Directors of NVIDIA Corporation, or the Company, approved "
     "certain compensation changes for the Company’s executive officers, as described below. Chief Executive Officer Compensation Jen-Hsun Huang, "
     "the Company’s President and Chief Executive Officer, resigned on November 11, 2026.", None),  # pay
    ("5.02", HEADING + "On November 18, 2024, the Board of Directors of The Boeing Company elected Mortimer J. (Tim) Buckley, former Chairman and "
     "Chief Executive Officer of The Vanguard Group, as a director effective January 1, 2025.", None),  # board member
    ("5.02", HEADING + "On September 20, 2024, Theodore Colbert III ceased to serve as President and Chief Executive Officer of Boeing Defense, "
     "Space & Security.", "Top manager change"),  # of a division
    ("8.01", "Other Events. On September 2, 2026, NVIDIA Corporation (“NVIDIA”) entered into a definitive agreement to acquire Hugging Face, Inc. "
     "(“Hugging Face”). The transaction is expected to close in 2027.", "Merger or takeover"),
    ("8.01", "Other Events. We previously disclosed that a special committee was evaluating a combination between SpaceX and Tesla. Accordingly, the special "
     "committee has determined to discontinue its evaluation of a potential combination with Tesla.", "Deal called off"),
])
def test_the_text_tells_what_happened(item, text, tag):
    assert filings.describe(item, text)[1] == tag


def test_a_new_loan_is_not_news():
    assert filings.describe("8.01", "Other Events. On May 10, 2023, Apple Inc. completed the sale of $1,000,000,000 of its 4.421% Notes due 2026.") is None


def test_each_filing_is_read_once_and_becomes_a_headline(monkeypatch):
    filing = {"headline": "NVDA reported a change among directors or top managers (8-K)", "items": ["5.02"], "source": "SEC filing",
              "datetime": "2026-11-12T13:52:00+00:00", "url": "https://sec/1"}
    asked = []

    def text(url, max_chars):
        asked.append(url)
        return f"NVIDIA 8-K Item 5.02 {RESIGNED} Item 9.01 Exhibits. SIGNATURE"

    source.reset()
    monkeypatch.setattr(filings, "_texts", None)
    monkeypatch.setattr(sec_collector, "filing_news", lambda s, days: [filing])
    monkeypatch.setattr(sec_collector, "filing_text", text)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        assert [filings.read_new(db, "NVDA"), filings.read_new(db, "NVDA")] == [1, 0]
        monkeypatch.setattr(filings, "_texts", None)  # after a restart
        assert filings.read_new(db, "NVDA") == 0
    assert len(asked) == 1
    news = filings.news("NVDA", 1500)
    assert news[0]["headline"].startswith("NVDA: The Board of Directors of NVIDIA Corporation accepted the resignation of Jen-Hsun Huang")
    marked = news_sources.with_tone(news, "NVDA", "STOCK", "Nvidia", None)[0]
    assert marked["tone"] == {"mark": "neutral", "tag": "CEO change", "event": True}
