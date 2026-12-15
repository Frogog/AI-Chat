from fastapi import APIRouter, HTTPException, status

from database.repositories import (
    CandidateRepository,
    CandidateChannelRepository,
)
from api.schemas.candidate_channel import (
    CandidateChannelCreate,
    CandidateChannelResponse,
)


router = APIRouter(
    prefix="/api/candidates/{candidate_id}/channels",
    tags=["Candidate Channels"],
)


@router.get("/", response_model=list[CandidateChannelResponse])
async def get_candidate_channels(candidate_id: int):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    return await CandidateChannelRepository.get_by_candidate(candidate_id)


@router.post(
    "/",
    response_model=CandidateChannelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_candidate_channel(
    candidate_id: int,
    body: CandidateChannelCreate,
):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    existing = await CandidateChannelRepository.get_by_external_id(
        body.channel,
        body.chat_id,
    )

    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="Этот аккаунт уже привязан к кандидату",
        )

    return await CandidateChannelRepository.add(
        candidate_id=candidate_id,
        channel=body.channel,
        chat_id=body.chat_id,
    )


@router.delete("/{channel_id}")
async def delete_candidate_channel(
    candidate_id: int,
    channel_id: int,
):
    channels = await CandidateChannelRepository.get_by_candidate(candidate_id)

    if not any(channel.id == channel_id for channel in channels):
        raise HTTPException(
            status_code=404,
            detail="Канал не найден у этого кандидата",
        )

    await CandidateChannelRepository.remove(channel_id)

    return {"message": "Канал отвязан"}