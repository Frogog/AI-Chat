# app/adapters/telegram.py
import asyncio
import uuid
from datetime import datetime, timezone

import aiogram
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Message as TgMessage

# from models import Message
from adapters.base import Adapter


class TelegramAdapter(Adapter):
    channel = "tg"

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
        # Ловим ЛЮБЫЕ сообщения (текст, фото, стикеры и т.д.)
        @self.dp.message(F.text | F.photo | F.sticker | F.document)
        async def on_message(message: TgMessage) -> None:
            # Игнорируем сообщения от самого бота (защита от петли)
            if message.from_user and message.from_user.is_bot:
                return

            # msg = Message(
            #     id=str(uuid.uuid4()),
            #     channel="tg",
            #     chat_id=message.chat.id,
            #     user_id=message.from_user.id if message.from_user else "unknown",
            #     user_name=message.from_user.full_name if message.from_user else None,
            #     text=message.text or message.caption or f"[{message.content_type}]",
            #     timestamp=datetime.now(timezone.utc),
            #     direction="in",
            #     external_id=str(message.message_id),
            # )


            msg = {
                    "id": str(uuid.uuid4()),
                    "channel": self.channel,
                    "chat_id": message.chat.id,
                    "user_id": message.from_user.id if message.from_user else "unknown",
                    "user_name": message.from_user.full_name if message.from_user else None,
                    "text": message.text or message.caption or f"[{message.content_type}]",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "direction": "in",
                    "external_id": str(message.message_id),
                }

            await self.bus.incoming.put(msg)

    async def start(self) -> None:
        # start_polling блокирует поток, поэтому запускаем как задачу
        self._polling_task = asyncio.create_task(
            self.dp.start_polling(self.bot)
        )

    async def stop(self) -> None:
        await self.dp.stop_polling()
        if self._polling_task:
            self._polling_task.cancel()
        await self.bot.session.close()

    async def send(self, chat_id: str, text: str) -> None:
        await self.bot.send_message(chat_id=chat_id, text=text)

