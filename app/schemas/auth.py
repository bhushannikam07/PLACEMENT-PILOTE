"""Authentication and registration Pydantic schemas."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    """Validates new user registration payload (students only via public signup)."""

    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    branch: Literal["CSE", "IT", "ECE", "AI/DS", "Mechanical", "EEE"] = "CSE"
    graduation_year: int = Field(default=2027, ge=2024, le=2032)
    target_role_id: int | None = Field(default=None, ge=1)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        """Basic RFC-style email format check without requiring external email-validator."""
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1] or " " in cleaned:
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        """Trim and verify full name contains non-whitespace characters."""
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned


class LoginRequest(BaseModel):
    """Validates login credentials payload."""

    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    """Public-safe user profile representation."""

    id: int
    email: str
    full_name: str
    role: str
    branch: str
    graduation_year: int
    target_role_id: int | None
