"""Transparent readiness scoring, skill-gap detection, and at-risk classification service."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.cache import analytics_cache
from app.models import QuizAttempt, ReadinessSnapshot, ResumeAnalysis, TargetRole, User


@dataclass(frozen=True)
class ReadinessBreakdown:
    """Complete readiness computation with transparent sub-scores and risk diagnostics."""

    overall_score: float
    skill_score: float
    quiz_score: float
    resume_score: float
    gap_details: list[dict]
    topic_performance: dict[str, dict]
    is_at_risk: bool
    risk_reasons: list[str]
    has_quiz_history: bool
    has_resume: bool


def _match_student_skill_proficiency(
    required_name: str,
    student_skills_map: dict[str, int],
) -> int:
    """Match a required role skill against a student's skill map (exact or token overlap)."""
    req_norm = required_name.strip().lower()
    if req_norm in student_skills_map:
        return student_skills_map[req_norm]

    req_tokens = [tok for tok in req_norm.replace("&", " ").split() if len(tok) > 2]
    best = 0
    for s_norm, prof in student_skills_map.items():
        if req_norm in s_norm or s_norm in req_norm or req_tokens and any(tok in s_norm for tok in req_tokens):
            best = max(best, prof)
    return best


def compute_readiness_for_user(db: Session, user: User) -> ReadinessBreakdown:
    """Compute a student's readiness score (0-100) using a transparent weighted formula.

    Formula:
      Overall Readiness = 0.45 * SkillMatchScore + 0.35 * QuizPerformanceScore + 0.20 * ResumeATSScore

    At-Risk Rule (any condition triggers at-risk flag):
      1. Overall readiness < 50.0
      2. Completed quiz performance < 45.0 (or no quizzes taken and skill_score < 50.0)
      3. Two or more high-weight skills (weight >= 0.18) have >= 2 proficiency levels gap.
    """
    role = user.target_role
    if role is None and user.target_role_id is not None:
        role = db.get(TargetRole, user.target_role_id)
    if role is None:
        role = db.scalar(select(TargetRole).order_by(TargetRole.id.asc()))

    student_skills_map = {s.normalized_name: s.proficiency for s in user.skills}

    gap_details: list[dict] = []
    weighted_skill_sum = 0.0
    total_weight = 0.0
    severe_high_weight_gaps = 0

    required_skills = role.required_skills_json if role else []
    for req in required_skills:
        name = req["name"]
        weight = float(req.get("weight", 0.2))
        min_prof = int(req.get("min_proficiency", 3))
        quiz_topic = req.get("quiz_topic", "CS Fundamentals")
        current_prof = _match_student_skill_proficiency(name, student_skills_map)

        ratio = min(1.0, current_prof / max(1, min_prof))
        weighted_skill_sum += weight * ratio
        total_weight += weight

        gap_levels = max(0, min_prof - current_prof)
        if weight >= 0.18 and gap_levels >= 2:
            severe_high_weight_gaps += 1

        gap_details.append(
            {
                "skill_name": name,
                "category": req.get("category", "Technical"),
                "quiz_topic": quiz_topic,
                "weight": round(weight * 100, 1),
                "current_proficiency": current_prof,
                "required_proficiency": min_prof,
                "gap_levels": gap_levels,
                "match_pct": round(ratio * 100.0, 1),
            }
        )

    skill_score = round((weighted_skill_sum / total_weight) * 100.0, 1) if total_weight > 0 else 0.0

    # Quiz performance across all attempts (difficulty-weighted)
    attempts = db.scalars(
        select(QuizAttempt)
        .options(selectinload(QuizAttempt.question))
        .where(QuizAttempt.user_id == user.id)
    ).all()

    topic_stats: dict[str, dict] = {}
    diff_weights = {1: 0.85, 2: 1.0, 3: 1.15}
    weighted_correct = 0.0
    weighted_total = 0.0

    for att in attempts:
        topic = att.question.topic if att.question else "General"
        bucket = topic_stats.setdefault(topic, {"correct": 0, "total": 0, "accuracy_pct": 0.0})
        bucket["total"] += 1
        if att.is_correct:
            bucket["correct"] += 1

        w = diff_weights.get(att.difficulty_at_attempt, 1.0)
        weighted_total += w
        if att.is_correct:
            weighted_correct += w

    for bucket in topic_stats.values():
        bucket["accuracy_pct"] = round((bucket["correct"] / max(1, bucket["total"])) * 100.0, 1)

    completed_sessions = [s for s in user.quiz_sessions if s.status == "completed"]
    has_quiz_history = len(attempts) > 0 or len(completed_sessions) > 0

    if weighted_total > 0:
        quiz_score = round(min(100.0, (weighted_correct / weighted_total) * 100.0), 1)
    elif completed_sessions:
        quiz_score = round(
            sum(s.score_pct for s in completed_sessions) / len(completed_sessions), 1
        )
    else:
        quiz_score = 0.0

    latest_resume = db.scalar(
        select(ResumeAnalysis)
        .where(ResumeAnalysis.user_id == user.id)
        .order_by(ResumeAnalysis.created_at.desc())
        .limit(1)
    )
    has_resume = latest_resume is not None
    resume_score = round(latest_resume.ats_score, 1) if latest_resume else 0.0

    overall_score = round(0.45 * skill_score + 0.35 * quiz_score + 0.20 * resume_score, 1)

    risk_reasons: list[str] = []
    if overall_score < 50.0:
        risk_reasons.append(f"Overall readiness ({overall_score}%) is below the 50% threshold.")
    if has_quiz_history and quiz_score < 45.0:
        risk_reasons.append(f"Mock quiz performance ({quiz_score}%) is below 45%.")
    elif not has_quiz_history and skill_score < 50.0:
        risk_reasons.append("No mock quiz baseline recorded and skill coverage is below 50%.")
    if severe_high_weight_gaps >= 2:
        risk_reasons.append(
            f"{severe_high_weight_gaps} core role skills are 2+ proficiency levels below target."
        )

    is_at_risk = len(risk_reasons) > 0

    return ReadinessBreakdown(
        overall_score=overall_score,
        skill_score=skill_score,
        quiz_score=quiz_score,
        resume_score=resume_score,
        gap_details=gap_details,
        topic_performance=topic_stats,
        is_at_risk=is_at_risk,
        risk_reasons=risk_reasons,
        has_quiz_history=has_quiz_history,
        has_resume=has_resume,
    )


def compute_and_save_readiness(db: Session, user: User) -> ReadinessSnapshot:
    """Recompute readiness breakdown, persist a snapshot, and invalidate cohort cache."""
    db.refresh(user)
    breakdown = compute_readiness_for_user(db, user)
    snapshot = ReadinessSnapshot(
        user_id=user.id,
        overall_score=breakdown.overall_score,
        skill_score=breakdown.skill_score,
        quiz_score=breakdown.quiz_score,
        resume_score=breakdown.resume_score,
        gap_details_json=breakdown.gap_details,
        is_at_risk=breakdown.is_at_risk,
        risk_reasons_json=breakdown.risk_reasons,
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    analytics_cache.invalidate_prefix("cohort:")
    return snapshot
