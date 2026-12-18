from sqlalchemy import select, func
from database.connection import async_session
from database.models import Vacancy, VacancyCandidate, Candidate


class VacancyRepository:

    @staticmethod
    async def get_all():
        async with async_session() as session:
            result = await session.execute(
                select(
                    Vacancy,
                    func.count(VacancyCandidate.id).label("candidates_count"),
                )
                .outerjoin(
                    VacancyCandidate,
                    VacancyCandidate.vacancy_id == Vacancy.id,
                )
                .group_by(Vacancy.id)
                .order_by(Vacancy.id)
            )

            return [
                {
                    **vacancy.__dict__,
                    "candidates_count": candidates_count,
                }
                for vacancy, candidates_count in result.all()
            ]

    @staticmethod
    async def get_by_id(vacancy_id: int) -> Vacancy | None:
        async with async_session() as session:
            return await session.get(Vacancy, vacancy_id)

    @staticmethod
    async def get_all_candidates(vacancy_id: int):
        async with async_session() as session:
            result = await session.execute(
                select(Candidate, VacancyCandidate.status_id)
                .join(
                    VacancyCandidate,
                    VacancyCandidate.candidate_id == Candidate.id,
                )
                .where(
                    VacancyCandidate.vacancy_id == vacancy_id,
                )
                .order_by(Candidate.id)
            )

            return [
                {
                    **candidate.__dict__,
                    "status_id": status_id,
                    "vacancy_id": vacancy_id,
                }
                for candidate, status_id in result.all()
            ]


    @staticmethod
    async def get_candidates(vacancy_id: int, hr_user_id: int):
        async with async_session() as session:
            result = await session.execute(
                select(Candidate, VacancyCandidate.status_id)
                .join(
                    VacancyCandidate,
                    VacancyCandidate.candidate_id == Candidate.id,
                )
                .where(
                    VacancyCandidate.vacancy_id == vacancy_id,
                    Candidate.hr_user_id == hr_user_id,
                )
                .order_by(Candidate.id)
            )

            return [
                {
                    **candidate.__dict__,
                    "status_id": status_id,
                    "vacancy_id": vacancy_id,
                }
                for candidate, status_id in result.all()
            ]

    @staticmethod
    async def get_candidates_by_hr(vacancy_id: int, user_id: int):
        async with async_session() as session:
            result = await session.execute(
                select(Candidate, VacancyCandidate.status_id)
                .join(
                    VacancyCandidate,
                    VacancyCandidate.candidate_id == Candidate.id,
                )
                .where(VacancyCandidate.vacancy_id == vacancy_id,
                       (Candidate.hr_user_id == user_id) | (Candidate.hr_user_id.is_(None)))
                .order_by(Candidate.id)
            )

            return [
                {
                    **candidate.__dict__,
                    "status_id": status_id,
                    "vacancy_id": vacancy_id,
                }
                for candidate, status_id in result.all()
            ]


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