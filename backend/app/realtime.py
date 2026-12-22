"""Thread-safe WebSocket broadcaster: pipeline threads publish, the event loop sends.

Each socket belongs to a user. A message goes to everyone, to one user (`user_id`), or to the users who follow a
symbol (`symbol`, checked with `follows`), so nobody sees another user's holdings or watchlist.
"""

import asyncio
import json
import logging
from collections.abc import Callable

from fastapi import WebSocket

log = logging.getLogger(__name__)


class Broadcaster:
    def __init__(self) -> None:
        self.clients: dict[WebSocket, int] = {}
        self.loop: asyncio.AbstractEventLoop | None = None
        self.follows: Callable[[int, str], bool] = lambda user_id, symbol: True

    async def connect(self, ws: WebSocket, user_id: int) -> None:
        await ws.accept()
        self.clients[ws] = user_id

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.pop(ws, None)

    def publish(self, message: dict, user_id: int | None = None, symbol: str | None = None) -> None:
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._send(json.dumps(message, default=str), user_id, symbol), self.loop)

    async def _send(self, text: str, user_id: int | None, symbol: str | None) -> None:
        for ws, uid in list(self.clients.items()):
            if user_id is not None and uid != user_id:
                continue
            if symbol is not None and not self.follows(uid, symbol):
                continue
            try:
                await ws.send_text(text)
            except Exception:
                self.disconnect(ws)


broadcaster = Broadcaster()
