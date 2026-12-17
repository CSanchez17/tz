"""Thread-safe WebSocket broadcaster: pipeline threads publish, the event loop sends."""

import asyncio
import json
import logging

from fastapi import WebSocket

log = logging.getLogger(__name__)


class Broadcaster:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    def publish(self, message: dict) -> None:
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._send(json.dumps(message, default=str)), self.loop)

    async def _send(self, text: str) -> None:
        for ws in list(self.clients):
            try:
                await ws.send_text(text)
            except Exception:
                self.disconnect(ws)


broadcaster = Broadcaster()
