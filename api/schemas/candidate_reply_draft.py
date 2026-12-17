from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CandidateReplyDraftSave(BaseModel):
    content: str = Field(min_length=1)


class CandidateReplyDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    hr_user_id: int
    content: str
    updated_at: datetime
