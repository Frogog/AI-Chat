from sqlalchemy import BigInteger, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.models.base import Base


class VacancyCandidate(Base):
    __tablename__ = "vacancy_candidates"

    __table_args__ = (
        UniqueConstraint(
            "vacancy_id",
            "candidate_id",
            name="uq_vacancy_candidate",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    vacancy_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("vacancies.id"),
        nullable=False,
    )

    candidate_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("candidates.id"),
        nullable=False,
    )
