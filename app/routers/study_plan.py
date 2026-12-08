"""Personalized weekly study plan API routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import StudyPlanItem, User
from app.routers.deps import require_csrf, require_student
from app.schemas.student import StudyPlanGenerateRequest, StudyPlanStatusRequest
from app.services.study_plan_service import generate_study_plan

router = APIRouter(prefix="/api/study-plan", tags=["study-plan"])


def _serialize_item(item: StudyPlanItem) -> dict:
    return {
        "id": item.id,
        "week_number": item.week_number,
        "skill_name": item.skill_name,
        "topic": item.topic,
        "priority_score": item.priority_score,
        "hours_allocated": item.hours_allocated,
        "action_title": item.action_title,
        "resource_hint": item.resource_hint,
        "status": item.status,
    }


@router.get("")
def get_study_plan(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return current student's study plan items ordered by week and priority."""
    items = db.scalars(
        select(StudyPlanItem)
        .where(StudyPlanItem.user_id == user.id)
        .order_by(StudyPlanItem.week_number.asc(), StudyPlanItem.priority_score.desc())
    ).all()
    return [_serialize_item(item) for item in items]


@router.post("/generate", dependencies=[Depends(require_csrf)])
def rebuild_study_plan(
    payload: StudyPlanGenerateRequest,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Generate a personalized weekly study plan prioritizing weakest high-weight skills."""
    items = generate_study_plan(
        db,
        user,
        weekly_hours=payload.weekly_hours,
        weeks=payload.weeks,
    )
    return [_serialize_item(item) for item in items]


@router.patch("/{item_id}", dependencies=[Depends(require_csrf)])
def update_study_plan_item(
    item_id: int,
    payload: StudyPlanStatusRequest,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    """Update status of a study plan task after verifying ownership."""
    item = db.get(StudyPlanItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan task not found.")
    if item.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    item.status = payload.status
    db.commit()
    db.refresh(item)
    return _serialize_item(item)
