"""TPO / Admin cohort analytics, filtering, at-risk roster, and CSV export routes."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.routers.deps import require_admin
from app.services.analytics_service import (
    export_cohort_csv,
    get_cohort_analytics,
    get_paginated_students,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/analytics")
def cohort_analytics(
    role_id: int | None = Query(default=None, ge=1),
    branch: str | None = Query(default=None, max_length=40),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return cached cohort analytics for TPO dashboard charts."""
    return get_cohort_analytics(db, role_id=role_id, branch=branch)


@router.get("/students")
def list_cohort_students(
    role_id: int | None = Query(default=None, ge=1),
    branch: str | None = Query(default=None, max_length=40),
    risk_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return paginated student readiness and risk table."""
    return get_paginated_students(
        db,
        role_id=role_id,
        branch=branch,
        risk_only=risk_only,
        page=page,
        page_size=page_size,
    )


@router.get("/export.csv")
def download_cohort_csv(
    role_id: int | None = Query(default=None, ge=1),
    branch: str | None = Query(default=None, max_length=40),
    risk_only: bool = Query(default=False),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Download filtered cohort readiness report as formula-safe CSV."""
    csv_body = export_cohort_csv(db, role_id=role_id, branch=branch, risk_only=risk_only)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="placement_pilot_cohort.csv"'},
    )
