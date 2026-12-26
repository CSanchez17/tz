"""The public website (SEARCH_INDEXING=true); the private default is covered by the e2e tests."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import web
from app.config import settings
from app.db.session import get_db

RECORD = {"since": "2026-12-20T21:00:00+00:00", "strategies": [
    {"strategy_name": "Trend <200>", "closed": 3, "open": 1, "win_rate": 0.667, "avg_return_pct": -1.2}]}


@pytest.fixture
def client(monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text('<head><title>Traderz</title></head><div id="root"></div>', encoding="utf-8")
    monkeypatch.setattr(settings, "frontend_dist", str(tmp_path))
    monkeypatch.setattr(settings, "public_url", "https://traderz.example/")
    monkeypatch.setattr(settings, "search_indexing", True)
    app = FastAPI()
    app.include_router(web.router)
    app.state.track_record = lambda db: RECORD
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


def test_robots_and_sitemap_offer_only_public_pages(client):
    robots = client.get("/robots.txt").text
    assert "Disallow: /api/" in robots and "Allow: /api/track-record" in robots
    assert "Disallow: /\n" not in robots
    assert "Sitemap: https://traderz.example/sitemap.xml" in robots
    xml = client.get("/sitemap.xml").text
    assert xml.count("<loc>") == 2 and "<loc>https://traderz.example/track-record</loc>" in xml


def test_track_record_is_readable_without_javascript(client):
    html = client.get("/track-record").text
    assert "<title>Traderz · Track record</title>" in html and "noindex" not in html
    assert '<link rel="canonical" href="https://traderz.example/track-record" />' in html
    assert "Trend &lt;200&gt;" in html and "67%" in html and "-1.20%" in html and "2026-12-20" in html


def test_start_page_has_its_own_canonical(client):
    assert '<link rel="canonical" href="https://traderz.example/" />' in client.get("/?verify=abc").text
