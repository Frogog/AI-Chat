from fastapi import APIRouter, HTTPException, status, Depends

from api.routes.currentUser import get_current_user, CurrentUser
from database.models import Vacancy, VacancyCandidate, Candidate

from database.repositories import VacancyRepository, MessageRepository
from api.schemas.vacancy import (
    VacancyCreate,
    VacancyUpdate,
    VacancyResponse,
)


router = APIRouter(
    prefix="/api/vacancies",
    tags=["Vacancies"],
)


@router.get("/", response_model=list[VacancyResponse])
async def get_vacancies():
    return await VacancyRepository.get_all()


@router.get("/{vacancy_id}", response_model=VacancyResponse)
async def get_vacancy(vacancy_id: int):
    vacancy = await VacancyRepository.get_by_id(vacancy_id)

    if vacancy is None:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    return vacancy


@router.get("/{vacancy_id}/candidates")
async def get_vacancy_candidates(vacancy_id: int,):
    vacancy = await VacancyRepository.get_by_id(vacancy_id)

    if vacancy is None:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    candidates = await VacancyRepository.get_candidates(vacancy_id)

    return {
        "vacancy": vacancy,
        "candidates": candidates,
    }

@router.get("/{vacancy_id}/candidates_hr")
async def get_vacancy_candidates_hr(vacancy_id: int,
                                 user: CurrentUser = Depends(get_current_user),):
    vacancy = await VacancyRepository.get_by_id(vacancy_id)

    if vacancy is None:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    # candidates = await VacancyRepository.get_candidates_by_hr(
    #         vacancy_id,
    #         user.id,)

    if user.role_id == 2:
        candidates = await VacancyRepository.get_all_candidates(
            vacancy_id,
        )
    else:
        candidates = await VacancyRepository.get_candidates_by_hr(
            vacancy_id,
            user.id,
        )

    candidates_with_unread = []

    for candidate in candidates:
        unread_count = await MessageRepository.count_unread_by_candidate(
            candidate["id"]
        )

        candidates_with_unread.append({
            **candidate,
            "unread_count": unread_count,
        })

    return {
        "vacancy": vacancy,
        "candidates": candidates_with_unread,
    }



@router.post(
    "/",
    response_model=VacancyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_vacancy(body: VacancyCreate):
    return await VacancyRepository.create(body.model_dump())


@router.patch("/{vacancy_id}", response_model=VacancyResponse)
async def update_vacancy(vacancy_id: int, body: VacancyUpdate):
    vacancy = await VacancyRepository.update(
        vacancy_id,
        body.model_dump(exclude_unset=True),
    )

    if vacancy is None:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    return vacancy


@router.delete("/{vacancy_id}")
async def delete_vacancy(vacancy_id: int):
    deleted = await VacancyRepository.delete(vacancy_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    return {"message": "Вакансия удалена"}