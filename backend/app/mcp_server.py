"""MCP server at /mcp: lets an AI assistant on this computer read what the dashboard shows.

Read-only: no tool changes the watchlist, the portfolio or places an order. Only with AUTH_MODE=off, because MCP
clients cannot use the sign-in cookie. The tools call the REST API in-process, so they follow the same rules.
"""

from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.routing import Route

from app.config import settings

INSTRUCTIONS = (
    "Traderz computes signals for the user's watchlist of stocks, funds and crypto with fixed rules on daily closes. "
    "Report its numbers as they are, with their date, and do not add price predictions. `stale: true` means the price "
    "source was down and saved prices were used. Rules on trial and headlines are information only, not part of the "
    "advice. Research software, not investment advice."
)
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
OVERVIEW_FIELDS = ("symbol", "name", "asset_class", "currency", "bar_ts", "stale", "close", "holding_times", "error")


def build(app: FastAPI) -> MCPServer:
    server = MCPServer("traderz", title="Traderz", instructions=INSTRUCTIONS, log_level="WARNING")

    async def get(path: str, **params: str | int):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost", timeout=None) as client:
            res = await client.get(path, params=params)
        if res.is_error:
            detail = res.json().get("detail") if "json" in res.headers.get("content-type", "") else None
            raise ToolError(str(detail or f"Traderz answered with status {res.status_code}"))
        return res.json()

    @server.tool(annotations=READ_ONLY)
    async def watchlist_overview() -> list[dict[str, Any]]:
        """Every asset on the watchlist with its last daily close, what to do now, the prices that change this, and
        the reading for days, months and long term. Start here; it also gives the symbols for the other tools."""
        out = []
        for row in await get("/api/analysis"):
            verdict = row.get("verdict") or {}
            out.append({k: row.get(k) for k in OVERVIEW_FIELDS}
                       | {k: verdict.get(k) for k in ("action", "headline", "next_buy", "next_sell")})
        return out

    @server.tool(annotations=READ_ONLY)
    async def asset_summary(symbol: str) -> dict[str, Any]:
        """What to do now with one asset, why, what would change it and what is coming up, in plain sentences, plus
        support, resistance and chart events. `symbol` as on the watchlist, e.g. AAPL or BTC/USD."""
        return {"summary": await get("/api/brief", symbol=symbol), "chart": await get("/api/chart-read", symbol=symbol)}

    @server.tool(annotations=READ_ONLY)
    async def asset_news(symbol: str) -> list[dict[str, Any]]:
        """Latest headlines and company filings of one asset, each marked good, bad or neutral by word rules."""
        return await get("/api/news", symbol=symbol)

    @server.tool(annotations=READ_ONLY)
    async def hourly_setups(limit: int = 20) -> list[dict[str, Any]]:
        """Latest experimental 1-hour trade setups, newest first, with entry, stop, targets and result so far."""
        return await get("/api/signals", limit=limit)

    @server.tool(annotations=READ_ONLY)
    async def market_state() -> dict[str, Any]:
        """Is the broad market a tailwind or headwind for new buys, and the market mood (news, fear, policy, war)."""
        return {"regime": await get("/api/regime"), "mood": await get("/api/mood")}

    @server.tool(annotations=READ_ONLY)
    async def coming_events(days: int = 30) -> list[dict[str, Any]]:
        """Company results, Fed decisions, economic releases, expiries and holidays in the next days (1 to 120)."""
        return await get("/api/events", days=days)

    @server.tool(annotations=READ_ONLY)
    async def portfolio() -> dict[str, Any]:
        """What the user owns: positions with profit or loss, exit plan, and weights against their targets."""
        return await get("/api/positions")

    @server.tool(annotations=READ_ONLY)
    async def track_record() -> dict[str, Any]:
        """How past alerts ended, per strategy and per trade, losses included."""
        return await get("/api/track-record")

    return server


def _security() -> TransportSecuritySettings:
    """Only requests addressed to this computer or to PUBLIC_URL, so that no website in a browser can reach the tools."""
    public = urlsplit(settings.public_url)
    return TransportSecuritySettings(
        allowed_hosts=["localhost:*", "127.0.0.1:*", "[::1]:*", public.netloc],
        allowed_origins=["http://localhost:*", "http://127.0.0.1:*", "http://[::1]:*", f"{public.scheme}://{public.netloc}"],
    )


class Endpoint:
    """ASGI endpoint of /mcp. The server behind it starts and stops with the app."""

    def __init__(self) -> None:
        self._handle = None

    @asynccontextmanager
    async def run(self, app: FastAPI):
        server = build(app)
        mcp_app = server.streamable_http_app(stateless_http=True, json_response=True, transport_security=_security())
        async with server.session_manager.run():
            self._handle = mcp_app
            try:
                yield
            finally:
                self._handle = None

    async def __call__(self, scope, receive, send) -> None:
        await self._handle(scope, receive, send)


endpoint = Endpoint()
route = Route("/mcp", endpoint=endpoint, include_in_schema=False)
