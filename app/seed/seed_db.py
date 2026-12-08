"""Idempotent database seed script populating roles, 72 questions, demo accounts, and 20 students."""

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import Base, SessionLocal, engine
from app.core.logging import logger
from app.core.security import hash_password
from app.models import (
    QuizAttempt,
    QuizQuestion,
    QuizSession,
    ReadinessSnapshot,
    ResumeAnalysis,
    StudentSkill,
    TargetRole,
    User,
)
from app.services.readiness_service import compute_readiness_for_user
from app.services.resume_service import analyze_resume_text
from app.services.study_plan_service import generate_study_plan

SEED_DIR = Path(__file__).resolve().parent

SAMPLE_STUDENTS = [
    ("Aarav Sharma", "aarav.sharma@campus.edu", "CSE", "software-developer", 0.84),
    ("Priya Nair", "priya.nair@campus.edu", "IT", "data-analyst", 0.78),
    ("Rohan Verma", "rohan.verma@campus.edu", "ECE", "software-developer", 0.41),
    ("Ananya Iyer", "ananya.iyer@campus.edu", "AI/DS", "ml-engineer", 0.88),
    ("Kabir Mehta", "kabir.mehta@campus.edu", "CSE", "cloud-devops", 0.72),
    ("Sneha Kulkarni", "sneha.kulkarni@campus.edu", "IT", "qa-automation", 0.69),
    ("Vikram Rao", "vikram.rao@campus.edu", "Mechanical", "data-analyst", 0.36),
    ("Meera Joshi", "meera.joshi@campus.edu", "CSE", "software-developer", 0.91),
    ("Aditya Patel", "aditya.patel@campus.edu", "ECE", "cloud-devops", 0.44),
    ("Ishita Gupta", "ishita.gupta@campus.edu", "AI/DS", "ml-engineer", 0.75),
    ("Siddharth Menon", "siddharth.menon@campus.edu", "CSE", "software-developer", 0.63),
    ("Neha Deshmukh", "neha.deshmukh@campus.edu", "IT", "data-analyst", 0.82),
    ("Karan Malhotra", "karan.malhotra@campus.edu", "EEE", "qa-automation", 0.38),
    ("Divya Krishnan", "divya.krishnan@campus.edu", "CSE", "ml-engineer", 0.66),
    ("Arjun Reddy", "arjun.reddy@campus.edu", "ECE", "software-developer", 0.54),
    ("Pooja Bhat", "pooja.bhat@campus.edu", "AI/DS", "data-analyst", 0.86),
    ("Nikhil Bansal", "nikhil.bansal@campus.edu", "IT", "cloud-devops", 0.58),
    ("Tanvi Choudhary", "tanvi.choudhary@campus.edu", "CSE", "qa-automation", 0.77),
    ("Harsh Vardhan", "harsh.vardhan@campus.edu", "Mechanical", "software-developer", 0.33),
    ("Riya Sengupta", "riya.sengupta@campus.edu", "IT", "data-analyst", 0.64),
]

DEMO_RESUME_HIGH = """
Education
B.Tech in Computer Science & Engineering, National Institute of Technology (2023 - 2027), CGPA: 8.8/10

Skills
Languages & Frameworks: Python, SQL, PostgreSQL, FastAPI, Django, React, Git, Docker, Linux
Core CS: Data Structures, Algorithms, OOP, REST API, Microservices, Unit Test, Pytest, CI/CD

Experience & Projects
Software Engineering Intern, FinStack Labs (May 2026 - Jul 2026)
- Engineered REST API endpoints in FastAPI and PostgreSQL, reducing p95 latency by 38% across 12,000 daily requests.
- Automated regression integration tests using pytest and Docker, increasing code coverage from 54% to 89%.
- Queried analytics tables with indexed SQL CTEs, saving 6 hours per week in manual reporting.

Campus Placement Portal (Capstone Project)
- Designed and deployed a full-stack application serving 450 students with role-based access control.

Achievements & Certifications
- Finalist, Smart Campus Hackathon 2026 (Top 5 of 120 teams).
- AWS Cloud Practitioner Certified.
"""

DEMO_RESUME_MED = """
Education
Bachelor of Engineering in Information Technology (2023 - 2027), GPA: 7.9/10

Skills
Python, SQL, Pandas, Excel, Git, Tableau, Statistics, Data Cleaning

Projects
Sales Forecasting Dashboard
- Built an interactive reporting dashboard in Tableau analyzing 50,000 rows of retail data.
- Cleaned CSV datasets with Python and Pandas, improving forecast accuracy by 18%.

Achievements
- Completed Google Data Analytics Certificate.
"""

DEMO_RESUME_LOW = """
Education
Final year B.Tech student graduating 2027.

Projects
Worked on a college mini project website using basic HTML and CSS.
Interested in software and analytics placements.
"""


def seed_roles_and_questions(db: Session) -> dict[str, TargetRole]:
    """Seed target roles and 72 quiz questions idempotently."""
    roles_data = json.loads((SEED_DIR / "roles.json").read_text(encoding="utf-8"))
    role_map: dict[str, TargetRole] = {}
    for item in roles_data:
        existing = db.scalar(select(TargetRole).where(TargetRole.slug == item["slug"]))
        if not existing:
            existing = TargetRole(
                slug=item["slug"],
                title=item["title"],
                description=item["description"],
                required_skills_json=item["required_skills"],
                resume_keywords_json=item["resume_keywords"],
                quiz_topics_json=item["quiz_topics"],
            )
            db.add(existing)
            db.flush()
        role_map[existing.slug] = existing

    q_count = db.scalar(select(func.count(QuizQuestion.id))) or 0
    if q_count == 0:
        questions_data = json.loads((SEED_DIR / "questions.json").read_text(encoding="utf-8"))
        for q in questions_data:
            db.add(
                QuizQuestion(
                    topic=q["topic"],
                    difficulty=int(q["difficulty"]),
                    question_text=q["question_text"],
                    options_json=q["options"],
                    correct_index=int(q["correct_index"]),
                    explanation=q["explanation"],
                )
            )
        db.flush()

    db.commit()
    return role_map


def _seed_student_activity(
    db: Session,
    user: User,
    role: TargetRole,
    strength: float,
    all_questions: list[QuizQuestion],
    rng: random.Random,
) -> None:
    """Populate realistic skills, resume, quiz history, snapshots, and study plan for a student."""
    for req in role.required_skills_json:
        target_p = int(req["min_proficiency"])
        prof = max(1, min(5, round(target_p * strength + rng.choice([-1, 0, 0, 1]))))
        db.add(
            StudentSkill(
                user_id=user.id,
                skill_name=req["name"],
                normalized_name=req["name"].strip().lower(),
                category=req.get("category", "Technical"),
                proficiency=prof,
            )
        )

    if strength >= 0.72:
        resume_txt = DEMO_RESUME_HIGH
    elif strength >= 0.52:
        resume_txt = DEMO_RESUME_MED
    else:
        resume_txt = DEMO_RESUME_LOW

    res_eval = analyze_resume_text(resume_txt, role)
    db.add(
        ResumeAnalysis(
            user_id=user.id,
            filename=f"{user.full_name.lower().replace(' ', '_')}_resume.txt",
            raw_text=resume_txt.strip(),
            ats_score=res_eval.ats_score,
            keyword_match_pct=res_eval.keyword_match_pct,
            section_score=res_eval.section_score,
            verb_score=res_eval.verb_score,
            impact_score=res_eval.impact_score,
            matched_keywords_json=res_eval.matched_keywords,
            missing_keywords_json=res_eval.missing_keywords,
            suggestions_json=res_eval.suggestions,
        )
    )

    now = datetime.now(UTC)
    sampled_qs = rng.sample(all_questions, k=min(10, len(all_questions)))
    correct_cnt = 0
    session = QuizSession(
        user_id=user.id,
        topic_filter=None,
        current_difficulty=3 if strength >= 0.75 else (2 if strength >= 0.5 else 1),
        streak=0,
        total_questions=len(sampled_qs),
        answered_count=len(sampled_qs),
        correct_count=0,
        score_pct=0.0,
        status="completed",
        started_at=now - timedelta(days=2, minutes=15),
        completed_at=now - timedelta(days=2),
    )
    db.add(session)
    db.flush()

    for idx, q in enumerate(sampled_qs):
        is_corr = rng.random() < max(0.25, min(0.95, strength))
        if is_corr:
            correct_cnt += 1
        sel = q.correct_index if is_corr else (q.correct_index + 1) % 4
        db.add(
            QuizAttempt(
                session_id=session.id,
                user_id=user.id,
                question_id=q.id,
                selected_index=sel,
                is_correct=is_corr,
                difficulty_at_attempt=q.difficulty,
                answered_at=now - timedelta(days=2, minutes=14 - idx),
            )
        )
    session.correct_count = correct_cnt
    session.score_pct = round((correct_cnt / len(sampled_qs)) * 100.0, 1)
    db.flush()

    db.refresh(user)
    breakdown = compute_readiness_for_user(db, user)

    # Create 4 historical weekly snapshots showing longitudinal progress for cohort trend chart
    for weeks_ago, factor in [(21, 0.78), (14, 0.86), (7, 0.93), (0, 1.0)]:
        hist_overall = round(min(100.0, breakdown.overall_score * factor), 1)
        db.add(
            ReadinessSnapshot(
                user_id=user.id,
                overall_score=hist_overall,
                skill_score=round(min(100.0, breakdown.skill_score * factor), 1),
                quiz_score=round(min(100.0, breakdown.quiz_score * factor), 1),
                resume_score=round(min(100.0, breakdown.resume_score * factor), 1),
                gap_details_json=breakdown.gap_details,
                is_at_risk=hist_overall < 50.0 if weeks_ago > 0 else breakdown.is_at_risk,
                risk_reasons_json=breakdown.risk_reasons,
                computed_at=now - timedelta(days=weeks_ago),
            )
        )

    db.commit()
    generate_study_plan(db, user, weekly_hours=12.0, weeks=4)


def seed_database(db: Session) -> None:
    """Populate roles, question bank, demo admin/student accounts, and 20 cohort students."""
    role_map = seed_roles_and_questions(db)

    existing_users = db.scalar(select(func.count(User.id))) or 0
    if existing_users > 0:
        return

    all_questions = list(db.scalars(select(QuizQuestion)).all())
    rng = random.Random(42)

    # Demo Admin / TPO
    admin = User(
        email="tpo@campus.edu",
        full_name="Dr. Kavita Kulkarni (TPO)",
        password_hash=hash_password("PlacementAdmin@2026"),
        role="admin",
        branch="CSE",
        graduation_year=2027,
        target_role_id=None,
    )
    db.add(admin)

    # Demo Primary Student Account for judges
    swe_role = role_map["software-developer"]
    demo_student = User(
        email="student@campus.edu",
        full_name="Aarav Deshmukh",
        password_hash=hash_password("StudentPilot@2026"),
        role="student",
        branch="CSE",
        graduation_year=2027,
        target_role_id=swe_role.id,
    )
    db.add(demo_student)
    db.flush()
    _seed_student_activity(db, demo_student, swe_role, 0.68, all_questions, rng)

    # 20 realistic cohort students across branches and roles
    for full_name, email, branch, role_slug, strength in SAMPLE_STUDENTS:
        target_role = role_map[role_slug]
        student = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password("CohortPass@2026"),
            role="student",
            branch=branch,
            graduation_year=2027,
            target_role_id=target_role.id,
        )
        db.add(student)
        db.flush()
        _seed_student_activity(db, student, target_role, strength, all_questions, rng)

    logger.info("Seeded database with roles, 72 questions, demo accounts, and 20 cohort students.")


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        seed_database(session)
    print("PlacementPilot database seeded successfully.")
