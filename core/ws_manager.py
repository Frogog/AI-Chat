"""Менеджер WebSocket-подключений AI0Chat."""

import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class WSManager:
    def __init__(self):
        # candidate_id -> набор подключённых WebSocket
        self.clients: dict[int, set[WebSocket]] = {}
        self.lock = asyncio.Lock()

    async def connect(self, candidate_id: int, ws: WebSocket):
        await ws.accept()

        async with self.lock:
            self.clients.setdefault(candidate_id, set()).add(ws)

        logger.info(
            "WebSocket подключён к кандидату %s",
            candidate_id,
        )

    async def disconnect(self, candidate_id: int, ws: WebSocket):
        async with self.lock:
            subscribers = self.clients.get(candidate_id)

            if subscribers:
                subscribers.discard(ws)

                if not subscribers:
                    del self.clients[candidate_id]

        logger.info(
            "WebSocket отключён от кандидата %s",
            candidate_id,
        )

    async def broadcast(self, candidate_id: int, payload: dict):
        async with self.lock:
            subscribers = list(self.clients.get(candidate_id, set()))

        dead = []

        for ws in subscribers:
            try:
                await ws.send_json(payload)
            except (WebSocketDisconnect, RuntimeError, OSError):
                dead.append(ws)
            except Exception:
                logger.exception("Ошибка отправки WebSocket")
                dead.append(ws)

        for ws in dead:
            await self.disconnect(candidate_id, ws)
