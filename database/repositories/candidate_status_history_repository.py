from sqlalchemy import select

from database.connection import async_session
from database.models import CandidateStatusHistory
from datetime import datetime, timezone


class CandidateStatusHistoryRepository:

    @staticmethod
    async def get_all() -> list[CandidateStatusHistory]:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateStatusHistory).order_by(CandidateStatusHistory.id)
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(status_id: int) -> CandidateStatusHistory | None:
        async with async_session() as session:
            return await session.get(CandidateStatusHistory, status_id)

    @staticmethod
    async def get_by_candidate(
        candidate_id: int,
        vacancy_id: int | None = None,
    ) -> list[CandidateStatusHistory]:
        async with async_session() as session:
            query = select(CandidateStatusHistory).where(
                CandidateStatusHistory.candidate_id == candidate_id
            )

            if vacancy_id is not None:
                query = query.where(
                    CandidateStatusHistory.vacancy_id == vacancy_id
                )

            result = await session.execute(
                query.order_by(CandidateStatusHistory.time.desc())
            )
            return list(result.scalars().all())

    @staticmethod
    async def get_candidate_last_status(
        candidate_id: int,
        vacancy_id: int | None = None,
    ) -> CandidateStatusHistory | None:
        async with async_session() as session:
            query = select(CandidateStatusHistory).where(
                CandidateStatusHistory.candidate_id == candidate_id
            )

            if vacancy_id is not None:
                query = query.where(
                    CandidateStatusHistory.vacancy_id == vacancy_id
                )

            result = await session.execute(
                query.order_by(
                    CandidateStatusHistory.time.desc(),
                    CandidateStatusHistory.id.desc(),  # тайбрейкер
                )
                .limit(1)
            )
            return result.scalar_one_or_none()


    @staticmethod
    async def add(
        candidate_id: int,
        vacancy_id: int,
        status_id: int,
        time,
    ) -> CandidateStatusHistory:
        async with async_session() as session:
            if time is None:
                time = datetime.now(timezone.utc)

            status_history = CandidateStatusHistory(
                candidate_id=candidate_id,
                vacancy_id=vacancy_id,
                status_id=status_id,
                time=time,
            )

            session.add(status_history)
            await session.commit()
            await session.refresh(status_history)

            return status_history
