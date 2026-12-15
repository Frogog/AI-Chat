from pydantic import BaseModel, ConfigDict


class CandidateChannelCreate(BaseModel):
    channel: str
    chat_id: str


class CandidateChannelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    channel: str
    chat_id: str