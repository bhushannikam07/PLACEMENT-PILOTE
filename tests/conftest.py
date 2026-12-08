"""Pytest fixtures providing an isolated SQLite database and authenticated test clients."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.cache import analytics_cache
from app.core.database import Base, get_db
from app.core.security import hash_password, rate_limiter
from app.main import app
from app.models import StudentSkill, User
from app.seed.seed_db import seed_roles_and_questions
from app.services.readiness_service import compute_and_save_readiness


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Create a fresh isolated SQLite database per test function."""
    db_file = tmp_path / "test_placement.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        roles = seed_roles_and_questions(db)
        swe = roles["software-developer"]
        da = roles["data-analyst"]

        admin = User(
            email="admin@test.edu",
            full_name="TPO Officer",
            password_hash=hash_password("AdminPass@123"),
            role="admin",
            branch="CSE",
            graduation_year=2027,
        )
        student_a = User(
            email="alice@test.edu",
            full_name="Alice Student",
            password_hash=hash_password("StudentPass@123"),
            role="student",
            branch="CSE",
            graduation_year=2027,
            target_role_id=swe.id,
        )
        student_b = User(
            email="bob@test.edu",
            full_name="Bob Risk",
            password_hash=hash_password("StudentPass@123"),
            role="student",
            branch="ECE",
            graduation_year=2027,
            target_role_id=da.id,
        )
        db.add_all([admin, student_a, student_b])
        db.flush()

        db.add(
            StudentSkill(
                user_id=student_a.id,
                skill_name="Python",
                normalized_name="python",
                category="Programming",
                proficiency=4,
            )
        )
        db.commit()
        compute_and_save_readiness(db, student_a)
        compute_and_save_readiness(db, student_b)

        yield db

    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the isolated test DB with clean cache and rate limiter."""
    rate_limiter.reset()
    analytics_cache.clear()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def login_and_get_headers(tc: TestClient, email: str, password: str) -> dict[str, str]:
    """Authenticate TestClient via /api/auth/login and return CSRF header dict."""
    resp = tc.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    csrf_cookie = tc.cookies.get("pp_csrf", "")
    return {"X-CSRF-Token": csrf_cookie}


@pytest.fixture()
def student_auth(client: TestClient) -> tuple[TestClient, dict[str, str]]:
    """Authenticated TestClient as Alice (student) with CSRF headers."""
    headers = login_and_get_headers(client, "alice@test.edu", "StudentPass@123")
    return client, headers


@pytest.fixture()
def admin_auth(client: TestClient) -> tuple[TestClient, dict[str, str]]:
    """Authenticated TestClient as TPO Admin with CSRF headers."""
    headers = login_and_get_headers(client, "admin@test.edu", "AdminPass@123")
    return client, headers
