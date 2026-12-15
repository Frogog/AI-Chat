from sqlalchemy import select

from database.connection import async_session
from database.models import VacancyCandidate


class VacancyCandidateRepository:

    @staticmethod
    async def get_by_vacancy(vacancy_id: int) -> list[VacancyCandidate]:
        async with async_session() as session:
            result = await session.execute(
                select(VacancyCandidate).where(
                    VacancyCandidate.vacancy_id == vacancy_id
                )
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_candidate(candidate_id: int) -> list[VacancyCandidate]:
        async with async_session() as session:
            result = await session.execute(
                select(VacancyCandidate).where(
                    VacancyCandidate.candidate_id == candidate_id
                )
            )
            return list(result.scalars().all())

    @staticmethod
    async def add(
        vacancy_id: int,
        candidate_id: int,
    ) -> VacancyCandidate:
        async with async_session() as session:
            relation = VacancyCandidate(
                vacancy_id=vacancy_id,
                candidate_id=candidate_id,
            )

            session.add(relation)
            await session.commit()
            await session.refresh(relation)

            return relation

    @staticmethod
    async def remove(
        vacancy_id: int,
        candidate_id: int,
    ) -> bool:
        async with async_session() as session:
            result = await session.execute(
                select(VacancyCandidate).where(
                    VacancyCandidate.vacancy_id == vacancy_id,
                    VacancyCandidate.candidate_id == candidate_id,
                )
            )

            relation = result.scalar_one_or_none()

            if relation is None:
                return False

            await session.delete(relation)
            await session.commit()

            return True