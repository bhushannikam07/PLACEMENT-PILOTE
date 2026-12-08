"""Authentication, registration, and brute-force lockout service."""

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import analytics_cache
from app.core.config import get_settings
from app.core.logging import logger
from app.core.security import hash_password, verify_password
from app.models import TargetRole, User
from app.schemas.auth import RegisterRequest


def register_student(db: Session, payload: RegisterRequest) -> User:
    """Register a new student account with a bcrypt-hashed password."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role_id = payload.target_role_id
    if role_id is not None:
        role = db.get(TargetRole, role_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected target role does not exist.",
            )
    else:
        default_role = db.scalar(select(TargetRole).order_by(TargetRole.id.asc()))
        role_id = default_role.id if default_role else None

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role="student",
        branch=payload.branch,
        graduation_year=payload.graduation_year,
        target_role_id=role_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    analytics_cache.invalidate_prefix("cohort:")
    logger.info("Registered new student", extra={"extra_data": {"user_id": user.id, "branch": user.branch}})
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Verify user credentials with account lockout after repeated failures."""
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    now = datetime.now(UTC)
    if user.locked_until is not None:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=UTC)
        if locked_until > now:
            remaining = int((locked_until - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Account temporarily locked after failed attempts. Try again in {remaining} seconds.",
            )
        user.locked_until = None
        user.failed_login_attempts = 0

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.MAX_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(seconds=settings.LOCKOUT_SECONDS)
            logger.warning(
                "Account locked due to failed logins",
                extra={"extra_data": {"user_id": user.id}},
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if user.failed_login_attempts > 0 or user.locked_until is not None:
        user.failed_login_attempts = 0
        user.locked_until = None
        db.commit()

    return user
