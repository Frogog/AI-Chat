import logging
import threading
import uuid

from datetime import datetime, timezone
import asyncio
import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType
from vk_api.utils import get_random_id

from adapters.base import Adapter


logger = logging.getLogger(__name__)


class VKAdapter(Adapter):
    channel = "vk"

    def __init__(
        self,
        token: str,
        group_id: int,
        bus,
        loop: asyncio.AbstractEventLoop,
    ):
        self.vk_session = vk_api.VkApi(token=token)
        self.vk = self.vk_session.get_api()

        self.group_id = int(group_id)
        self.bus = bus
        self.loop = loop

        self._stop_event = threading.Event()
        self._thread = None

    async def start(self) -> None:
        """Запускает прослушивание сообщений VK."""

        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._listen,
            daemon=True,
        )
        self._thread.start()

        logger.info("VK adapter started")

    def _listen(self) -> None:
        """Получает сообщения через Long Poll."""

        try:
            longpoll = VkLongPoll(
                self.vk_session,
                group_id=self.group_id,
            )

            while not self._stop_event.is_set():
                events = longpoll.check()

                for event in events:
                    if self._stop_event.is_set():
                        break

                    if event.type != VkEventType.MESSAGE_NEW:
                        continue

                    m = event

                    direction = "out" if getattr(event, "from_me", False) else "in"

                    peer_id = getattr(m, "peer_id", None)
                    user_id = getattr(m, "from_id", None)

                    message_id = getattr(m, "id", None)

                    if message_id is None:
                        message_id = getattr(m, "message_id", None)

                    if user_id is None:
                        user_id = getattr(m, "user_id", None)

                    if peer_id is None:
                        peer_id = getattr(m, "user_id", None)

                    if peer_id is None or message_id is None:
                        logger.warning(
                            "VK message without peer_id or message_id"
                        )
                        continue

                    user_name = None

                    if user_id is not None and int(user_id) > 0:
                        try:
                            users = self.vk.users.get(user_ids=[user_id])

                            if users:
                                user_name = (
                                    f"{users[0]['first_name']} "
                                    f"{users[0]['last_name']}"
                                ).strip()

                        except Exception:
                            logger.exception(
                                "Не удалось получить имя пользователя VK: user_id=%s",
                                user_id,
                            )

                    msg = {
                        "id": str(uuid.uuid4()),
                        "channel": self.channel,
                        "chat_id": f"vk:{peer_id}",
                        "user_id": str(user_id) if user_id is not None else None,
                        "user_name": user_name,
                        "text": m.text or "",
                        "timestamp": datetime.now(
                            timezone.utc
                        ).isoformat(),
                        "direction": direction,
                        "external_id": str(message_id),
                    }

                    self.loop.call_soon_threadsafe(
                        self.bus.incoming.put_nowait,
                        msg,
                    )

        except Exception:
            if not self._stop_event.is_set():
                logger.exception("VK Long Poll error")

        finally:
            logger.info("VK listener stopped")

    async def send(
        self,
        chat_id: str,
        text: str,
        attachment: str = None,
    ) -> None:
        """Отправляет сообщение через VK от имени сообщества."""

        if not chat_id.startswith("vk:"):
            raise ValueError("Некорректный VK chat_id")

        peer_id = int(chat_id.split(":", 1)[1])

        await asyncio.to_thread(
            self.vk.messages.send,
            peer_id=peer_id,
            message=text,
            random_id=get_random_id(),
            attachment=attachment,
        )

    async def stop(self) -> None:
        """Останавливает прослушивание VK."""

        self._stop_event.set()

        if self._thread and self._thread.is_alive():
            await asyncio.to_thread(
                self._thread.join,
                30,
            )

        if self._thread and self._thread.is_alive():
            logger.warning("VK listener did not stop in time")
        else:
            self._thread = None

        logger.info("VK adapter stopped")
