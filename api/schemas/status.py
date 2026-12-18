from pydantic import BaseModel, ConfigDict
from datetime import datetime


class StatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str

class CandidateStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    candidate_id: int
    vacancy_id: int
    status_id: int
    time: datetime