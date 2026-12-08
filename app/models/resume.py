"""SQLAlchemy ORM model for ATS resume analyses."""

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(UTC)


class ResumeAnalysis(Base):
    """Stores parsed resume text, rule-based ATS breakdown, and optional AI feedback."""

    __tablename__ = "resume_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(160), nullable=False, default="pasted_resume.txt")
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    ats_score: Mapped[float] = mapped_column(Float, nullable=False)
    keyword_match_pct: Mapped[float] = mapped_column(Float, nullable=False)
    section_score: Mapped[float] = mapped_column(Float, nullable=False)
    verb_score: Mapped[float] = mapped_column(Float, nullable=False)
    impact_score: Mapped[float] = mapped_column(Float, nullable=False)
    matched_keywords_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    missing_keywords_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    suggestions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    ai_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, nullable=False
    )

    user = relationship("User", back_populates="resume_analyses")
