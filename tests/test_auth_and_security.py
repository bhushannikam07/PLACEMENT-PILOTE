"""Security, RBAC, IDOR, CSRF, lockout, upload validation, and XSS tests."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import safe_csv_cell
from app.models import User
from app.services.study_plan_service import generate_study_plan
from tests.conftest import login_and_get_headers


def test_register_login_logout_flow(client: TestClient):
    """Student can register, inspect /me, and logout cleanly."""
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "email": "newstudent@test.edu",
            "full_name": "New Student",
            "password": "StrongPassword@1",
            "branch": "IT",
            "graduation_year": 2027,
        },
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["role"] == "student"

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "newstudent@test.edu"

    csrf = client.cookies.get("pp_csrf", "")
    out_resp = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert out_resp.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_account_lockout_after_repeated_failures(client: TestClient):
    """5 consecutive failed logins trigger HTTP 423 account lockout."""
    for _ in range(5):
        resp = client.post(
            "/api/auth/login",
            json={"email": "alice@test.edu", "password": "WrongPassword!"},
        )
        assert resp.status_code == 401

    locked_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@test.edu", "password": "StudentPass@123"},
    )
    assert locked_resp.status_code == 423


def test_rate_limiting_on_login(client: TestClient):
    """Excessive login requests from one client trigger HTTP 429."""
    hit_429 = False
    for i in range(18):
        resp = client.post(
            "/api/auth/login",
            json={"email": f"nobody{i}@test.edu", "password": "bad"},
        )
        if resp.status_code == 429:
            hit_429 = True
            break
    assert hit_429 is True


def test_unauthenticated_and_rbac_enforcement(client: TestClient):
    """Verify 401 for anonymous and 403 for cross-role access."""
    # Unauthenticated on fresh client
    assert client.get("/api/student/readiness").status_code == 401
    assert client.get("/api/admin/analytics").status_code == 401

    # Student cannot access admin routes
    s_headers = login_and_get_headers(client, "alice@test.edu", "StudentPass@123")
    assert client.get("/api/admin/analytics").status_code == 403
    assert client.get("/api/admin/students").status_code == 403
    assert client.get("/api/admin/export.csv").status_code == 403

    # Admin cannot access student-only mutations
    a_headers = login_and_get_headers(client, "admin@test.edu", "AdminPass@123")
    assert client.get("/api/student/skills").status_code == 403
    assert (
        client.post(
            "/api/student/skills",
            json={"skill_name": "SQL", "category": "DB", "proficiency": 3},
            headers=a_headers,
        ).status_code
        == 403
    )
    assert s_headers != a_headers


def test_idor_protection_across_student_resources(client: TestClient, db_session):
    """Student Bob cannot delete Alice's skills, access Alice's quiz, or mutate Alice's study plan."""
    alice_headers = login_and_get_headers(client, "alice@test.edu", "StudentPass@123")
    skills = client.get("/api/student/skills").json()
    alice_skill_id = skills[0]["id"]

    quiz_resp = client.post(
        "/api/quiz/start",
        json={"topic_filter": "All", "total_questions": 5},
        headers=alice_headers,
    )
    alice_session_id = quiz_resp.json()["session_id"]

    alice_user = db_session.scalar(select(User).where(User.email == "alice@test.edu"))
    plan_items = generate_study_plan(db_session, alice_user, weekly_hours=10.0, weeks=2)
    alice_plan_id = plan_items[0].id

    # Switch session to Bob
    bob_headers = login_and_get_headers(client, "bob@test.edu", "StudentPass@123")

    assert client.delete(f"/api/student/skills/{alice_skill_id}", headers=bob_headers).status_code == 403
    assert client.get(f"/api/quiz/{alice_session_id}/next").status_code == 403
    assert (
        client.patch(
            f"/api/study-plan/{alice_plan_id}",
            json={"status": "completed"},
            headers=bob_headers,
        ).status_code
        == 403
    )


def test_csrf_required_on_mutations(student_auth):
    """State-changing requests without valid X-CSRF-Token fail with 403."""
    s_client, _ = student_auth
    resp = s_client.post(
        "/api/student/skills",
        json={"skill_name": "Docker", "category": "Cloud", "proficiency": 3},
    )
    assert resp.status_code == 403


def test_xss_payload_is_escaped_in_html(student_auth):
    """Script tags in skill names are HTML-escaped when rendered in Jinja2 templates."""
    s_client, headers = student_auth
    payload = "<script>alert('xss')</script>"
    resp = s_client.post(
        "/api/student/skills",
        json={"skill_name": payload, "category": "Security", "proficiency": 3},
        headers=headers,
    )
    assert resp.status_code == 200

    html = s_client.get("/student/skills").text
    assert "<script>alert('xss')</script>" not in html
    assert "&lt;script&gt;alert(&#39;xss&#39;)&lt;/script&gt;" in html


def test_resume_upload_security_limits(student_auth):
    """Reject disallowed extensions, oversized payloads (>100KB), and invalid UTF-8 bytes."""
    s_client, headers = student_auth

    bad_ext = s_client.post(
        "/api/student/resume/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    too_big = s_client.post(
        "/api/student/resume/upload",
        files={"file": ("huge.txt", b"A" * 105_000, "text/plain")},
        headers=headers,
    )
    assert too_big.status_code == 413

    bad_utf8 = s_client.post(
        "/api/student/resume/upload",
        files={"file": ("binary.txt", b"\xff\xfe\x00\x01", "text/plain")},
        headers=headers,
    )
    assert bad_utf8.status_code == 400


def test_security_headers_and_csv_formula_neutralization(client: TestClient):
    """Verify security headers on responses and CSV formula prefix escaping."""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'self'" in resp.headers["content-security-policy"]

    assert safe_csv_cell("=SUM(A1:A5)") == "'=SUM(A1:A5)"
    assert safe_csv_cell("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert safe_csv_cell("Normal Name") == "Normal Name"


def test_duplicate_registration_and_validation(client: TestClient):
    """Duplicate email registration returns 409 and invalid email returns 422."""
    dup = client.post(
        "/api/auth/register",
        json={
            "email": "alice@test.edu",
            "full_name": "Dup Student",
            "password": "StrongPassword@1",
            "branch": "CSE",
            "graduation_year": 2027,
        },
    )
    assert dup.status_code == 409

    bad = client.post(
        "/api/auth/register",
        json={
            "email": "not-an-email",
            "full_name": "Bad Email",
            "password": "StrongPassword@1",
        },
    )
    assert bad.status_code == 422


def test_public_pages_render_and_redirect_when_authenticated(client: TestClient, student_auth):
    """Landing, login, and register render for guests; authenticated users redirect to dashboard."""
    for path in ["/", "/login", "/register"]:
        r = client.get(path)
        assert r.status_code == 200
        assert "PlacementPilot" in r.text

    s_client, _ = student_auth
    redir = s_client.get("/", follow_redirects=False)
    assert redir.status_code == 303
    assert redir.headers["location"] == "/student/dashboard"

