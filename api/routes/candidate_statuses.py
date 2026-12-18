from fastapi import APIRouter

from database.repositories import CandidateStatusRepository
from database.repositories import CandidateStatusHistoryRepository
from api.schemas.status import StatusResponse, CandidateStatusHistoryResponse


router = APIRouter(
    prefix="/api/candidate-statuses",
    tags=["Candidate Statuses"],
)


@router.get("/", response_model=list[StatusResponse])
async def get_candidate_statuses():
    return await CandidateStatusRepository.get_all()

@router.get("/history/{candidate_id}", response_model=list[CandidateStatusHistoryResponse])
async def get_candidate_statuses_history(
    candidate_id: int,
    vacancy_id: int | None = None,
):
    return await CandidateStatusHistoryRepository.get_by_candidate(
        candidate_id,
        vacancy_id=vacancy_id,
    )