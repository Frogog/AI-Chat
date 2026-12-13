import asyncio, threading, uuid
from datetime import datetime, timezone
import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType
from vk_api.utils import get_random_id
import json
# from models import Message
from adapters.base import Adapter

class VKAdapter(Adapter):
    channel = "vk"

    def __init__(self, token: str, group_id: int, bus, loop: asyncio.AbstractEventLoop):
        self.vk_session = vk_api.VkApi(token=token)
        self.vk = self.vk_session.get_api()
        self.group_id = group_id
        self.bus = bus
        self.loop = loop

    async def start(self) -> None:
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        longpoll = VkLongPoll(self.vk_session, group_id=self.group_id)
        for event in longpoll.listen():
            if event.type != VkEventType.MESSAGE_NEW:
                continue
            m = event
            # msg = Message(
            #     id=str(uuid.uuid4()),
            #     channel="vk",
            #     chat_id=f"vk:{m.peer_id}",
            #     user_id=f"vk:{m.from_id}",
            #     text=m.text,
            #     timestamp=datetime.now(timezone.utc),
            #     direction="in",
            #     external_id=str(m.id),
            # ) Это для sql

            direction = "in"
            if event.from_me:
                direction = "out"


            msg = {
                    "id": str(uuid.uuid4()),
                    "channel": "vk",
                    "chat_id": m.user_id,
                    "user_id": m.user_id,
                    "text": m.text,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "direction": direction,
                    "external_id": str(m.user_id),
                }


            # поток → asyncio: безопасно
            self.loop.call_soon_threadsafe(self.bus.incoming.put_nowait, msg)

    async def send(self, chat_id: str, text: str) -> None:
        peer_id = int(chat_id.split(":", 1)[1])
        await asyncio.to_thread(
            self.vk.messages.send,
            peer_id=peer_id,
            message=text,
            random_id=get_random_id(),
        )
