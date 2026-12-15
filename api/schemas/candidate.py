from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CandidateCreate(BaseModel):
    name: str
    status_id: int
    hr_user_id: int | None = None


class CandidateUpdate(BaseModel):
    name: str | None = None
    status_id: int | None = None
    hr_user_id: int | None = None


class CandidateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    status_id: int
    applied_at: datetime
    last_message_at: datetime | None
    hr_user_id: int | None