"""SQLAlchemy ORM model for users (students and TPO admins)."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(UTC)


class User(Base):
    """User account supporting student and admin (TPO) roles."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), index=True, nullable=False, default="student")
    branch: Mapped[str] = mapped_column(String(40), index=True, nullable=False, default="CSE")
    graduation_year: Mapped[int] = mapped_column(Integer, nullable=False, default=2027)
    target_role_id: Mapped[int | None] = mapped_column(
        ForeignKey("target_roles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    target_role = relationship("TargetRole", back_populates="students")
    skills = relationship("StudentSkill", back_populates="user", cascade="all, delete-orphan")
    resume_analyses = relationship(
        "ResumeAnalysis",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="desc(ResumeAnalysis.created_at)",
    )
    quiz_sessions = relationship(
        "QuizSession",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="desc(QuizSession.started_at)",
    )
    study_plan_items = relationship(
        "StudyPlanItem",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="StudyPlanItem.week_number, StudyPlanItem.priority_score.desc()",
    )
    readiness_snapshots = relationship(
        "ReadinessSnapshot",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="desc(ReadinessSnapshot.computed_at)",
    )
