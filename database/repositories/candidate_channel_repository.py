from sqlalchemy import select

from database.connection import async_session
from database.models import CandidateChannel


class CandidateChannelRepository:

    @staticmethod
    async def get_by_candidate(candidate_id: int) -> list[CandidateChannel]:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateChannel).where(
                    CandidateChannel.candidate_id == candidate_id
                )
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_external_id(
        channel: str,
        chat_id: str,
    ) -> CandidateChannel | None:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateChannel).where(
                    CandidateChannel.channel == channel,
                    CandidateChannel.chat_id == chat_id,
                )
            )
            return result.scalar_one_or_none()

    @staticmethod
    async def get_by_candidate_and_channel(
            candidate_id: int,
            channel: str,
    ) -> list[CandidateChannel]:
        """Все привязки кандидата в указанном канале."""
        async with async_session() as session:
            result = await session.execute(
                select(CandidateChannel).where(
                    CandidateChannel.candidate_id == candidate_id,
                    CandidateChannel.channel == channel,
                )
            )
            return list(result.scalars().all())

    @staticmethod
    async def add(
        candidate_id: int,
        channel: str,
        chat_id: str,
    ) -> CandidateChannel:
        async with async_session() as session:
            candidate_channel = CandidateChannel(
                candidate_id=candidate_id,
                channel=channel,
                chat_id=chat_id,
            )

            session.add(candidate_channel)
            await session.commit()
            await session.refresh(candidate_channel)

            return candidate_channel

    @staticmethod
    async def remove(channel_id: int) -> bool:
        async with async_session() as session:
            candidate_channel = await session.get(
                CandidateChannel,
                channel_id,
            )

            if candidate_channel is None:
                return False

            await session.delete(candidate_channel)
            await session.commit()

            return True