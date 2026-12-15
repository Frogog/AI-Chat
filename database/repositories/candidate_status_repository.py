from sqlalchemy import select

from database.connection import async_session
from database.models import CandidateStatus


class CandidateStatusRepository:

    @staticmethod
    async def get_all() -> list[CandidateStatus]:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateStatus).order_by(CandidateStatus.id)
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(status_id: int) -> CandidateStatus | None:
        async with async_session() as session:
            return await session.get(CandidateStatus, status_id)