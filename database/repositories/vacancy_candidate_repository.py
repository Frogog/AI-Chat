from datetime import datetime

from sqlalchemy import select

from database.connection import async_session
from database.models import VacancyCandidate, Vacancy, Candidate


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
    async def get_by_candidate_full(candidate_id: int):
        async with async_session() as session:
            result = await session.execute(
                select(
                    VacancyCandidate.vacancy_id,
                    VacancyCandidate.applied_at,
                    VacancyCandidate.status_id,
                    Vacancy.title,
                    Vacancy.status_id.label("vacancy_status_id"),
                    Candidate.name,
                )
                .join(Candidate, VacancyCandidate.candidate_id == Candidate.id)
                .join(Vacancy, VacancyCandidate.vacancy_id == Vacancy.id)
                .where(VacancyCandidate.candidate_id == candidate_id)
            )
            return list(result.mappings().all())

    @staticmethod
    async def get_by_pair(
        candidate_id: int,
        vacancy_id: int,
    ) -> VacancyCandidate | None:
        async with async_session() as session:
            result = await session.execute(
                select(VacancyCandidate).where(
                    VacancyCandidate.candidate_id == candidate_id,
                    VacancyCandidate.vacancy_id == vacancy_id,
                )
            )
            return result.scalar_one_or_none()

    @staticmethod
    async def add(
        vacancy_id: int,
        candidate_id: int,
        status_id: int,
        applied_at: datetime,
    ) -> VacancyCandidate:
        async with async_session() as session:
            relation = VacancyCandidate(
                vacancy_id=vacancy_id,
                candidate_id=candidate_id,
                status_id=status_id,
                applied_at=applied_at
            )

            session.add(relation)
            await session.commit()
            await session.refresh(relation)

            return relation

    @staticmethod
    async def update_status(
        candidate_id: int,
        vacancy_id: int,
        status_id: int,
    ) -> VacancyCandidate | None:
        async with async_session() as session:
            result = await session.execute(
                select(VacancyCandidate).where(
                    VacancyCandidate.candidate_id == candidate_id,
                    VacancyCandidate.vacancy_id == vacancy_id,
                )
            )

            relation = result.scalar_one_or_none()

            if relation is None:
                return None

            relation.status_id = status_id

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