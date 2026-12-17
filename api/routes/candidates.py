from fastapi import APIRouter, HTTPException, status

from database.repositories import VacancyRepository
from database.repositories import CandidateRepository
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


@router.post(
    "/",
    response_model=CandidateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_candidate(body: CandidateCreate):
    return await CandidateRepository.create(body.model_dump())


@router.patch("/{candidate_id}", response_model=CandidateResponse)
async def update_candidate(candidate_id: int, body: CandidateUpdate):
    candidate = await CandidateRepository.update(
        candidate_id,
        body.model_dump(exclude_unset=True),
    )

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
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

