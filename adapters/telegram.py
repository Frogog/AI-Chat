import asyncio
import logging
import uuid
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Message as TgMessage

from adapters.base import Adapter

logger = logging.getLogger(__name__)


class TelegramAdapter(Adapter):
    channel = "telegram"

    def __init__(self, token: str, bus):
        self.bot = Bot(
            token=token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        self.dp = Dispatcher()
        self.bus = bus
        self._polling_task: asyncio.Task | None = None

        self._register_handlers()

    def _register_handlers(self) -> None:

        @self.dp.message(F.text | F.photo | F.sticker | F.document)
        async def on_message(message: TgMessage) -> None:
            # Игнорируем сообщения от ботов
            if message.from_user and message.from_user.is_bot:
                return

            msg = {
                "id": str(uuid.uuid4()),
                "channel": self.channel,
                "chat_id": str(message.chat.id),
                "user_id": (
                    str(message.from_user.id)
                    if message.from_user
                    else "unknown"
                ),
                "user_name": (
                    message.from_user.full_name
                    if message.from_user
                    else None
                ),
                "text": (
                    message.text
                    or message.caption
                    or f"[{message.content_type}]"
                ),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "direction": "in",
                "external_id": str(message.message_id),
            }

            await self.bus.incoming.put(msg)

            logger.info(
                "Получено сообщение Telegram: chat_id=%s",
                message.chat.id,
            )

    async def start(self) -> None:
        if self._polling_task and not self._polling_task.done():
            return

        self._polling_task = asyncio.create_task(
            self.dp.start_polling(self.bot)
        )

        logger.info("Telegram adapter started")

    async def stop(self) -> None:
        if self._polling_task:
            await self.dp.stop_polling()

            try:
                await self._polling_task
            except asyncio.CancelledError:
                pass

            self._polling_task = None

        await self.bot.session.close()
        logger.info("Telegram adapter stopped")

    async def send(self, chat_id: str, text: str) -> None:
        await self.bot.send_message(
            chat_id=int(chat_id),
            text=text,
        )
