from fastapi import APIRouter, HTTPException, status

from database.repositories import (
    CandidateRepository,
    MessageRepository,
)

from api.schemas.message import (
    MessageCreate,
    MessageResponse,
)


router = APIRouter(
    prefix="/api",
    tags=["Messages"],
)


@router.get(
    "/candidates/{candidate_id}/messages",
    response_model=list[MessageResponse],
)
async def get_candidate_messages(candidate_id: int):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    return await MessageRepository.get_by_candidate(candidate_id)


@router.get(
    "/incoming/messages",
    response_model=list[MessageResponse],
)
async def get_incoming_messages():
    return await MessageRepository.get_incoming()


@router.post(
    "/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_message(body: MessageCreate):
    data = body.model_dump()

    return await MessageRepository.create(data)