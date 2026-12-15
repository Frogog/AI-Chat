"""Диспетчер входящих сообщений внешних каналов."""

import asyncio
import logging

from datetime import datetime, timezone

from database.repositories import CandidateChannelRepository, MessageRepository, CandidateRepository

logger = logging.getLogger(__name__)


class Dispatcher:
    """Обрабатывает входящие сообщения из очереди Bus."""

    def __init__(
        self,
        bus,
        ws_manager,
        read_collection,
        write_collection,
        find_channel_link,
        find_candidate,
        messages_file,
        candidates_file,
        data_lock,
    ):
        self.bus = bus
        self.ws_manager = ws_manager
        self.read_collection = read_collection
        self.write_collection = write_collection
        self.find_channel_link = find_channel_link
        self.find_candidate = find_candidate

        self.messages_file = messages_file
        self.candidates_file = candidates_file
        self.data_lock = data_lock

        self._task = None

    async def start(self):
        """Запускает обработку входящей очереди."""

        if self._task and not self._task.done():
            return

        self._task = asyncio.create_task(self._run())
        logger.info("Dispatcher started")

    async def stop(self):
        """Останавливает обработку очереди."""

        if not self._task:
            return

        self._task.cancel()

        try:
            await self._task
        except asyncio.CancelledError:
            pass

        self._task = None
        logger.info("Dispatcher stopped")

    async def _run(self):
        """Постоянно обрабатывает входящие сообщения."""

        while True:
            message = await self.bus.incoming.get()

            try:
                await self.process_message(message)

            except Exception:
                logger.exception(
                    "Ошибка обработки входящего сообщения"
                )

            finally:
                self.bus.incoming.task_done()


    async def process_message(self, message: dict):
        """Преобразует сообщение канала и сохраняет его в БД."""

        if message.get("direction") != "in":
            return

        channel = message.get("channel")
        chat_id = message.get("chat_id")
        external_id = message.get("external_id")

        content = (message.get("text") or "").strip()

        if not channel or not chat_id:
            logger.warning(
                "Входящее сообщение без channel или chat_id"
            )
            return

        if not content:
            logger.info("Пропущено пустое входящее сообщение")
            return

        # Привязка канала к кандидату
        link = await CandidateChannelRepository.get_by_external_id(
            channel,
            chat_id,
        )
        candidate_id = link.candidate_id if link is not None else None

        # Проверка дубликата по external_id
        external_id_str = (
            str(external_id) if external_id is not None else None
        )
        if external_id_str is not None:
            duplicate = await MessageRepository.get_by_external_id(
                channel,
                chat_id,
                external_id_str,
            )
            if duplicate is not None:
                logger.info(
                    "Повторное сообщение пропущено: %s",
                    external_id,
                )
                return

        # Время сообщения
        timestamp = message.get("timestamp")
        if timestamp:
            if isinstance(timestamp, str):
                sent_at = datetime.fromisoformat(
                    timestamp.replace("Z", "+00:00")
                )
            else:
                sent_at = timestamp
        else:
            sent_at = datetime.now(timezone.utc)

        # Сохраняем сообщение в БД
        new_message = await MessageRepository.create({
            "candidate_id": candidate_id,
            "sender": "candidate",
            "channel": channel,
            "chat_id": chat_id,
            "user_id": message.get("user_id"),
            "user_name": message.get("user_name"),
            "external_id": external_id_str,
            "content": content,
            "sent_at": sent_at,
        })

        # Обновляем дату последнего сообщения, если диалог привязан
        if candidate_id is not None:
            await CandidateRepository.update(
                candidate_id,
                {"last_message_at": sent_at},
            )

        logger.info(
            "Сообщение сохранено: channel=%s, chat_id=%s, candidate_id=%s",
            channel,
            chat_id,
            candidate_id,
        )

        # Рассылка по WebSocket (только если диалог привязан к кандидату)
        if candidate_id is not None:
            await self.ws_manager.broadcast(
                candidate_id,
                {
                    "type": "new_message",
                    "message": {
                        "id": new_message.id,
                        "candidate_id": new_message.candidate_id,
                        "sender": new_message.sender,
                        "channel": new_message.channel,
                        "chat_id": new_message.chat_id,
                        "user_id": new_message.user_id,
                        "user_name": new_message.user_name,
                        "content": new_message.content,
                        "sent_at": new_message.sent_at.isoformat().replace(
                            "+00:00", "Z"
                        ),
                    },
                },
            )

    #
    # async def process_message(self, message: dict):
    #     """Преобразует сообщение канала и сохраняет его в JSON."""
    #
    #     if message.get("direction") != "in":
    #         return
    #
    #     channel = message.get("channel")
    #     chat_id = message.get("chat_id")
    #     external_id = message.get("external_id")
    #
    #     content = (message.get("text") or "").strip()
    #
    #     if not channel or not chat_id:
    #         logger.warning(
    #             "Входящее сообщение без channel или chat_id"
    #         )
    #         return
    #
    #     if not content:
    #         logger.info("Пропущено пустое входящее сообщение")
    #         return
    #
    #     with self.data_lock:
    #         messages = self.read_collection(
    #             self.messages_file,
    #             "messages",
    #         )
    #
    #         # Проверяем, не было ли сообщение уже сохранено.
    #         if external_id is not None:
    #             duplicate = any(
    #                 item.get("channel") == channel
    #                 and item.get("chat_id") == chat_id
    #                 and item.get("external_id") == str(external_id)
    #                 for item in messages
    #             )
    #
    #             if duplicate:
    #                 logger.info(
    #                     "Повторное сообщение пропущено: %s",
    #                     external_id,
    #                 )
    #                 return
    #
    #         link = self.find_channel_link(
    #             channel,
    #             chat_id,
    #         )
    #
    #         candidate_id = (
    #             link.get("candidate_id")
    #             if link is not None
    #             else None
    #         )
    #
    #         timestamp = message.get("timestamp")
    #
    #         if not timestamp:
    #             timestamp = (
    #                 datetime.now(timezone.utc)
    #                 .isoformat()
    #                 .replace("+00:00", "Z")
    #             )
    #
    #         new_id = max(
    #             (
    #                 item["id"]
    #                 for item in messages
    #                 if isinstance(item.get("id"), int)
    #             ),
    #             default=0,
    #         ) + 1
    #
    #         new_message = {
    #             "id": new_id,
    #             "candidate_id": candidate_id,
    #             "sender": "candidate",
    #             "channel": channel,
    #             "chat_id": chat_id,
    #             "user_id": message.get("user_id"),
    #             "user_name": message.get("user_name"),
    #             "external_id": (
    #                 str(external_id)
    #                 if external_id is not None
    #                 else None
    #             ),
    #             "content": content,
    #             "sent_at": timestamp,
    #         }
    #
    #         messages.append(new_message)
    #
    #         self.write_collection(
    #             self.messages_file,
    #             "messages",
    #             messages,
    #         )
    #
    #         # Обновляем дату последнего сообщения,
    #         # только если диалог уже привязан к кандидату.
    #         if candidate_id is not None:
    #             candidates = self.read_collection(
    #                 self.candidates_file,
    #                 "candidates",
    #             )
    #
    #             candidate = self.find_candidate(
    #                 candidates,
    #                 candidate_id,
    #             )
    #
    #             if candidate is not None:
    #                 candidate["last_message_at"] = timestamp
    #
    #                 self.write_collection(
    #                     self.candidates_file,
    #                     "candidates",
    #                     candidates,
    #                 )
    #
    #         logger.info(
    #             "Сообщение сохранено: channel=%s, chat_id=%s, candidate_id=%s",
    #             channel,
    #             chat_id,
    #             candidate_id,
    #         )
    #     # Здесь заканчивается with self.data_lock
    #
    #     if candidate_id is not None:
    #         await self.ws_manager.broadcast(
    #             candidate_id,
    #             {
    #                 "type": "new_message",
    #                 "message": {
    #                     "id": new_message["id"],
    #                     "candidate_id": new_message["candidate_id"],
    #                     "sender": new_message["sender"],
    #                     "channel": new_message["channel"],
    #                     "chat_id": new_message["chat_id"],
    #                     "user_id": new_message["user_id"],
    #                     "user_name": new_message["user_name"],
    #                     "content": new_message["content"],
    #                     "sent_at": new_message["sent_at"],
    #                 },
    #             },
    #         )