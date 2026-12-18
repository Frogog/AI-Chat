from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VacancyCreate(BaseModel):
    title: str
    status_id: int
    responsibilities: str
    requirements: str
    conditions: str


class VacancyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status_id: int
    created_at: datetime
    responsibilities: str
    requirements: str
    conditions: str
    candidates_count: int = 0

class VacancyUpdate(BaseModel):
    title: str | None = None
    status_id: int | None = None
    responsibilities: str | None = None
    requirements: str | None = None
    conditions: str | None = None

class VacancyCandidatesResponse(BaseModel):
    candidates: list[VacancyResponse]

class VacancyCandidateCreate(BaseModel):
    vacancy_id: int
    status_id: int | None = None