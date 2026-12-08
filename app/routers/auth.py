"""Authentication API routes: register, login, logout, and current session profile."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    clear_auth_cookies,
    create_csrf_token,
    create_session_token,
    rate_limiter,
    set_auth_cookies,
)
from app.models import User
from app.routers.deps import get_client_ip, get_current_user, require_csrf
from app.schemas.auth import LoginRequest, RegisterRequest, UserResponse
from app.services.auth_service import authenticate_user, register_student
from app.services.readiness_service import compute_and_save_readiness

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        branch=user.branch,
        graduation_year=user.graduation_year,
        target_role_id=user.target_role_id,
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Register a new student, compute baseline readiness, and issue signed session cookies."""
    client_ip = get_client_ip(request)
    rate_limiter.check(f"register:{client_ip}", limit=10, window_seconds=60)

    user = register_student(db, payload)
    compute_and_save_readiness(db, user)

    session_token = create_session_token(user.id, user.role)
    csrf_token = create_csrf_token(str(user.id))
    set_auth_cookies(response, request, session_token, csrf_token)
    return _to_user_response(user)


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Authenticate student or TPO admin with rate limiting and brute-force lockout."""
    client_ip = get_client_ip(request)
    rate_limiter.check(f"login:{client_ip}", limit=15, window_seconds=60)

    user = authenticate_user(db, payload.email, payload.password)
    session_token = create_session_token(user.id, user.role)
    csrf_token = create_csrf_token(str(user.id))
    set_auth_cookies(response, request, session_token, csrf_token)
    return _to_user_response(user)


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(request: Request, response: Response) -> dict:
    """Clear authentication and CSRF cookies."""
    clear_auth_cookies(response, request)
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    """Return currently authenticated user's profile."""
    return _to_user_response(user)
