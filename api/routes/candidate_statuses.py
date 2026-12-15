from fastapi import APIRouter

from database.repositories import CandidateStatusRepository
from api.schemas.status import StatusResponse


router = APIRouter(
    prefix="/api/candidate-statuses",
    tags=["Candidate Statuses"],
)


@router.get("/", response_model=list[StatusResponse])
async def get_candidate_statuses():
    return await CandidateStatusRepository.get_all()