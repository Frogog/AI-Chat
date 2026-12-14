from contextlib import asynccontextmanager
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from bus import Bus
from storage import JsonStorage
from ws import WSManager
from dispatcher import run_dispatcher
from adapters.vk import VKAdapter
from adapters.tg import TelegramAdapter
# from models import Message
import json
import os
import logging
import sys
import json
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from dotenv import load_dotenv



logger = logging.getLogger('uvicorn.error')
logger.setLevel(logging.DEBUG)

# TOKEN = "..."
# GROUP_ID = 123456789
load_dotenv()


TG_TOKEN = os.getenv('TG_TOKEN')
VK_TOKEN  = os.getenv('VK_TOKEN')
GROUP_ID = os.getenv("GROUP_ID")  # ID вашего сообщества (число)

logger.debug(f"GROUP_ID: {GROUP_ID}")
BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"




bus = Bus()
storage = JsonStorage("data/messages.json")
ws_manager = WSManager()
adapters: dict = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_running_loop()

    vk = VKAdapter(VK_TOKEN, GROUP_ID, bus, loop)
    adapters["vk"] = vk
    await vk.start()

    tg = TelegramAdapter(TG_TOKEN, bus)
    adapters["tg"] = tg
    await tg.start()


    task = asyncio.create_task(run_dispatcher(bus, storage, ws_manager))
    logger.debug("ВК")
    yield
    task.cancel()
    await tg.stop()

app = FastAPI(lifespan=lifespan)

app.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static",
)


# ---- REST ----

@app.get("/chats/{chat_id}")
async def history(chat_id: str, limit: int = 100):
    history = await storage.history(chat_id, limit)
    return FileResponse(STATIC_DIR / "index.html")



@app.get("/chats/{chat_id}/history")
async def history(chat_id: str, limit: int = 100):
    return await storage.history(chat_id, limit)

@app.post("/chats/{chat_id}/send")
async def send(chat_id: str, text: str):
    channel = chat_id.split(":", 1)[0]
    adapter = adapters[channel]
    await adapter.send(chat_id, text)
    # сохраняем исходящее тоже, чтобы оно появилось в истории
    # out = Message(
    #     id=str(__import__("uuid").uuid4()),
    #     channel=channel, chat_id=chat_id, user_id="me",
    #     text=text, timestamp=__import__("datetime").datetime.now(
    #         __import__("datetime").timezone.utc),
    #     direction="out",
    # )
    out = {
            "id": str(__import__("uuid").uuid4()),
            "channel": channel,
            "chat_id": chat_id,
            "user_id": "me",
            "text": text,
            "timestamp": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc),
            "direction": "in",
        }


    await storage.add(out)
    # await ws_manager.broadcast({"type": "message", "data": out.model_dump(mode="json")})
    await ws_manager.broadcast({"type": "message", "data": out})
    return {"ok": True}

# ---- WS ----

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()  # просто держим соединение
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)


# это для подписки по чат id
# @app.websocket("/ws")
# async def ws_endpoint(ws: WebSocket, chat_id: str):
#     await ws_manager.connect(chat_id, ws)
#     try:
#         while True:
#             await ws.receive_text()   # держим соединение
#     except WebSocketDisconnect:
#         ws_manager.disconnect(chat_id, ws)


# История чатов
conversations = {}



# FastAPI
# app = FastAPI(title="Local LLM Chat")



@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/chat")
async def chat(request: Request):

    data = await request.json()

    session_id = data.get("session_id") or str(uuid.uuid4())
    user_message = (data.get("message") or "").strip()

    if not user_message:
        return {"error": "Пустое сообщение"}

    # append_message(session_id, "user", user_message)

    async def stream():
        # history = get_history(session_id)
        full_response = ""


        # append_message(session_id, "assistant", full_response)

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
    )


@app.get("/history/{session_id}")
async def get_chat_history(session_id: str):
    history = [
        # message
        # for message in get_history(session_id)
        # if message["role"] != "system"
    ]

    return {"history": history}


@app.delete("/history/{session_id}")
async def clear_history(session_id: str):

    return {"status": "cleared"}


@app.get("/health")
async def health():
    return {
        "status": "ok",
    }