from app.agents.news_check import check, tag

FLAT = {"close": 100.0, "move_5_bars": 0.0, "rvol": 1.0, "atr14": 2.0}


def test_tags_headlines():
    assert tag("Acme announces $50 million public offering")["tag"] == "Dilution risk"
    assert tag("Hindenburg publishes short report on Acme")["severity"] == "HIGH"
    assert tag("Acme beats Q3 estimates, raises guidance")["kind"] == "good"
    assert tag("This stock could soar 10x, analysts say")["kind"] == "hype"
    assert tag("Acme opens new office in Berlin") is None


def test_warning_about_another_company_does_not_count():
    other = tag("CoreWeave could go bankrupt, analysts warn", "NVDA", "NVIDIA")
    assert other == {"tag": "Going-concern risk (other company)", "kind": "other", "severity": None}
    assert tag("NVIDIA faces SEC probe over export filings", "NVDA", "NVIDIA")["kind"] == "warning"
    assert tag("NVDA sued by shareholders", "NVDA", "NVIDIA")["kind"] == "warning"
    a = check("NVDA", FLAT, [{"headline": "CoreWeave could go bankrupt"}], "NVIDIA")
    assert a.red_flags == [] and a.integrity_verdict == "RELIABLE"


def test_quiet_news_is_reliable():
    a = check("ACME", FLAT, [{"headline": "Acme beats estimates"}, {"headline": "Acme opens new office"}])
    assert a.integrity_verdict == "RELIABLE" and a.net_sentiment == 1.0 and a.red_flags == []


def test_serious_warnings_and_a_quiet_rally_veto():
    news = [{"headline": "Acme announces share offering", "url": "https://x"},
            {"headline": "SEC investigation into Acme accounting"},
            {"headline": "Acme stock soars, could go to the moon"}]
    rally = FLAT | {"move_5_bars": 6.0, "rvol": 0.8}  # +3 ATR on low volume
    a = check("ACME", rally, news)
    assert a.price_narrative_divergence == "EUPHORIA_NO_VOLUME"
    assert a.integrity_verdict == "VETO_NARRATIVE_RISK"
    assert [f.severity for f in a.red_flags] == ["HIGH", "HIGH"] and a.red_flags[0].source_url == "https://x"
    assert "2 warnings (Dilution risk, Regulator probe)" in a.forensic_summary
