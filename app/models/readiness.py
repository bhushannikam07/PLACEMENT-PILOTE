"""SQLAlchemy ORM model for historical student readiness snapshots."""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(UTC)


class ReadinessSnapshot(Base):
    """Persisted readiness score snapshot enabling longitudinal cohort trend analytics."""

    __tablename__ = "readiness_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    overall_score: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    skill_score: Mapped[float] = mapped_column(Float, nullable=False)
    quiz_score: Mapped[float] = mapped_column(Float, nullable=False)
    resume_score: Mapped[float] = mapped_column(Float, nullable=False)
    gap_details_json: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    is_at_risk: Mapped[bool] = mapped_column(Boolean, index=True, nullable=False, default=False)
    risk_reasons_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, nullable=False
    )

    user = relationship("User", back_populates="readiness_snapshots")
