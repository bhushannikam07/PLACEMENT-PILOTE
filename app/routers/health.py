"""Health check endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
@router.get("/api/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    """Verify service and database connectivity."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "placement-pilot"}
