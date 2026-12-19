from fastapi import APIRouter, HTTPException, Depends

from database.repositories import CandidateRepository
from database.repositories.candidate_reply_draft import (
    CandidateReplyDraftRepository,
)
from api.schemas.candidate_reply_draft import (
    CandidateReplyDraftSave,
    CandidateReplyDraftResponse,
)

from api.routes.currentUser import get_current_user, CurrentUser


router = APIRouter(
    prefix="/api/candidates/{candidate_id}/reply-draft",
    tags=["Candidate Reply Drafts"],
)


async def get_candidate_for_hr(candidate_id: int, user: CurrentUser):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    # HR-директор может работать с черновиками любого кандидата.
    if user.role_id != 2 and candidate.hr_user_id != user.id:
        raise HTTPException(
            status_code=403,
            detail="Нет доступа к этому кандидату",
        )

    return candidate


@router.get("/", response_model=CandidateReplyDraftResponse | None)
async def get_candidate_reply_draft(
    candidate_id: int,
    user: CurrentUser = Depends(get_current_user),
):
    await get_candidate_for_hr(candidate_id, user)

    return await CandidateReplyDraftRepository.get_by_candidate(
        candidate_id
    )


@router.put("/", response_model=CandidateReplyDraftResponse)
async def save_candidate_reply_draft(
    candidate_id: int,
    body: CandidateReplyDraftSave,
    user: CurrentUser = Depends(get_current_user),
):
    await get_candidate_for_hr(candidate_id, user)

    content = body.content.strip()

    if not content:
        raise HTTPException(
            status_code=422,
            detail="Текст черновика не может быть пустым",
        )

    return await CandidateReplyDraftRepository.save(
        candidate_id=candidate_id,
        hr_user_id=user.id,
        content=content,
    )


@router.delete("/")
async def delete_candidate_reply_draft(
    candidate_id: int,
    user: CurrentUser = Depends(get_current_user),
):
    await get_candidate_for_hr(candidate_id, user)

    draft = await CandidateReplyDraftRepository.get_by_candidate(
        candidate_id
    )

    if draft is not None:
        if user.role_id != 2 and draft.hr_user_id != user.id:
            raise HTTPException(
                status_code=403,
                detail="Нет доступа к этому черновику",
            )

        await CandidateReplyDraftRepository.delete_by_candidate(
            candidate_id
        )

    return {"message": "Черновик удалён"}
