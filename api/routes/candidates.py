from fastapi import APIRouter, HTTPException, status
from datetime import datetime, timezone

from api.schemas.vacancy import VacancyResponse, VacancyCreate, VacancyCandidateCreate
from database.repositories import VacancyRepository, CandidateStatusHistoryRepository,VacancyCandidateRepository
from database.repositories import CandidateRepository, CandidateStatusRepository
from api.schemas.candidate import (
    CandidateCreate,
    CandidateUpdate,
    CandidateResponse,
)


router = APIRouter(
    prefix="/api/candidates",
    tags=["Candidates"],
)


@router.get("/", response_model=list[CandidateResponse])
async def get_candidates():
    return await CandidateRepository.get_all()

@router.get("/{candidate_id}", response_model=CandidateResponse)
async def get_candidate(candidate_id: int):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    return candidate

@router.get("/{candidate_id}/vacancies/")
async def get_vacancies(candidate_id: int):
    vacancies = await VacancyCandidateRepository.get_by_candidate_full(candidate_id)
    return vacancies

@router.post("/{candidate_id}/vacancies/")
async def create_vacancycandidate(candidate_id: int, body: VacancyCandidateCreate):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    vacancy = await VacancyRepository.get_by_id(body.vacancy_id)

    if vacancy is None:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    # Если статус не передан, используем статус "not_viewed".
    status_id = body.status_id if body.status_id is not None else 1

    status = await CandidateStatusRepository.get_by_id(status_id)

    if status is None:
        raise HTTPException(
            status_code=404,
            detail="Статус кандидата не найден",
        )

    relation = await VacancyCandidateRepository.add(
        vacancy_id=body.vacancy_id,
        candidate_id=candidate_id,
        status_id=status.id,
        applied_at=datetime.now(timezone.utc),
    )

    await CandidateStatusHistoryRepository.add(
        candidate_id=candidate_id,
        vacancy_id=body.vacancy_id,
        status_id=status.id,
        time=datetime.now(timezone.utc),
    )

    return relation



@router.post(
    "/",
    response_model=CandidateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_candidate(body: CandidateCreate):
    return await CandidateRepository.create(body.model_dump())


@router.patch("/{candidate_id}", response_model=CandidateResponse)
async def update_candidate(candidate_id: int, body: CandidateUpdate):
    data = body.model_dump(exclude_unset=True)

    vacancy_id = data.pop("vacancy_id", None)
    status_id = data.pop("status_id", None)

    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    if data:
        candidate = await CandidateRepository.update(candidate_id, data)

        if candidate is None:
            raise HTTPException(
                status_code=404,
                detail="Кандидат не найден",
            )

    if status_id is not None:
        if vacancy_id is None:
            raise HTTPException(
                status_code=400,
                detail="Для смены статуса необходимо указать vacancy_id",
            )

        status = await CandidateStatusRepository.get_by_id(status_id)

        if status is None:
            raise HTTPException(
                status_code=404,
                detail="Статус кандидата не найден",
            )

        relation = await VacancyCandidateRepository.update_status(
            candidate_id=candidate_id,
            vacancy_id=vacancy_id,
            status_id=status.id,
        )

        if relation is None:
            raise HTTPException(
                status_code=404,
                detail="Кандидат не назначен на эту вакансию",
            )

        await CandidateStatusHistoryRepository.add(
            candidate_id=candidate_id,
            vacancy_id=vacancy_id,
            status_id=status.id,
            time=datetime.now(timezone.utc),
        )

    return candidate


@router.delete("/{candidate_id}")
async def delete_candidate(candidate_id: int):
    deleted = await CandidateRepository.delete(candidate_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    return {"message": "Кандидат удалён"}

