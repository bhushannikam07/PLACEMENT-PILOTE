"""Server-rendered Jinja2 HTML page routes for students, TPO admins, and public landing."""

from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_csrf_token, is_https_request
from app.models import QuizSession, ResumeAnalysis, StudyPlanItem, TargetRole, User
from app.routers.deps import get_current_user_optional
from app.services.analytics_service import get_cohort_analytics, get_paginated_students
from app.services.readiness_service import compute_readiness_for_user

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["pages"])


def _ensure_csrf_cookie(request: Request, response: HTMLResponse) -> str:
    settings = get_settings()
    existing = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if existing:
        return existing
    token = create_csrf_token()
    secure = is_https_request(request) or settings.ENVIRONMENT == "production"
    samesite = "none" if secure else "lax"
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=token,
        max_age=settings.SESSION_MAX_AGE_SECONDS,
        httponly=False,
        secure=secure,
        samesite=samesite,
        path="/",
    )
    return token


def _base_context(request: Request, user: User | None, active_nav: str, page_title: str) -> dict:
    settings = get_settings()
    return {
        "request": request,
        "user": user,
        "active_nav": active_nav,
        "page_title": page_title,
        "static_version": settings.STATIC_VERSION,
        "has_gemini": settings.has_gemini_key,
    }


def _render_with_csrf(
    request: Request,
    template_name: str,
    context: dict,
    status_code: int = 200,
) -> HTMLResponse:
    response = templates.TemplateResponse(request, template_name, context, status_code=status_code)
    _ensure_csrf_cookie(request, response)
    return response


@router.get("/", response_class=HTMLResponse)
def landing_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render public overview or redirect authenticated users to their workspace."""
    if user:
        target = "/admin/dashboard" if user.role == "admin" else "/student/dashboard"
        return RedirectResponse(url=target, status_code=303)
    roles = db.scalars(select(TargetRole).order_by(TargetRole.id.asc())).all()
    ctx = _base_context(request, None, "home", "PlacementPilot — Campus Placement Readiness")
    ctx["roles"] = roles
    return _render_with_csrf(request, "landing.html", ctx)


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
):
    """Render login view."""
    if user:
        target = "/admin/dashboard" if user.role == "admin" else "/student/dashboard"
        return RedirectResponse(url=target, status_code=303)
    ctx = _base_context(request, None, "login", "Sign In — PlacementPilot")
    return _render_with_csrf(request, "login.html", ctx)


@router.get("/register", response_class=HTMLResponse)
def register_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render student registration view."""
    if user:
        target = "/admin/dashboard" if user.role == "admin" else "/student/dashboard"
        return RedirectResponse(url=target, status_code=303)
    roles = db.scalars(select(TargetRole).order_by(TargetRole.id.asc())).all()
    ctx = _base_context(request, None, "register", "Create Student Account — PlacementPilot")
    ctx["roles"] = roles
    return _render_with_csrf(request, "register.html", ctx)


@router.get("/student/dashboard", response_class=HTMLResponse)
def student_dashboard_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render student placement readiness dashboard."""
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if user.role == "admin":
        return RedirectResponse(url="/admin/dashboard", status_code=303)

    roles = db.scalars(select(TargetRole).order_by(TargetRole.id.asc())).all()
    breakdown = compute_readiness_for_user(db, user)
    latest_resume = db.scalar(
        select(ResumeAnalysis)
        .where(ResumeAnalysis.user_id == user.id)
        .order_by(ResumeAnalysis.created_at.desc())
        .limit(1)
    )
    study_items = db.scalars(
        select(StudyPlanItem)
        .where(StudyPlanItem.user_id == user.id)
        .order_by(StudyPlanItem.week_number.asc(), StudyPlanItem.priority_score.desc())
    ).all()
    completed_tasks = sum(1 for item in study_items if item.status == "completed")

    ctx = _base_context(request, user, "dashboard", "Readiness Dashboard — PlacementPilot")
    ctx.update(
        {
            "roles": roles,
            "breakdown": breakdown,
            "latest_resume": latest_resume,
            "study_total": len(study_items),
            "study_completed": completed_tasks,
            "next_tasks": [i for i in study_items if i.status != "completed"][:4],
        }
    )
    return _render_with_csrf(request, "student/dashboard.html", ctx)


@router.get("/student/skills", response_class=HTMLResponse)
def student_skills_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render student skill inventory and gap comparison view."""
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if user.role == "admin":
        return RedirectResponse(url="/admin/dashboard", status_code=303)

    roles = db.scalars(select(TargetRole).order_by(TargetRole.id.asc())).all()
    breakdown = compute_readiness_for_user(db, user)
    ctx = _base_context(request, user, "skills", "Skills & Gap Matrix — PlacementPilot")
    ctx.update({"roles": roles, "breakdown": breakdown})
    return _render_with_csrf(request, "student/skills.html", ctx)


@router.get("/student/resume", response_class=HTMLResponse)
def student_resume_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render student ATS resume analyzer view."""
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if user.role == "admin":
        return RedirectResponse(url="/admin/dashboard", status_code=303)

    history = db.scalars(
        select(ResumeAnalysis)
        .where(ResumeAnalysis.user_id == user.id)
        .order_by(ResumeAnalysis.created_at.desc())
        .limit(8)
    ).all()
    ctx = _base_context(request, user, "resume", "Resume ATS Analyzer — PlacementPilot")
    ctx.update({"history": history, "latest": history[0] if history else None})
    return _render_with_csrf(request, "student/resume.html", ctx)


@router.get("/student/quiz", response_class=HTMLResponse)
def student_quiz_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render student adaptive mock quiz workspace."""
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if user.role == "admin":
        return RedirectResponse(url="/admin/dashboard", status_code=303)

    history = db.scalars(
        select(QuizSession)
        .where(QuizSession.user_id == user.id)
        .order_by(QuizSession.started_at.desc())
        .limit(10)
    ).all()
    ctx = _base_context(request, user, "quiz", "Adaptive Mock Quiz — PlacementPilot")
    ctx["history"] = history
    return _render_with_csrf(request, "student/quiz.html", ctx)


@router.get("/student/study-plan", response_class=HTMLResponse)
def student_study_plan_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render personalized weekly study plan view."""
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if user.role == "admin":
        return RedirectResponse(url="/admin/dashboard", status_code=303)

    items = db.scalars(
        select(StudyPlanItem)
        .where(StudyPlanItem.user_id == user.id)
        .order_by(StudyPlanItem.week_number.asc(), StudyPlanItem.priority_score.desc())
    ).all()
    weeks_map: dict[int, list[StudyPlanItem]] = {}
    for item in items:
        weeks_map.setdefault(item.week_number, []).append(item)

    ctx = _base_context(request, user, "study-plan", "Weekly Study Plan — PlacementPilot")
    ctx["weeks_map"] = weeks_map
    ctx["total_items"] = len(items)
    ctx["completed_items"] = sum(1 for i in items if i.status == "completed")
    return _render_with_csrf(request, "student/study_plan.html", ctx)


@router.get("/admin/dashboard", response_class=HTMLResponse)
def admin_dashboard_page(
    request: Request,
    role_id: int | None = Query(default=None, ge=1),
    branch: str | None = Query(default=None, max_length=40),
    risk_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Render TPO / Admin cohort readiness analytics dashboard."""
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if user.role != "admin":
        return RedirectResponse(url="/student/dashboard", status_code=303)

    roles = db.scalars(select(TargetRole).order_by(TargetRole.id.asc())).all()
    analytics = get_cohort_analytics(db, role_id=role_id, branch=branch)
    students_page = get_paginated_students(
        db,
        role_id=role_id,
        branch=branch,
        risk_only=risk_only,
        page=page,
        page_size=12,
    )
    ctx = _base_context(request, user, "admin", "Cohort Analytics (TPO) — PlacementPilot")
    ctx.update(
        {
            "roles": roles,
            "branches": ["All", "CSE", "IT", "ECE", "AI/DS", "Mechanical", "EEE"],
            "selected_role_id": role_id,
            "selected_branch": branch or "All",
            "risk_only": risk_only,
            "analytics": analytics,
            "students_page": students_page,
        }
    )
    return _render_with_csrf(request, "admin/dashboard.html", ctx)
