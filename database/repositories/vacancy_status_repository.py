from sqlalchemy import select

from database.connection import async_session
from database.models import VacancyStatus


class VacancyStatusRepository:

    @staticmethod
    async def get_all() -> list[VacancyStatus]:
        async with async_session() as session:
            result = await session.execute(
                select(VacancyStatus).order_by(VacancyStatus.id)
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(status_id: int) -> VacancyStatus | None:
        async with async_session() as session:
            return await session.get(VacancyStatus, status_id)