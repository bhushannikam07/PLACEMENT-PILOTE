"""Student profile, skills CRUD, ATS resume analyzer, readiness, and AI coaching routes."""

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import rate_limiter, sanitize_plain_text
from app.models import ResumeAnalysis, StudentSkill, TargetRole, User
from app.routers.deps import get_client_ip, require_csrf, require_student
from app.schemas.student import ProfileUpdateRequest, ResumeAnalyzeRequest, SkillUpsertRequest
from app.services.ai_service import generate_ai_coach_feedback
from app.services.readiness_service import compute_and_save_readiness, compute_readiness_for_user
from app.services.resume_service import analyze_resume_text

router = APIRouter(prefix="/api", tags=["student"])


@router.get("/roles")
def list_target_roles(db: Session = Depends(get_db)) -> list[dict]:
    """Return all placement target roles and their skill blueprints."""
    roles = db.scalars(select(TargetRole).order_by(TargetRole.id.asc())).all()
    return [
        {
            "id": r.id,
            "slug": r.slug,
            "title": r.title,
            "description": r.description,
            "required_skills": r.required_skills_json,
            "resume_keywords": r.resume_keywords_json,
        }
        for r in roles
    ]


@router.put("/student/profile", dependencies=[Depends(require_csrf)])
def update_student_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Update student's target role, branch, or graduation year and recompute readiness."""
    role = db.get(TargetRole, payload.target_role_id)
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target role not found.")

    user.target_role_id = role.id
    if payload.branch:
        user.branch = payload.branch
    if payload.graduation_year:
        user.graduation_year = payload.graduation_year
    db.commit()
    db.refresh(user)

    snapshot = compute_and_save_readiness(db, user)
    return {
        "message": "Profile updated.",
        "target_role_id": user.target_role_id,
        "target_role_title": role.title,
        "overall_score": snapshot.overall_score,
    }


@router.get("/student/skills")
def list_student_skills(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List current student's self-rated skills."""
    skills = db.scalars(
        select(StudentSkill)
        .where(StudentSkill.user_id == user.id)
        .order_by(StudentSkill.proficiency.desc(), StudentSkill.skill_name.asc())
    ).all()
    return [
        {
            "id": s.id,
            "skill_name": s.skill_name,
            "category": s.category,
            "proficiency": s.proficiency,
        }
        for s in skills
    ]


@router.post("/student/skills", dependencies=[Depends(require_csrf)])
def upsert_student_skill(
    payload: SkillUpsertRequest,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Add or update a skill rating for the current student and recalculate readiness."""
    norm = payload.skill_name.strip().lower()
    existing = db.scalar(
        select(StudentSkill).where(
            StudentSkill.user_id == user.id,
            StudentSkill.normalized_name == norm,
        )
    )
    if existing:
        existing.skill_name = payload.skill_name
        existing.category = payload.category
        existing.proficiency = payload.proficiency
        skill_obj = existing
    else:
        skill_obj = StudentSkill(
            user_id=user.id,
            skill_name=payload.skill_name,
            normalized_name=norm,
            category=payload.category,
            proficiency=payload.proficiency,
        )
        db.add(skill_obj)

    db.commit()
    db.refresh(skill_obj)
    snapshot = compute_and_save_readiness(db, user)

    return {
        "skill": {
            "id": skill_obj.id,
            "skill_name": skill_obj.skill_name,
            "category": skill_obj.category,
            "proficiency": skill_obj.proficiency,
        },
        "overall_score": snapshot.overall_score,
    }


@router.delete("/student/skills/{skill_id}", dependencies=[Depends(require_csrf)])
def delete_student_skill(
    skill_id: int,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a student skill after verifying strict ownership (IDOR protection)."""
    skill = db.get(StudentSkill, skill_id)
    if not skill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found.")
    if skill.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    db.delete(skill)
    db.commit()
    snapshot = compute_and_save_readiness(db, user)
    return {"message": "Skill removed.", "overall_score": snapshot.overall_score}


def _persist_resume_analysis(
    db: Session,
    user: User,
    raw_text: str,
    filename: str,
) -> dict:
    role = user.target_role
    if not role and user.target_role_id:
        role = db.get(TargetRole, user.target_role_id)

    result = analyze_resume_text(raw_text, role)
    cleaned_name = sanitize_plain_text(filename or "pasted_resume.txt", max_length=160)
    analysis = ResumeAnalysis(
        user_id=user.id,
        filename=cleaned_name,
        raw_text=sanitize_plain_text(raw_text, max_length=30_000),
        ats_score=result.ats_score,
        keyword_match_pct=result.keyword_match_pct,
        section_score=result.section_score,
        verb_score=result.verb_score,
        impact_score=result.impact_score,
        matched_keywords_json=result.matched_keywords,
        missing_keywords_json=result.missing_keywords,
        suggestions_json=result.suggestions,
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)

    snapshot = compute_and_save_readiness(db, user)
    return {
        "id": analysis.id,
        "filename": analysis.filename,
        "ats_score": analysis.ats_score,
        "keyword_match_pct": analysis.keyword_match_pct,
        "section_score": analysis.section_score,
        "verb_score": analysis.verb_score,
        "impact_score": analysis.impact_score,
        "matched_keywords": analysis.matched_keywords_json,
        "missing_keywords": analysis.missing_keywords_json,
        "suggestions": analysis.suggestions_json,
        "word_count": result.word_count,
        "overall_readiness": snapshot.overall_score,
    }


@router.post("/student/resume/analyze", dependencies=[Depends(require_csrf)])
def analyze_pasted_resume(
    payload: ResumeAnalyzeRequest,
    request: Request,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Analyze pasted resume text using rule-based ATS scoring."""
    rate_limiter.check(f"resume:{get_client_ip(request)}", limit=20, window_seconds=60)
    return _persist_resume_analysis(db, user, payload.raw_text, payload.filename)


@router.post("/student/resume/upload", dependencies=[Depends(require_csrf)])
async def upload_resume_file(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Analyze an uploaded UTF-8 .txt or .md resume file with strict size and type limits."""
    settings = get_settings()
    rate_limiter.check(f"resume:{get_client_ip(request)}", limit=20, window_seconds=60)

    filename = (file.filename or "").strip()
    if not filename.lower().endswith((".txt", ".md")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .txt or .md text resume files are supported for upload. You can also paste PDF resume text directly.",
        )

    raw_bytes = await file.read(settings.MAX_RESUME_BYTES + 1)
    if len(raw_bytes) > settings.MAX_RESUME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Resume file exceeds the 100 KB size limit.",
        )

    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be valid UTF-8 plain text.",
        ) from exc

    return _persist_resume_analysis(db, user, decoded, filename)


@router.get("/student/resume/history")
def get_resume_history(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return current student's recent resume analyses."""
    rows = db.scalars(
        select(ResumeAnalysis)
        .where(ResumeAnalysis.user_id == user.id)
        .order_by(ResumeAnalysis.created_at.desc())
        .limit(10)
    ).all()
    return [
        {
            "id": r.id,
            "filename": r.filename,
            "ats_score": r.ats_score,
            "keyword_match_pct": r.keyword_match_pct,
            "section_score": r.section_score,
            "verb_score": r.verb_score,
            "impact_score": r.impact_score,
            "matched_keywords": r.matched_keywords_json,
            "missing_keywords": r.missing_keywords_json,
            "suggestions": r.suggestions_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/student/readiness")
def get_student_readiness(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Return transparent readiness breakdown, skill gaps, and topic quiz stats."""
    breakdown = compute_readiness_for_user(db, user)
    return {
        "overall_score": breakdown.overall_score,
        "skill_score": breakdown.skill_score,
        "quiz_score": breakdown.quiz_score,
        "resume_score": breakdown.resume_score,
        "formula": "0.45 * SkillMatch + 0.35 * QuizPerformance + 0.20 * ResumeATS",
        "gap_details": breakdown.gap_details,
        "topic_performance": breakdown.topic_performance,
        "is_at_risk": breakdown.is_at_risk,
        "risk_reasons": breakdown.risk_reasons,
    }


@router.post("/student/ai-feedback", dependencies=[Depends(require_csrf)])
def get_ai_coaching_feedback(
    request: Request,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Generate personalized explanation via optional Gemini API key or deterministic fallback."""
    rate_limiter.check(f"ai:{get_client_ip(request)}", limit=8, window_seconds=60)
    breakdown = compute_readiness_for_user(db, user)
    latest_resume = db.scalar(
        select(ResumeAnalysis)
        .where(ResumeAnalysis.user_id == user.id)
        .order_by(ResumeAnalysis.created_at.desc())
        .limit(1)
    )
    role = user.target_role or (db.get(TargetRole, user.target_role_id) if user.target_role_id else None)
    result = generate_ai_coach_feedback(user, role, breakdown, latest_resume)
    if latest_resume:
        latest_resume.ai_feedback = result["feedback"]
        db.commit()
    return result
