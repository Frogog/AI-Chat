from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from api.routes.currentUser import get_current_user
from database.connection import async_session
from database.models import Candidate, Vacancy, User, VacancyCandidate, Message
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
async def pending_candidates(current_user=Depends(require_hr_director)):
    """
    Возвращает кандидатов, на сообщения которых рекрутер
    не отвечал более 5 дней.

    Логика запроса:
    - у кандидата есть назначенный рекрутер (candidates.hr_user_id);
    - последнее сообщение в переписке отправлено кандидатом
      (sender='candidate'), а не рекрутером;
    - с последнего сообщения прошло больше 5 дней.

    Кандидат может быть привязан к нескольким вакансиям, поэтому
    строки дедуплицируются по candidate_id (остаётся первая вакансия).
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=5)

    # Фактическое последнее сообщение переписки:
    # отправитель и время берутся из таблицы messages,
    # а не из поля-кэша candidates.last_message_at.
    last_message_sender = (
        select(Message.sender)
        .where(Message.candidate_id == Candidate.id)
        .order_by(Message.sent_at.desc(), Message.id.desc())
        .limit(1)
        .scalar_subquery()
    )

    last_message_time = (
        select(Message.sent_at)
        .where(Message.candidate_id == Candidate.id)
        .order_by(Message.sent_at.desc(), Message.id.desc())
        .limit(1)
        .scalar_subquery()
    )

    stmt = (
        select(
            Candidate.id.label("candidate_id"),
            Candidate.name.label("candidate_name"),
            Vacancy.title.label("vacancy_title"),
            User.id.label("recruiter_id"),
            User.username.label("recruiter_name"),
            last_message_time.label("last_message_at"),
        )
        .join(VacancyCandidate, Candidate.id == VacancyCandidate.candidate_id)
        .join(Vacancy, Vacancy.id == VacancyCandidate.vacancy_id)
        .join(User, User.id == Candidate.hr_user_id)
        .where(
            last_message_time.isnot(None),
            last_message_time < cutoff,
            last_message_sender == "candidate",
        )
        .order_by(last_message_time.asc(), VacancyCandidate.id.asc())
    )

    async with async_session() as session:
        result = await session.execute(stmt)
        rows = result.mappings().all()

    # Дедупликация по кандидату: при нескольких вакансиях
    # оставляем одну карточку (первую по порядку).
    seen_candidate_ids = set()
    items = []

    for row in rows:
        candidate_id = row["candidate_id"]

        if candidate_id in seen_candidate_ids:
            continue

        seen_candidate_ids.add(candidate_id)

        items.append({
            "candidate": {
                "id": candidate_id,
                "name": row["candidate_name"],
                "last_message_at": row["last_message_at"],
            },
            "vacancy_title": row["vacancy_title"],
            "recruiter": {
                "id": row["recruiter_id"],
                "name": row["recruiter_name"],
            },
            "last_activity_at": row["last_message_at"],
            "history_url": f"/?candidate={candidate_id}",
        })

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

    await CandidateRepository.update(
        candidate.id,
        {"hr_user_id": payload.new_recruiter_id},
    )

    return {"ok": True}