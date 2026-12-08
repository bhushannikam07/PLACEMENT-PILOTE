"""Student profile, skills, resume, readiness, quiz, and study-plan schemas."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ProfileUpdateRequest(BaseModel):
    """Updates student's target role, branch, or graduation year."""

    target_role_id: int = Field(..., ge=1)
    branch: Literal["CSE", "IT", "ECE", "AI/DS", "Mechanical", "EEE"] | None = None
    graduation_year: int | None = Field(default=None, ge=2024, le=2032)


class SkillUpsertRequest(BaseModel):
    """Creates or updates a student skill proficiency rating."""

    skill_name: str = Field(..., min_length=1, max_length=80)
    category: str = Field(default="Technical", min_length=2, max_length=50)
    proficiency: int = Field(..., ge=1, le=5)

    @field_validator("skill_name", "category")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class ResumeAnalyzeRequest(BaseModel):
    """Validates pasted resume text for ATS scoring."""

    raw_text: str = Field(..., max_length=30_000)
    filename: str = Field(default="pasted_resume.txt", max_length=160)


class QuizStartRequest(BaseModel):
    """Starts an adaptive mock quiz session."""

    topic_filter: Literal["All", "Aptitude", "SQL", "Python", "CS Fundamentals"] = "All"
    total_questions: int = Field(default=10, ge=5, le=20)


class QuizAnswerRequest(BaseModel):
    """Submits an answer for the current adaptive quiz question."""

    question_id: int = Field(..., ge=1)
    selected_index: int = Field(..., ge=0, le=3)


class StudyPlanGenerateRequest(BaseModel):
    """Configures weekly study plan generation."""

    weekly_hours: float = Field(default=12.0, ge=3.0, le=40.0)
    weeks: int = Field(default=4, ge=1, le=8)


class StudyPlanStatusRequest(BaseModel):
    """Updates completion status of a study plan task."""

    status: Literal["pending", "in_progress", "completed"]
