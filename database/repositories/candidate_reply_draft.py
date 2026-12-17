
from sqlalchemy import select

from database.models.candidate_reply_draft import CandidateReplyDraft
from database.connection import async_session


class CandidateReplyDraftRepository:

    @staticmethod
    async def get_by_candidate(
        candidate_id: int,
    ) -> CandidateReplyDraft | None:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateReplyDraft).where(
                    CandidateReplyDraft.candidate_id == candidate_id
                )
            )
            return result.scalar_one_or_none()

    @staticmethod
    async def save(
        candidate_id: int,
        hr_user_id: int,
        content: str,
    ) -> CandidateReplyDraft:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateReplyDraft).where(
                    CandidateReplyDraft.candidate_id == candidate_id
                )
            )

            draft = result.scalar_one_or_none()

            if draft is None:
                draft = CandidateReplyDraft(
                    candidate_id=candidate_id,
                    hr_user_id=hr_user_id,
                    content=content,
                )
                session.add(draft)
            else:
                draft.hr_user_id = hr_user_id
                draft.content = content

            await session.commit()
            await session.refresh(draft)

            return draft

    @staticmethod
    async def delete_by_candidate(candidate_id: int) -> None:
        async with async_session() as session:
            result = await session.execute(
                select(CandidateReplyDraft).where(
                    CandidateReplyDraft.candidate_id == candidate_id
                )
            )

            draft = result.scalar_one_or_none()

            if draft is not None:
                await session.delete(draft)
                await session.commit()
