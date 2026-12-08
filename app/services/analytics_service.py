"""TPO Cohort analytics service with eager loading, TTL caching, pagination, and CSV export."""

import csv
import io
from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.cache import analytics_cache
from app.core.config import get_settings
from app.core.security import safe_csv_cell
from app.models import QuizAttempt, ReadinessSnapshot, User


def _load_filtered_students(
    db: Session,
    role_id: int | None = None,
    branch: str | None = None,
) -> list[User]:
    """Eager-load student cohort with target roles, snapshots, and quiz sessions (no N+1)."""
    stmt = (
        select(User)
        .options(
            selectinload(User.target_role),
            selectinload(User.readiness_snapshots),
            selectinload(User.quiz_sessions),
            selectinload(User.resume_analyses),
        )
        .where(User.role == "student")
        .order_by(User.full_name.asc())
    )
    if role_id is not None:
        stmt = stmt.where(User.target_role_id == role_id)
    if branch and branch != "All":
        stmt = stmt.where(User.branch == branch)
    return list(db.scalars(stmt).all())


def get_cohort_analytics(
    db: Session,
    role_id: int | None = None,
    branch: str | None = None,
) -> dict:
    """Compute cohort-wide TPO analytics with TTL caching."""
    settings = get_settings()
    cache_key = f"cohort:analytics:{role_id or 'all'}:{branch or 'all'}"
    cached = analytics_cache.get(cache_key)
    if cached is not None:
        return cached

    students = _load_filtered_students(db, role_id=role_id, branch=branch)
    student_ids = [s.id for s in students]

    distribution = {
        "0-39 (Critical)": 0,
        "40-59 (Developing)": 0,
        "60-79 (Job Ready)": 0,
        "80-100 (Top Tier)": 0,
    }
    gap_counter: Counter[str] = Counter()
    overall_scores: list[float] = []
    at_risk_count = 0

    for student in students:
        latest = student.readiness_snapshots[0] if student.readiness_snapshots else None
        score = latest.overall_score if latest else 0.0
        overall_scores.append(score)

        if latest and latest.is_at_risk or not latest:
            at_risk_count += 1

        if score < 40:
            distribution["0-39 (Critical)"] += 1
        elif score < 60:
            distribution["40-59 (Developing)"] += 1
        elif score < 80:
            distribution["60-79 (Job Ready)"] += 1
        else:
            distribution["80-100 (Top Tier)"] += 1

        if latest:
            for gap in latest.gap_details_json:
                if gap.get("gap_levels", 0) > 0:
                    gap_counter[gap["skill_name"]] += 1

    # Quiz performance by topic across filtered cohort
    topic_totals: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})
    if student_ids:
        attempts = db.scalars(
            select(QuizAttempt)
            .options(selectinload(QuizAttempt.question))
            .where(QuizAttempt.user_id.in_(student_ids))
        ).all()
        for att in attempts:
            topic = att.question.topic if att.question else "General"
            topic_totals[topic]["total"] += 1
            if att.is_correct:
                topic_totals[topic]["correct"] += 1

    topic_performance = []
    for topic in ["Aptitude", "SQL", "Python", "CS Fundamentals"]:
        stats = topic_totals.get(topic, {"correct": 0, "total": 0})
        avg_pct = round((stats["correct"] / stats["total"]) * 100.0, 1) if stats["total"] > 0 else 0.0
        topic_performance.append(
            {
                "topic": topic,
                "avg_accuracy_pct": avg_pct,
                "attempts": stats["total"],
            }
        )

    # Trend over time grouped by snapshot date
    trend_buckets: dict[str, list[float]] = defaultdict(list)
    if student_ids:
        snaps = db.scalars(
            select(ReadinessSnapshot)
            .where(ReadinessSnapshot.user_id.in_(student_ids))
            .order_by(ReadinessSnapshot.computed_at.asc())
        ).all()
        for snap in snaps:
            day_label = snap.computed_at.strftime("%b %d")
            trend_buckets[day_label].append(snap.overall_score)

    trend_series = [
        {"date": day, "avg_readiness": round(sum(vals) / len(vals), 1)}
        for day, vals in list(trend_buckets.items())[-8:]
    ]

    top_gaps = [{"skill_name": skill, "student_count": count} for skill, count in gap_counter.most_common(6)]
    avg_readiness = round(sum(overall_scores) / len(overall_scores), 1) if overall_scores else 0.0

    result = {
        "total_students": len(students),
        "avg_readiness": avg_readiness,
        "at_risk_count": at_risk_count,
        "ready_count": distribution["60-79 (Job Ready)"] + distribution["80-100 (Top Tier)"],
        "distribution": distribution,
        "top_skill_gaps": top_gaps,
        "topic_performance": topic_performance,
        "trend": trend_series,
    }
    analytics_cache.set(cache_key, result, ttl_seconds=settings.ANALYTICS_CACHE_TTL_SECONDS)
    return result


def get_paginated_students(
    db: Session,
    role_id: int | None = None,
    branch: str | None = None,
    risk_only: bool = False,
    page: int = 1,
    page_size: int = 15,
) -> dict:
    """Return paginated student readiness records for the TPO table."""
    students = _load_filtered_students(db, role_id=role_id, branch=branch)
    rows: list[dict] = []

    for student in students:
        latest = student.readiness_snapshots[0] if student.readiness_snapshots else None
        is_at_risk = latest.is_at_risk if latest else True
        if risk_only and not is_at_risk:
            continue

        top_missing = []
        if latest:
            top_missing = [
                g["skill_name"] for g in latest.gap_details_json if g.get("gap_levels", 0) > 0
            ][:3]

        rows.append(
            {
                "id": student.id,
                "full_name": student.full_name,
                "email": student.email,
                "branch": student.branch,
                "graduation_year": student.graduation_year,
                "target_role": student.target_role.title if student.target_role else "Unassigned",
                "overall_score": latest.overall_score if latest else 0.0,
                "skill_score": latest.skill_score if latest else 0.0,
                "quiz_score": latest.quiz_score if latest else 0.0,
                "resume_score": latest.resume_score if latest else 0.0,
                "is_at_risk": is_at_risk,
                "risk_reasons": latest.risk_reasons_json if latest else ["No assessment baseline yet."],
                "top_gaps": top_missing,
            }
        )

    total = len(rows)
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "items": rows[start:end],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


def export_cohort_csv(
    db: Session,
    role_id: int | None = None,
    branch: str | None = None,
    risk_only: bool = False,
) -> str:
    """Export filtered cohort readiness report as formula-safe CSV."""
    data = get_paginated_students(
        db,
        role_id=role_id,
        branch=branch,
        risk_only=risk_only,
        page=1,
        page_size=5000,
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Student ID",
            "Full Name",
            "Email",
            "Branch",
            "Grad Year",
            "Target Role",
            "Overall Readiness",
            "Skill Score",
            "Quiz Score",
            "Resume ATS",
            "At Risk",
            "Top Skill Gaps",
        ]
    )
    for row in data["items"]:
        writer.writerow(
            [
                safe_csv_cell(row["id"]),
                safe_csv_cell(row["full_name"]),
                safe_csv_cell(row["email"]),
                safe_csv_cell(row["branch"]),
                safe_csv_cell(row["graduation_year"]),
                safe_csv_cell(row["target_role"]),
                safe_csv_cell(row["overall_score"]),
                safe_csv_cell(row["skill_score"]),
                safe_csv_cell(row["quiz_score"]),
                safe_csv_cell(row["resume_score"]),
                safe_csv_cell("Yes" if row["is_at_risk"] else "No"),
                safe_csv_cell("; ".join(row["top_gaps"])),
            ]
        )
    return output.getvalue()
