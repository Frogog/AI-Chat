from sqlalchemy import BigInteger, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.models.base import Base


class CandidateChannel(Base):
    __tablename__ = "candidate_channels"

    __table_args__ = (
        UniqueConstraint(
            "channel",
            "chat_id",
            name="uq_candidate_channel",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    candidate_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("candidates.id"),
        nullable=False,
    )

    channel: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    chat_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )