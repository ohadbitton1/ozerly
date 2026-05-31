"""Admin endpoints for Q&A audit sessions, thresholds, and incidents."""

from datetime import datetime
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.core.database import get_db_session
from app.models.db import ConfidenceThreshold
from app.services import audit_service

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _meta() -> dict:
    return {"request_id": str(uuid4()), "timestamp": datetime.utcnow().isoformat()}


async def verify_admin_token(x_admin_token: Optional[str] = Header(default=None)) -> None:
    """Validate the static admin token from the X-Admin-Token header."""
    if x_admin_token != settings.admin_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid admin token",
        )


@router.get("/sessions", status_code=status.HTTP_200_OK)
async def list_sessions(
    limit: int = 50,
    offset: int = 0,
    _: None = Depends(verify_admin_token),
    db: AsyncSession = Depends(get_db_session),
):
    sessions = await audit_service.list_sessions(db, limit=limit, offset=offset)
    return {"data": [session.model_dump() for session in sessions], "meta": _meta()}


class ThresholdUpdateRequest(BaseModel):
    category: str = Field(..., min_length=1)
    query_type: Optional[str] = None
    low_threshold: float = Field(..., ge=0.0, le=1.0)
    high_threshold: float = Field(..., ge=0.0, le=1.0)


@router.patch("/thresholds", status_code=status.HTTP_200_OK)
async def upsert_threshold(
    body: ThresholdUpdateRequest,
    _: None = Depends(verify_admin_token),
    db: AsyncSession = Depends(get_db_session),
):
    result = await db.execute(
        select(ConfidenceThreshold).where(ConfidenceThreshold.category == body.category)
    )
    threshold = result.scalar_one_or_none()
    if threshold is None:
        threshold = ConfidenceThreshold(
            category=body.category,
            query_type=body.query_type,
            low_threshold=body.low_threshold,
            high_threshold=body.high_threshold,
        )
        db.add(threshold)
    else:
        threshold.low_threshold = body.low_threshold
        threshold.high_threshold = body.high_threshold
        if body.query_type is not None:
            threshold.query_type = body.query_type
    await db.flush()
    await db.commit()
    return {"data": threshold.model_dump(), "meta": _meta()}


class IncidentCreateRequest(BaseModel):
    session_id: Optional[str] = None
    category: str = Field(..., min_length=1, max_length=64)
    description: str = Field(..., min_length=1)
    severity: Literal["low", "medium", "high", "critical"]
    created_by: str = Field(..., min_length=1, max_length=128)


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
async def create_incident(
    body: IncidentCreateRequest,
    _: None = Depends(verify_admin_token),
    db: AsyncSession = Depends(get_db_session),
):
    incident_data = body.model_dump()
    await audit_service.insert_incident(db, incident_data)
    return {"data": incident_data, "meta": _meta()}


@router.get("/incidents", status_code=status.HTTP_200_OK)
async def list_incidents(
    limit: int = 50,
    offset: int = 0,
    _: None = Depends(verify_admin_token),
    db: AsyncSession = Depends(get_db_session),
):
    incidents = await audit_service.list_incidents(db, limit=limit, offset=offset)
    return {"data": [incident.model_dump() for incident in incidents], "meta": _meta()}
