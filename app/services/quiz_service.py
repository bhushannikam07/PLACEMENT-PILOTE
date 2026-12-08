"""Adaptive mock quiz engine adjusting difficulty dynamically from student responses."""

import random
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import QuizAttempt, QuizQuestion, QuizSession, User
from app.services.readiness_service import compute_and_save_readiness


def adjust_difficulty(current_difficulty: int, streak: int, is_correct: bool) -> tuple[int, int]:
    """Compute next (difficulty, streak) using responsive adaptive staircase logic.

    Rules:
      - Correct answer increments positive streak; 2 consecutive correct answers step difficulty up (max 3).
      - Incorrect answer immediately steps difficulty down by 1 (min 1) to reinforce fundamentals.
    Time complexity: O(1), Space complexity: O(1).
    """
    if is_correct:
        new_streak = streak + 1 if streak > 0 else 1
        if new_streak >= 2 and current_difficulty < 3:
            return current_difficulty + 1, 0
        return current_difficulty, new_streak

    new_difficulty = max(1, current_difficulty - 1)
    return new_difficulty, 0


def start_quiz_session(
    db: Session,
    user: User,
    topic_filter: str = "All",
    total_questions: int = 10,
) -> QuizSession:
    """Create a new adaptive quiz session starting at Medium difficulty (2)."""
    normalized_filter = None if topic_filter == "All" else topic_filter
    available_count_q = select(QuizQuestion.id)
    if normalized_filter:
        available_count_q = available_count_q.where(QuizQuestion.topic == normalized_filter)
    available_ids = db.scalars(available_count_q).all()
    if not available_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No questions available for the selected topic.",
        )

    capped_total = min(total_questions, len(available_ids))
    session = QuizSession(
        user_id=user.id,
        topic_filter=normalized_filter,
        current_difficulty=2,
        streak=0,
        total_questions=capped_total,
        answered_count=0,
        correct_count=0,
        score_pct=0.0,
        status="in_progress",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_next_question(db: Session, session: QuizSession) -> QuizQuestion | None:
    """Select an unanswered question matching session's current adaptive difficulty.

    Falls back to nearest available difficulty if the exact tier is exhausted.
    Time complexity: O(Q) where Q is candidate pool size; Space complexity: O(A) for answered IDs.
    """
    if session.status == "completed" or session.answered_count >= session.total_questions:
        return None

    answered_ids = set(
        db.scalars(select(QuizAttempt.question_id).where(QuizAttempt.session_id == session.id)).all()
    )

    base_stmt = select(QuizQuestion)
    if session.topic_filter:
        base_stmt = base_stmt.where(QuizQuestion.topic == session.topic_filter)

    candidates = db.scalars(base_stmt).all()
    unanswered = [q for q in candidates if q.id not in answered_ids]
    if not unanswered:
        return None

    # Order difficulty preference by closeness to current adaptive level
    target = session.current_difficulty
    tier_order = sorted({1, 2, 3}, key=lambda d: (abs(d - target), -d))
    for tier in tier_order:
        tier_pool = [q for q in unanswered if q.difficulty == tier]
        if tier_pool:
            return random.choice(tier_pool)
    return random.choice(unanswered)


def submit_quiz_answer(
    db: Session,
    user: User,
    session_id: int,
    question_id: int,
    selected_index: int,
) -> dict:
    """Record an attempt, update adaptive difficulty, and recompute readiness when completed."""
    session = db.scalar(
        select(QuizSession)
        .options(selectinload(QuizSession.attempts))
        .where(QuizSession.id == session_id)
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz session not found.")
    if session.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this quiz session.")
    if session.status == "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quiz session already completed.")

    question = db.get(QuizQuestion, question_id)
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    already_answered = any(a.question_id == question_id for a in session.attempts)
    if already_answered:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Question already answered in this session.")

    is_correct = selected_index == question.correct_index
    difficulty_before = session.current_difficulty
    next_diff, next_streak = adjust_difficulty(difficulty_before, session.streak, is_correct)

    attempt = QuizAttempt(
        session_id=session.id,
        user_id=user.id,
        question_id=question.id,
        selected_index=selected_index,
        is_correct=is_correct,
        difficulty_at_attempt=difficulty_before,
    )
    db.add(attempt)

    session.answered_count += 1
    if is_correct:
        session.correct_count += 1
    session.current_difficulty = next_diff
    session.streak = next_streak
    session.score_pct = round((session.correct_count / session.answered_count) * 100.0, 1)

    completed = session.answered_count >= session.total_questions
    if completed:
        session.status = "completed"
        session.completed_at = datetime.now(UTC)

    db.commit()
    db.refresh(session)

    if completed:
        compute_and_save_readiness(db, user)

    return {
        "session_id": session.id,
        "question_id": question.id,
        "is_correct": is_correct,
        "correct_index": question.correct_index,
        "explanation": question.explanation,
        "answered_count": session.answered_count,
        "total_questions": session.total_questions,
        "correct_count": session.correct_count,
        "score_pct": session.score_pct,
        "previous_difficulty": difficulty_before,
        "next_difficulty": session.current_difficulty,
        "completed": completed,
    }
