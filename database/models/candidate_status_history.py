from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, func
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from database.models.base import Base


class CandidateStatusHistory(Base):
    __tablename__ = "candidate_status_history"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    time: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    candidate_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "candidates.id",
        ),
        nullable=False,
    )

    vacancy_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "vacancies.id",
        ),
        nullable=False,
    )

    status_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "candidate_statuses.id",
        ),
        nullable=False,
    )

