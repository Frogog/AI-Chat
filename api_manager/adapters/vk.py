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
                    "channel": self.channel,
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

    async def send_message(self, peer_id: int, text: str, attachment: str = None, keyboard: str = None) -> int | None:
        """
        Отправляет сообщение от имени сообщества.

        :param vk:         объект API (результат vk_session.get_api())
        :param peer_id:    ID получателя (user_id для личных сообщений или peer_id для беседы)
        :param text:       текст сообщения
        :param attachment: вложения, например "photo123_456,doc789_012" (опционально)
        :param keyboard:   JSON-клавиатура (опционально)
        :return:           message_id отправленного сообщения или None при ошибке
        """
        try:
            response = await asyncio.to_thread(
                 self.vk.messages.send(
                     user_id=peer_id,
                     #peer_id=peer_id,
                     message=text,
                     random_id=get_random_id(),  # обязателен во избежание дублей
                     attachment=attachment,
                   # keyboard=keyboard,
                ))

            return response  # vk_api возвращает message_id (int)
        except vk_api.exceptions.ApiError as e:
            print(f"[VK API] Ошибка отправки peer_id={peer_id}: {e}")
            return None
        except Exception as e:
            print(f"[Ошибка] Не удалось отправить сообщение: {e}")
            return None
