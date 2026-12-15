from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MessageCreate(BaseModel):
    candidate_id: int | None = None
    sender: str
    channel: str
    chat_id: str
    user_id: str | None = None
    user_name: str | None = None
    external_id: str | None = None
    content: str
    hr_user_id: int | None = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int | None
    sender: str
    channel: str
    chat_id: str
    user_id: str | None
    user_name: str | None
    external_id: str | None
    content: str
    sent_at: datetime
    hr_user_id: int | None