"""Aggregate ORM model exports so SQLAlchemy metadata discovers all tables."""

from app.models.quiz import QuizAttempt, QuizQuestion, QuizSession
from app.models.readiness import ReadinessSnapshot
from app.models.resume import ResumeAnalysis
from app.models.role import TargetRole
from app.models.skill import StudentSkill
from app.models.study_plan import StudyPlanItem
from app.models.user import User

__all__ = [
    "QuizAttempt",
    "QuizQuestion",
    "QuizSession",
    "ReadinessSnapshot",
    "ResumeAnalysis",
    "StudentSkill",
    "StudyPlanItem",
    "TargetRole",
    "User",
]
