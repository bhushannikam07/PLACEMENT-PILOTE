"""Shared FastAPI dependencies for authentication, RBAC, and CSRF validation."""

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import verify_csrf_token, verify_session_token
from app.models import User


def get_client_ip(request: Request) -> str:
    """Extract client IP respecting X-Forwarded-For when behind a proxy."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> User | None:
    """Resolve signed session cookie into an eager-loaded User, or return None."""
    settings = get_settings()
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        return None
    payload = verify_session_token(token)
    if not payload:
        return None
    user_id = payload.get("uid")
    if not isinstance(user_id, int):
        return None

    return db.scalar(
        select(User)
        .options(
            selectinload(User.target_role),
            selectinload(User.skills),
            selectinload(User.quiz_sessions),
        )
        .where(User.id == user_id)
    )


def get_current_user(
    user: User | None = Depends(get_current_user_optional),
) -> User:
    """Require an authenticated user or raise 401."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


def require_student(
    user: User = Depends(get_current_user),
) -> User:
    """Enforce student role on student-only routes."""
    if user.role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student access required.",
        )
    return user


def require_admin(
    user: User = Depends(get_current_user),
) -> User:
    """Enforce TPO admin role on cohort analytics routes."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Placement Officer (Admin) access required.",
        )
    return user


def require_csrf(request: Request) -> None:
    """Validate double-submit signed CSRF token on state-changing requests."""
    settings = get_settings()
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_token = request.headers.get("x-csrf-token")
    if not verify_csrf_token(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token. Refresh the page and try again.",
        )
