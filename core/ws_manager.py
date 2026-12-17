"""Менеджер WebSocket-подключений HR-пользователей."""

import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class WSManager:
    def __init__(self):
        # hr_user_id -> набор подключений WebSocket
        self.clients: dict[int, set[WebSocket]] = {}
        self.lock = asyncio.Lock()

    async def connect(self, hr_user_id: int, ws: WebSocket):
        """Регистрирует WebSocket-подключение HR-пользователя."""
        async with self.lock:
            self.clients.setdefault(hr_user_id, set()).add(ws)

        logger.info(
            "WebSocket подключён для HR-пользователя %s",
            hr_user_id,
        )

    async def disconnect(self, hr_user_id: int, ws: WebSocket):
        """Удаляет WebSocket-подключение HR-пользователя."""
        async with self.lock:
            subscribers = self.clients.get(hr_user_id)

            if subscribers:
                subscribers.discard(ws)

                if not subscribers:
                    del self.clients[hr_user_id]

        logger.info(
            "WebSocket отключён для HR-пользователя %s",
            hr_user_id,
        )

    async def send_to_hr(self, hr_user_id: int, payload: dict):
        """Отправляет событие конкретному HR-пользователю."""
        async with self.lock:
            subscribers = list(self.clients.get(hr_user_id, set()))

        await self._send_to_connections(subscribers, payload, hr_user_id)

    async def broadcast_all(self, payload: dict):
        """Отправляет событие всем подключённым HR-пользователям."""
        async with self.lock:
            connections = [
                (hr_user_id, ws)
                for hr_user_id, subscribers in self.clients.items()
                for ws in subscribers
            ]

        for hr_user_id, ws in connections:
            await self._send_to_connections([ws], payload, hr_user_id)

    async def _send_to_connections(
        self,
        connections: list[WebSocket],
        payload: dict,
        hr_user_id: int,
    ):
        """Отправляет событие и удаляет неработающие подключения."""
        dead = []

        for ws in connections:
            try:
                await ws.send_json(payload)
            except (WebSocketDisconnect, RuntimeError, OSError):
                dead.append(ws)
            except Exception:
                logger.exception(
                    "Ошибка отправки WebSocket для HR-пользователя %s",
                    hr_user_id,
                )
                dead.append(ws)

        for ws in dead:
            await self.disconnect(hr_user_id, ws)
