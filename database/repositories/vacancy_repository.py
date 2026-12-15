from sqlalchemy import select

from database.connection import async_session
from database.models import Vacancy


class VacancyRepository:

    @staticmethod
    async def get_all() -> list[Vacancy]:
        async with async_session() as session:
            result = await session.execute(
                select(Vacancy).order_by(Vacancy.id)
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(vacancy_id: int) -> Vacancy | None:
        async with async_session() as session:
            return await session.get(Vacancy, vacancy_id)

    @staticmethod
    async def create(data: dict) -> Vacancy:
        async with async_session() as session:
            vacancy = Vacancy(**data)

            session.add(vacancy)
            await session.commit()
            await session.refresh(vacancy)

            return vacancy

    @staticmethod
    async def update(vacancy_id: int, data: dict) -> Vacancy | None:
        async with async_session() as session:
            vacancy = await session.get(Vacancy, vacancy_id)

            if vacancy is None:
                return None

            for key, value in data.items():
                setattr(vacancy, key, value)

            await session.commit()
            await session.refresh(vacancy)

            return vacancy

    @staticmethod
    async def delete(vacancy_id: int) -> bool:
        async with async_session() as session:
            vacancy = await session.get(Vacancy, vacancy_id)

            if vacancy is None:
                return False

            await session.delete(vacancy)
            await session.commit()

            return True