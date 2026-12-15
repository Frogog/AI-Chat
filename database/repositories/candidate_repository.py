from sqlalchemy import select

from database.connection import async_session
from database.models import Candidate


class CandidateRepository:

    @staticmethod
    async def get_all() -> list[Candidate]:
        async with async_session() as session:
            result = await session.execute(
                select(Candidate).order_by(Candidate.id)
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(candidate_id: int) -> Candidate | None:
        async with async_session() as session:
            return await session.get(Candidate, candidate_id)

    @staticmethod
    async def create(data: dict) -> Candidate:
        async with async_session() as session:
            candidate = Candidate(**data)

            session.add(candidate)
            await session.commit()
            await session.refresh(candidate)

            return candidate

    @staticmethod
    async def update(
        candidate_id: int,
        data: dict,
    ) -> Candidate | None:
        async with async_session() as session:
            candidate = await session.get(Candidate, candidate_id)

            if candidate is None:
                return None

            for key, value in data.items():
                setattr(candidate, key, value)

            await session.commit()
            await session.refresh(candidate)

            return candidate

    @staticmethod
    async def delete(candidate_id: int) -> bool:
        async with async_session() as session:
            candidate = await session.get(Candidate, candidate_id)

            if candidate is None:
                return False

            await session.delete(candidate)
            await session.commit()

            return True