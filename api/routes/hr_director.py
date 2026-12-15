from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from api.routes.currentUser import get_current_user
from database.connection import async_session
from database.models  import Candidate, Vacancy, User
from database.models import VacancyCandidate
from database.repositories import CandidateRepository, UserRepository

router = APIRouter(
    prefix="/api/hr-director",
    tags=["hr-director"],
)

class ReassignPayload(BaseModel):
    candidate_id: int
    new_recruiter_id: int



async def require_hr_director(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role_id != 2:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ разрешен только HR-директору"
        )
    return current_user


@router.get("/pending-candidates")
# async def pending_candidates(current_user=Depends(require_hr_director)):
async def pending_candidates(current_user=Depends(require_hr_director)):
    """
    Возвращает кандидатов, на сообщения которых рекрутер
    не отвечал более 5 дней.

    Логика запроса (пример на SQL):
    - у кандидата есть назначенный recruiter_id
    - последнее сообщение в переписке — от кандидата (sender='candidate')
    - с этого сообщения прошло больше 5 дней
    - на него до сих пор нет ответа HR
    """
    # rows = await db.fetch_all("""
    #     SELECT
    #         c.id            AS candidate_id,
    #         c.name          AS candidate_name,
    #         v.title         AS vacancy_title,
    #         r.id            AS recruiter_id,
    #         r.username      AS recruiter_name,
    #         c.last_message_at
    #     FROM candidates c
    #     JOIN vacancies v ON v.id = c.vacancy_id
    #     JOIN users     r ON r.id = c.recruiter_id
    #     WHERE c.last_message_at IS NOT NULL
    #       AND c.last_message_at < NOW() - INTERVAL '5 days'
    #       AND c.last_message_sender = 'candidate'
    #     ORDER BY c.last_message_at ASC
    # """)


    cutoff = datetime.now(timezone.utc) - timedelta(days=5)

    stmt = (
        select(
            Candidate.id.label("candidate_id"),
            Candidate.name.label("candidate_name"),
            Vacancy.title.label("vacancy_title"),
            User.id.label("recruiter_id"),
            User.username.label("recruiter_name"),
            Candidate.last_message_at,
        )
        .join(VacancyCandidate, Candidate.id == VacancyCandidate.candidate_id)
        .join(Vacancy, Vacancy.id == VacancyCandidate.vacancy_id)
        .join(User, User.id == Candidate.hr_user_id)
        .where(
            Candidate.last_message_at.isnot(None),
            Candidate.last_message_at < cutoff,
        )
        .order_by(Candidate.last_message_at.asc())
    )


    async with async_session() as session:
        result = await session.execute(stmt)
        rows = result.mappings().all()

    # return [dict(row) for row in rows]

    items = [
        {
            "candidate": {
                "id": row["candidate_id"],
                "name": row["candidate_name"],
                "last_message_at": row["last_message_at"],
            },
            "vacancy_title": row["vacancy_title"],
            "recruiter": {
                "id": row["recruiter_id"],
                "name": row["recruiter_name"],
            },
            "last_activity_at": row["last_message_at"],
            # history_url можно не возвращать — фронт сам соберёт
            "history_url": f"/?candidate={row['candidate_id']}",
        }
        for row in rows
    ]

    return {"items": items}


@router.get("/recruiters")
async def list_recruiters(current_user=Depends(require_hr_director)):
    """Список всех активных рекрутеров, которым можно передать кандидата."""
    stmt = (select(
        User.id,
        User.username.label("name"),
    )
    .where(User.role_id == 1)
    .order_by(User.username.asc()))

    async with async_session() as session:
        result = await session.execute(stmt)
        rows = result.mappings().all()

    return {"recruiters": [dict(r) for r in rows]}


@router.post("/reassign")
async def reassign_candidate(
    payload: ReassignPayload,
    current_user=Depends(require_hr_director),
):

    # Проверяем, что кандидат существует
    candidate = await CandidateRepository.get_by_id(payload.candidate_id)
    if candidate is None:
        raise HTTPException(404, "Кандидат не найден")


    # Проверяем, что новый рекрутер существует и это рекрутер
    async with async_session() as session:
        new_recruiter = await session.scalar(
            select(User).where(
                User.id == payload.new_recruiter_id,
                User.role_id == 1,
            )
        )
    if new_recruiter is None:
        raise HTTPException(400, "Новый рекрутер не найден")

    old_recruiter_id = candidate.hr_user_id
    candidate.hr_user_id = payload.new_recruiter_id

    await CandidateRepository.update(candidate.id, {"hr_user_id": payload.new_recruiter_id})


    return {"ok": True}