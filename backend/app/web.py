"""What search engines and AI crawlers see: page titles, descriptions, robots.txt and sitemap.xml.

SEARCH_INDEXING=false (default, private install) asks every crawler to stay away. With true, only the start page and
the public track record are offered, and the track record is sent as readable HTML, because most AI crawlers do not
run JavaScript.
"""

from html import escape
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import get_db

PAGES = {
    "/": (
        "Traderz · Signals for US stocks, ETFs and crypto",
        "Research software for US stocks, ETFs and crypto: fixed, tested rules, one clear reading per asset and a "
        "public track record. Not investment advice.",
    ),
    "/track-record": (
        "Traderz · Track record",
        "Every alert Traderz gave, with the time it was given and its result after fees. Losses stay in the record.",
    ),
}
# Served with their own titles, not listed in the sitemap. Legal texts are drafts until a lawyer checks them.
LEGAL_PAGES = {
    "/legal/imprint": ("Traderz · Imprint", "Who runs Traderz and how to reach them."),
    "/legal/terms": ("Traderz · Terms of use", "The terms for using Traderz."),
    "/legal/privacy": ("Traderz · Privacy policy", "What Traderz stores about you, why, and your rights."),
    "/legal/risk": ("Traderz · Risk notice", "The risks of trading and investing, and what Traderz is not."),
}
# Pages of the edition with accounts only (AUTH_MODE=on), never offered to crawlers.
ACCOUNT_PAGES = {
    "/cancel": ("Traderz · Cancel contract", "Cancel a Traderz subscription."),
    "/withdraw": ("Traderz · Withdraw from contract", "Withdraw from a Traderz contract within 14 days."),
}
# The track record page loads its data from here, so crawlers that run JavaScript need both.
CRAWLABLE_API = ("/api/track-record", "/api/auth/me")

router = APIRouter(include_in_schema=False)


def _url(path: str) -> str:
    return settings.public_url.rstrip("/") + path


def _head(path: str) -> str:
    title, description = (escape(t) for t in (PAGES | LEGAL_PAGES | ACCOUNT_PAGES)[path])
    tags = [
        f"<title>{title}</title>",
        f'<meta name="description" content="{description}" />',
        '<meta property="og:type" content="website" />',
        '<meta property="og:site_name" content="Traderz" />',
        f'<meta property="og:title" content="{title}" />',
        f'<meta property="og:description" content="{description}" />',
    ]
    if settings.search_indexing:
        url = escape(_url(path))
        tags += [f'<link rel="canonical" href="{url}" />', f'<meta property="og:url" content="{url}" />']
    else:
        tags.append('<meta name="robots" content="noindex, nofollow" />')
    return "\n    ".join(tags)


def _page(path: str, content: str = "") -> HTMLResponse:
    """The built index.html with the head of this page. `content` is shown until the dashboard has loaded."""
    html = (Path(settings.frontend_dist) / "index.html").read_text(encoding="utf-8")
    html = html.replace("<title>Traderz</title>", _head(path), 1)
    return HTMLResponse(html.replace('<div id="root"></div>', f'<div id="root">{content}</div>', 1))


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x:+.2f}%"


def _record_html(rec: dict) -> str:
    """The results table of the track record as plain HTML, the same numbers as on the page."""
    rows = "".join(
        f"<tr><td>{escape(s['strategy_name'])}</td><td>{s['closed']}</td><td>{s['open']}</td>"
        f"<td>{'–' if s['win_rate'] is None else f'{s["win_rate"]:.0%}'}</td><td>{_pct(s['avg_return_pct'])}</td></tr>"
        for s in rec["strategies"]
    )
    since = f" Record started {rec['since'][:10]}." if rec["since"] else ""
    return (
        f"<main><h1>Traderz track record</h1><p>{escape(PAGES['/track-record'][1])}{since}</p>"
        "<p>Research software, not investment advice. Past results do not predict future results.</p>"
        "<table><thead><tr><th>Strategy</th><th>Closed</th><th>Open</th><th>Won</th><th>Average</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></main>"
    )


@router.api_route("/", methods=["GET", "HEAD"])
def start_page() -> HTMLResponse:
    return _page("/")


@router.api_route("/track-record", methods=["GET", "HEAD"])
def track_record_page(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    """The public track-record page is part of the dashboard bundle; serve its HTML at a clean URL."""
    return _page("/track-record", _record_html(request.app.state.track_record(db)) if settings.search_indexing else "")


@router.api_route("/legal/{name}", methods=["GET", "HEAD"])
def legal_page(name: str) -> HTMLResponse:
    if f"/legal/{name}" not in LEGAL_PAGES:
        return HTMLResponse("Not found", status_code=404)
    return _page(f"/legal/{name}")


@router.api_route("/cancel", methods=["GET", "HEAD"])
@router.api_route("/withdraw", methods=["GET", "HEAD"])
def notice_page(request: Request) -> HTMLResponse:
    if settings.auth_mode != "on":
        return HTMLResponse("Not found", status_code=404)
    return _page(request.url.path)


@router.api_route("/robots.txt", methods=["GET", "HEAD"])
def robots() -> PlainTextResponse:
    if not settings.search_indexing:
        return PlainTextResponse("User-agent: *\nDisallow: /\n")
    allow = "".join(f"Allow: {p}\n" for p in CRAWLABLE_API)
    return PlainTextResponse(f"User-agent: *\n{allow}Disallow: /api/\nDisallow: /docs\nDisallow: /redoc\n"
                             f"Disallow: /openapi.json\n\nSitemap: {_url('/sitemap.xml')}\n")


@router.api_route("/sitemap.xml", methods=["GET", "HEAD"])
def sitemap() -> Response:
    if not settings.search_indexing:
        return Response(status_code=404)
    urls = "".join(f"<url><loc>{escape(_url(p))}</loc></url>" for p in PAGES)
    return Response('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    f"{urls}</urlset>\n", media_type="application/xml")
