"""Adaptive mock quiz API routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import rate_limiter
from app.models import QuizSession, User
from app.routers.deps import get_client_ip, require_csrf, require_student
from app.schemas.student import QuizAnswerRequest, QuizStartRequest
from app.services.quiz_service import get_next_question, start_quiz_session, submit_quiz_answer

router = APIRouter(prefix="/api/quiz", tags=["quiz"])


@router.post("/start", dependencies=[Depends(require_csrf)])
def start_quiz(
    payload: QuizStartRequest,
    request: Request,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Start a new adaptive quiz session."""
    rate_limiter.check(f"quiz:{get_client_ip(request)}", limit=20, window_seconds=60)
    session = start_quiz_session(
        db,
        user,
        topic_filter=payload.topic_filter,
        total_questions=payload.total_questions,
    )
    return {
        "session_id": session.id,
        "topic_filter": session.topic_filter or "All",
        "total_questions": session.total_questions,
        "current_difficulty": session.current_difficulty,
        "status": session.status,
    }


@router.get("/{session_id}/next")
def fetch_next_question(
    session_id: int,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Return the next adaptive question for an owned quiz session."""
    session = db.get(QuizSession, session_id)
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz session not found.")
    if session.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    question = get_next_question(db, session)
    if not question:
        return {
            "completed": True,
            "session_id": session.id,
            "answered_count": session.answered_count,
            "total_questions": session.total_questions,
            "correct_count": session.correct_count,
            "score_pct": session.score_pct,
        }

    difficulty_labels = {1: "Easy", 2: "Medium", 3: "Hard"}
    return {
        "completed": False,
        "session_id": session.id,
        "answered_count": session.answered_count,
        "total_questions": session.total_questions,
        "current_difficulty": session.current_difficulty,
        "difficulty_label": difficulty_labels.get(question.difficulty, "Medium"),
        "question": {
            "id": question.id,
            "topic": question.topic,
            "difficulty": question.difficulty,
            "question_text": question.question_text,
            "options": question.options_json,
        },
    }


@router.post("/{session_id}/answer", dependencies=[Depends(require_csrf)])
def submit_answer(
    session_id: int,
    payload: QuizAnswerRequest,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Submit an answer and receive adaptive feedback and next difficulty level."""
    return submit_quiz_answer(
        db=db,
        user=user,
        session_id=session_id,
        question_id=payload.question_id,
        selected_index=payload.selected_index,
    )


@router.get("/history")
def quiz_history(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return recent quiz sessions for the authenticated student."""
    sessions = db.scalars(
        select(QuizSession)
        .where(QuizSession.user_id == user.id)
        .order_by(QuizSession.started_at.desc())
        .limit(15)
    ).all()
    return [
        {
            "id": s.id,
            "topic_filter": s.topic_filter or "All Topics",
            "answered_count": s.answered_count,
            "total_questions": s.total_questions,
            "correct_count": s.correct_count,
            "score_pct": s.score_pct,
            "status": s.status,
            "started_at": s.started_at.isoformat(),
        }
        for s in sessions
    ]
