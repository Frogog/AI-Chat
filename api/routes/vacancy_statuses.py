from fastapi import APIRouter

from database.repositories import VacancyStatusRepository
from api.schemas.status import StatusResponse


router = APIRouter(
    prefix="/api/vacancy-statuses",
    tags=["Vacancy Statuses"],
)


@router.get("/", response_model=list[StatusResponse])
async def get_vacancy_statuses():
    return await VacancyStatusRepository.get_all()