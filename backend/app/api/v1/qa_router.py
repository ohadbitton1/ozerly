"""Q&A endpoint for grounded household document answers.

Authentication: Firebase JWT via get_current_uid().
user_id is never sourced from the request body.

Response state classification (Phase 3 follow-up):
- success                — answer with citations and confidence label
- partial_result         — incomplete list or partially-answerable verdict
- no_result              — answerability gate or evidence filter rejected
- technical_unavailable  — LLM/Redis/Qdrant misconfigured or unreachable
- validation_error       — Pydantic validation on the request body
"""

import logging
from datetime import datetime
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, ValidationError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.services import qa_service
from app.services.grounded_generator import TechnicalUnavailable

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/qa", tags=["qa"])

_TECHNICAL_UNAVAILABLE_COPY = (
    "Answers aren't available right now. Your vault is still here."
)


def _meta(request_id: str | None = None) -> dict:
    return {
        "request_id": request_id or str(uuid4()),
        "timestamp": datetime.utcnow().isoformat(),
    }


class QARequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    scoped_document_id: Optional[str] = None
    prior_turns: Optional[list[dict]] = Field(default_factory=list)
    document_category: str = Field(default="default")


def _technical_unavailable_payload(request_id: str, session_id: str | None = None) -> dict:
    return {
        "data": {
            "answer_text": _TECHNICAL_UNAVAILABLE_COPY,
            "citations": [],
            "confidence_level": "none",
            "warning_state": "none",
            "ocr_confidence_min": 0.0,
            "from_cache": False,
            "follow_up_suggestions": [],
            "session_id": session_id or str(uuid4()),
            "response_state": "technical_unavailable",
        },
        "meta": _meta(request_id),
    }


@router.post("/ask", status_code=status.HTTP_200_OK)
async def ask_question(
    body: QARequest,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """Ask a natural language question about the authenticated user's vault."""
    request_id = str(uuid4())
    try:
        result = await qa_service.ask(
            user_id=uid,
            query=body.query,
            db=db,
            scoped_document_id=body.scoped_document_id,
            prior_turns=body.prior_turns,
            document_category=body.document_category,
        )
        return {"data": result.model_dump(), "meta": _meta(request_id)}

    except TechnicalUnavailable as exc:
        logger.warning(
            "qa_ask technical_unavailable",
            extra={"request_id": request_id, "user_id": uid[:8], "reason": str(exc)},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_technical_unavailable_payload(request_id),
        ) from exc

    except ValidationError as exc:
        logger.info(
            "qa_ask validation_error",
            extra={"request_id": request_id, "user_id": uid[:8]},
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "data": {
                    "response_state": "validation_error",
                    "errors": exc.errors(),
                },
                "meta": _meta(request_id),
            },
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        # Never leak provider error text to clients. Log full exception
        # server-side via logger.exception, return calm 503 to the client.
        logger.exception(
            "qa_ask unhandled exception",
            extra={"request_id": request_id, "user_id": uid[:8]},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_technical_unavailable_payload(request_id),
        ) from exc
