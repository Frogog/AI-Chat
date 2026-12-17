from sqlalchemy import select, update, func

from database.models.message import Message
from database.connection import async_session
from database.models.candidate_reply_draft import CandidateReplyDraft

class MessageRepository:

    @staticmethod
    async def get_by_candidate(candidate_id: int) -> list[Message]:
        async with async_session() as session:
            result = await session.execute(
                select(Message)
                .where(Message.candidate_id == candidate_id)
                .order_by(Message.sent_at)
            )
            return list(result.scalars().all())

    @staticmethod
    async def mark_candidate_messages_as_read(
        candidate_id: int,
    ) -> int:
        """Помечает все входящие сообщения кандидата прочитанными."""

        async with async_session() as session:
            result = await session.execute(
                update(Message)
                .where(
                    Message.candidate_id == candidate_id,
                    Message.sender == "candidate",
                    Message.is_read == False,
                )
                .values(is_read=True)
            )

            await session.commit()
            return result.rowcount

    @staticmethod
    async def count_unread_by_candidate(candidate_id: int) -> int:
        """Возвращает количество непрочитанных сообщений кандидата."""

        async with async_session() as session:
            result = await session.execute(
                select(func.count(Message.id))
                .where(
                    Message.candidate_id == candidate_id,
                    Message.sender == "candidate",
                    Message.is_read == False,
                )
            )

            return result.scalar_one()

    @staticmethod
    async def get_incoming() -> list[Message]:
        async with async_session() as session:
            result = await session.execute(
                select(Message)
                .where(
                    Message.candidate_id.is_(None),
                    Message.sender == "candidate",
                )
                .order_by(Message.sent_at)
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(message_id: int) -> Message | None:
        async with async_session() as session:
            return await session.get(Message, message_id)

    @staticmethod
    async def get_by_external_id(
            channel: str,
            chat_id: str,
            external_id: str,
    ) -> Message | None:
        async with async_session() as session:
            result = await session.execute(
                select(Message).where(
                    Message.channel == channel,
                    Message.chat_id == chat_id,
                    Message.external_id == external_id,
                )
            )
            return result.scalar_one_or_none()

    @staticmethod
    async def get_by_dialog(
            channel: str,
            chat_id: str,
    ) -> list[Message]:
        """Все сообщения диалога, отсортированные по времени."""
        async with async_session() as session:
            result = await session.execute(
                select(Message)
                .where(
                    Message.channel == channel,
                    Message.chat_id == chat_id,
                )
                .order_by(Message.sent_at)
            )
            return list(result.scalars().all())

    @staticmethod
    async def assign_dialog_to_candidate(
            channel: str,
            chat_id: str,
            candidate_id: int,
    ) -> int:
        """Проставляет candidate_id всем сообщениям диалога.

        Возвращает количество обновлённых записей.
        """
        async with async_session() as session:
            result = await session.execute(
                update(Message)
                .where(
                    Message.channel == channel,
                    Message.chat_id == chat_id,
                )
                .values(candidate_id=candidate_id)
            )
            await session.commit()
            return result.rowcount



    @staticmethod
    async def create(data: dict) -> Message:
        async with async_session() as session:
            message = Message(**data)
            session.add(message)
            await session.commit()
            await session.refresh(message)
            return message



class CandidateReplyDraftRepository:

    @staticmethod
    async def get_by_candidate(
        candidate_id: int,
    ) -> CandidateReplyDraft | None:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateReplyDraft).where(
                    CandidateReplyDraft.candidate_id == candidate_id
                )
            )
            return result.scalar_one_or_none()

    @staticmethod
    async def save(
        candidate_id: int,
        hr_user_id: int,
        content: str,
    ) -> CandidateReplyDraft:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateReplyDraft).where(
                    CandidateReplyDraft.candidate_id == candidate_id
                )
            )

            draft = result.scalar_one_or_none()

            if draft is None:
                draft = CandidateReplyDraft(
                    candidate_id=candidate_id,
                    hr_user_id=hr_user_id,
                    content=content,
                )
                session.add(draft)
            else:
                draft.hr_user_id = hr_user_id
                draft.content = content

            await session.commit()
            await session.refresh(draft)

            return draft

    @staticmethod
    async def delete_by_candidate(candidate_id: int) -> None:
        async with async_session() as session:
            draft = await session.execute(
                select(CandidateReplyDraft).where(
                    CandidateReplyDraft.candidate_id == candidate_id
                )
            )

            draft = draft.scalar_one_or_none()

            if draft is not None:
                await session.delete(draft)
                await session.commit()
