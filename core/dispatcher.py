"""Диспетчер входящих сообщений внешних каналов."""

import asyncio
import logging

from datetime import datetime, timezone

from database.repositories import (
    CandidateChannelRepository,
    MessageRepository,
    CandidateRepository,
    VacancyCandidateRepository,
)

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

        # Таймеры автоматической генерации: candidate_id -> asyncio.Task
        self._generation_tasks: dict[int, asyncio.Task] = {}
        # Функция автоматической генерации ответа из app.py.
        self.generate_reply_callback = None

    async def start(self):
        """Запускает обработку входящей очереди."""

        if self._task and not self._task.done():
            return

        self._task = asyncio.create_task(self._run())
        logger.info("Dispatcher started")


    async def stop(self):
        """Останавливает обработку очереди и таймеры генерации."""

        # Отменяем все ожидающие таймеры генерации.
        generation_tasks = list(self._generation_tasks.values())

        for task in generation_tasks:
            task.cancel()

        self._generation_tasks.clear()

        if generation_tasks:
            await asyncio.gather(
                *generation_tasks,
                return_exceptions=True,
            )

        # Останавливаем основную задачу Dispatcher.
        if self._task and not self._task.done():
            self._task.cancel()

            try:
                await self._task
            except asyncio.CancelledError:
                pass

        self._task = None

        logger.info("Dispatcher stopped")


    def schedule_reply_generation(self, candidate_id: int):
        """Перезапускает таймер автоматической генерации ответа."""

        # Отменяем предыдущий таймер этого кандидата.
        old_task = self._generation_tasks.get(candidate_id)

        if old_task and not old_task.done():
            old_task.cancel()

        # Запускаем новый таймер.
        self._generation_tasks[candidate_id] = asyncio.create_task(
            self._delayed_reply_generation(candidate_id)
        )


    async def _delayed_reply_generation(self, candidate_id: int):
        """Запускает генерацию ответа после 10 секунд тишины."""

        current_task = asyncio.current_task()

        try:
            await asyncio.sleep(10)

            logger.info(
                "Запускаем автоматическую генерацию ответа: candidate_id=%s",
                candidate_id,
            )

            if self.generate_reply_callback is None:
                logger.warning(
                    "Функция автоматической генерации не подключена"
                )
                return

            await self.generate_reply_callback(candidate_id)

        except asyncio.CancelledError:
            logger.info(
                "Таймер генерации отменён: candidate_id=%s",
                candidate_id,
            )
            raise

        except Exception:
            logger.exception(
                "Ошибка автоматической генерации ответа: candidate_id=%s",
                candidate_id,
            )

        finally:
            # Удаляем задачу, только если в словаре всё ещё она.
            if self._generation_tasks.get(candidate_id) is current_task:
                self._generation_tasks.pop(candidate_id, None)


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

        # Отправляем уведомление нужному HR.
        if candidate_id is not None:
            candidate = await CandidateRepository.get_by_id(candidate_id)
        else:
            candidate = None

        if candidate is not None and candidate.hr_user_id is not None:

            # Проверяем, назначен ли кандидат на вакансию.
            relations = await VacancyCandidateRepository.get_by_candidate(
                candidate_id
            )

            # Автогенерация разрешена только для назначенных кандидатов.
            if relations:
                self.schedule_reply_generation(candidate_id)

            # Кандидат закреплён за рекрутером:
            # уведомляем только его.
            await self.ws_manager.send_to_hr(
                candidate.hr_user_id,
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
        else:
            # Новый или ещё не закреплённый кандидат:
            # обновляем общий Inbox у всех HR.
            await self.ws_manager.broadcast_all({
                "type": "inbox_updated",
            })
