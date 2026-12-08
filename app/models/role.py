"""SQLAlchemy ORM model for target placement roles."""

from sqlalchemy import JSON, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class TargetRole(Base):
    """Represents a campus placement target role and its weighted skill blueprint."""

    __tablename__ = "target_roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    required_skills_json: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    resume_keywords_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    quiz_topics_json: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)

    students = relationship("User", back_populates="target_role")
