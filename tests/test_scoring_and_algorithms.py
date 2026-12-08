"""Unit tests for scoring formulas, ATS resume analysis, adaptive difficulty, and plan generation."""

from sqlalchemy import select

from app.models import (
    QuizAttempt,
    QuizQuestion,
    QuizSession,
    ResumeAnalysis,
    TargetRole,
    User,
)
from app.services.ai_service import generate_ai_coach_feedback
from app.services.quiz_service import adjust_difficulty
from app.services.readiness_service import compute_readiness_for_user
from app.services.resume_service import analyze_resume_text
from app.services.study_plan_service import generate_study_plan


def test_empty_resume_edge_case(db_session):
    """Empty or whitespace-only resume produces 0.0 score and actionable guidance."""
    swe = db_session.scalar(select(TargetRole).where(TargetRole.slug == "software-developer"))
    result = analyze_resume_text("   \n\t  ", swe)
    assert result.ats_score == 0.0
    assert result.word_count == 0
    assert len(result.suggestions) >= 2


def test_strong_resume_ats_scoring(db_session):
    """Resume with sections, action verbs, metrics, and role keywords scores strongly."""
    swe = db_session.scalar(select(TargetRole).where(TargetRole.slug == "software-developer"))
    text = """
    Education
    B.Tech Computer Science, CGPA 8.9/10

    Skills
    Python, SQL, FastAPI, Docker, Git, Pytest, REST API, Data Structures, Algorithms, Linux, PostgreSQL, OOP

    Experience & Projects
    - Engineered a FastAPI backend reducing API latency by 45% across 10,000 daily users.
    - Automated 150 pytest unit tests and CI/CD pipelines with Docker and Git.
    - Optimized SQL queries saving 8 hours per week and improved throughput 2x.

    Achievements & Certifications
    - Hackathon Winner among 80 student teams.
    """
    result = analyze_resume_text(text, swe)
    assert result.ats_score >= 70.0
    assert result.section_score == 100.0
    assert result.impact_score >= 75.0
    assert "python" in [k.lower() for k in result.matched_keywords]


def test_zero_skills_readiness_and_at_risk_rule(db_session):
    """Student with zero skills and no quiz/resume scores 0 and is flagged at-risk."""
    bob = db_session.scalar(select(User).where(User.email == "bob@test.edu"))
    breakdown = compute_readiness_for_user(db_session, bob)
    assert breakdown.skill_score == 0.0
    assert breakdown.overall_score == 0.0
    assert breakdown.is_at_risk is True
    assert len(breakdown.risk_reasons) >= 2


def test_transparent_readiness_formula_weights(db_session):
    """Verify Readiness = 0.45 * Skill + 0.35 * Quiz + 0.20 * Resume exactly."""
    alice = db_session.scalar(select(User).where(User.email == "alice@test.edu"))
    # Add resume analysis with known 80.0 score
    db_session.add(
        ResumeAnalysis(
            user_id=alice.id,
            filename="test.txt",
            raw_text="Education Skills Python",
            ats_score=80.0,
            keyword_match_pct=70.0,
            section_score=80.0,
            verb_score=80.0,
            impact_score=90.0,
            matched_keywords_json=["python"],
            missing_keywords_json=["sql"],
            suggestions_json=["Add SQL projects."],
        )
    )
    q = db_session.scalar(select(QuizQuestion).where(QuizQuestion.difficulty == 2).limit(1))
    qs = QuizSession(
        user_id=alice.id,
        topic_filter=None,
        current_difficulty=2,
        streak=1,
        total_questions=1,
        answered_count=1,
        correct_count=1,
        score_pct=100.0,
        status="completed",
    )
    db_session.add(qs)
    db_session.flush()
    db_session.add(
        QuizAttempt(
            session_id=qs.id,
            user_id=alice.id,
            question_id=q.id,
            selected_index=q.correct_index,
            is_correct=True,
            difficulty_at_attempt=2,
        )
    )
    db_session.commit()
    db_session.refresh(alice)

    breakdown = compute_readiness_for_user(db_session, alice)
    expected = round(0.45 * breakdown.skill_score + 0.35 * breakdown.quiz_score + 0.20 * breakdown.resume_score, 1)
    assert breakdown.overall_score == expected
    assert breakdown.resume_score == 80.0
    assert breakdown.quiz_score == 100.0


def test_adaptive_difficulty_progression():
    """Verify adaptive staircase: 2 consecutive correct -> up, wrong -> immediate down, clamped [1, 3]."""
    diff, streak = adjust_difficulty(2, 0, True)
    assert (diff, streak) == (2, 1)

    diff, streak = adjust_difficulty(diff, streak, True)
    assert (diff, streak) == (3, 0)

    # Stay clamped at max 3
    diff, streak = adjust_difficulty(3, 1, True)
    assert diff == 3

    # Wrong answer steps down immediately
    diff, streak = adjust_difficulty(3, 0, False)
    assert (diff, streak) == (2, 0)

    diff, streak = adjust_difficulty(1, 0, False)
    assert diff == 1


def test_study_plan_prioritizes_weakest_high_weight_skills(db_session):
    """Study plan puts high-weight missing skills at highest priority in Week 1."""
    alice = db_session.scalar(select(User).where(User.email == "alice@test.edu"))
    # Alice already has Python=4, so DSA (weight 25%, prof 0) must rank above Python
    items = generate_study_plan(db_session, alice, weekly_hours=12.0, weeks=4)
    assert len(items) == 12
    week1 = [i for i in items if i.week_number == 1]
    assert len(week1) == 3
    assert week1[0].skill_name == "Data Structures & Algorithms"
    assert sum(i.hours_allocated for i in week1) >= 11.0


def test_ai_coach_deterministic_fallback(db_session):
    """Without GEMINI_API_KEY, coaching service cleanly returns rule-based explanation."""
    alice = db_session.scalar(select(User).where(User.email == "alice@test.edu"))
    breakdown = compute_readiness_for_user(db_session, alice)
    res = generate_ai_coach_feedback(alice, alice.target_role, breakdown, None)
    assert res["source"] == "rule_based"
    assert "Readiness Summary" in res["feedback"]
