import logging
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.services import action_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/actions", tags=["actions"])


def _meta(request_id: str | None = None) -> dict:
    return {
        "request_id": request_id or str(uuid4()),
        "timestamp": datetime.utcnow().isoformat(),
    }


class DraftActionRequest(BaseModel):
    document_id: str
    obligation_id: str | None = None
    action_type: str = Field(pattern=r"^(email|letter|cancellation|summary)$")


class CalendarActionRequest(BaseModel):
    document_id: str
    obligation_id: str | None = None


class SaveDraftRequest(BaseModel):
    document_id: str = Field(min_length=1)
    obligation_id: str = Field(min_length=1)
    action_type: str = Field(pattern=r"^(email|letter|cancellation|summary|calendar)$")
    generated_text: str = Field(min_length=1)


@router.post("/draft", status_code=status.HTTP_200_OK)
async def draft_action(
    body: DraftActionRequest,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    request_id = str(uuid4())
    try:
        result = await action_service.generate(
            user_id=uid,
            db=db,
            document_id=body.document_id,
            obligation_id=body.obligation_id,
            action_type=body.action_type,
        )
        return {"data": result.model_dump(), "meta": _meta(request_id)}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "draft_action unhandled",
            extra={"user_id": uid[:8], "request_id": request_id},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "data": {"response_state": "technical_unavailable"},
                "meta": _meta(request_id),
            },
        ) from exc


@router.post("/save", status_code=status.HTTP_201_CREATED)
async def save_action_draft(
    body: SaveDraftRequest,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    request_id = str(uuid4())
    try:
        saved = await action_service.save_draft(
            user_id=uid,
            db=db,
            document_id=body.document_id,
            obligation_id=body.obligation_id,
            action_type=body.action_type,
            generated_text=body.generated_text,
        )
        if saved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "data": {
                        "response_state": "no_result",
                        "refusal_reason": "Document not found in your vault.",
                    },
                    "meta": _meta(request_id),
                },
            )
        return {"data": saved.model_dump(), "meta": _meta(request_id)}
    except action_service.DraftValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "data": {"response_state": "invalid", "refusal_reason": exc.detail},
                "meta": _meta(request_id),
            },
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "save_action_draft unhandled",
            extra={"user_id": uid[:8], "request_id": request_id},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "data": {"response_state": "technical_unavailable"},
                "meta": _meta(request_id),
            },
        ) from exc


@router.post("/calendar", status_code=status.HTTP_200_OK)
async def calendar_action(
    body: CalendarActionRequest,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    request_id = str(uuid4())
    try:
        result = await action_service.generate(
            user_id=uid,
            db=db,
            document_id=body.document_id,
            obligation_id=body.obligation_id,
            action_type="calendar",
        )
        return {"data": result.model_dump(), "meta": _meta(request_id)}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "calendar_action unhandled",
            extra={"user_id": uid[:8], "request_id": request_id},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "data": {"response_state": "technical_unavailable"},
                "meta": _meta(request_id),
            },
        ) from exc
