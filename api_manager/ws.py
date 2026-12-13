from fastapi import WebSocket

class WSManager:
    def __init__(self):
        self.clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket):
        self.clients.discard(ws)

    async def broadcast(self, payload: dict):
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


# Это говно для подписки на WS для конкретного чата
# from fastapi import WebSocket
#
# class WSManager:
#     def __init__(self):
#         self.clients: dict[str, set[WebSocket]] = {}  # chat_id → сокеты
#
#     async def connect(self, chat_id: str, ws: WebSocket):
#         await ws.accept()
#         self.clients.setdefault(chat_id, set()).add(ws)
#
#     def disconnect(self, chat_id: str, ws: WebSocket):
#         subs = self.clients.get(chat_id)
#         if subs:
#             subs.discard(ws)
#             if not subs:
#                 del self.clients[chat_id]
#
#     async def broadcast(self, chat_id: str, payload: dict):
#         for ws in list(self.clients.get(chat_id, ())):
#             try:
#                 await ws.send_json(payload)
#             except Exception:
#                 self.disconnect(chat_id, ws)