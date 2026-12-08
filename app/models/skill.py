"""SQLAlchemy ORM model for student self-rated skills."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(UTC)


class StudentSkill(Base):
    """Stores a student's self-rated proficiency (1-5) for a given skill."""

    __tablename__ = "student_skills"
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_name", name="uq_user_skill_normalized"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    skill_name: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="Technical")
    proficiency: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..5
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user = relationship("User", back_populates="skills")
