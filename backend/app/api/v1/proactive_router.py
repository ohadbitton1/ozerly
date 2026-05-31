"""Phase 4 proactive intelligence router.

Routes:
  GET  /api/v1/proactive/dashboard                            — load hero + upcoming list
  POST /api/v1/proactive/obligations/{obligation_id}/dismiss  — soft-dismiss an obligation
  POST /api/v1/proactive/obligations/{obligation_id}/seen     — mark hero as seen (D-09 permission trigger)

Authentication: Firebase JWT via `get_current_uid`. `user_id` is NEVER read
from the request body, query string, or path. Each service call below filters
on `user_id == uid_from_jwt`, so a path-injected `obligation_id` belonging to
another user is a silent no-op (T-04-03-02).

Envelope: `{ "data": ..., "meta": { "request_id": ..., "timestamp": ... } }`.
Error ladder mirrors `qa_router.py` — `HTTPException` re-raises pass through,
otherwise we log `logger.exception(...)` and return 503 with a calm
`technical_unavailable` envelope. Provider error text is never leaked.
"""

import logging
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.services import proactive_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/proactive", tags=["proactive"])


def _meta(request_id: str | None = None) -> dict:
    return {
        "request_id": request_id or str(uuid4()),
        "timestamp": datetime.utcnow().isoformat(),
    }


def _technical_unavailable(request_id: str) -> dict:
    return {
        "data": {"response_state": "technical_unavailable"},
        "meta": _meta(request_id),
    }


@router.get("/dashboard", status_code=status.HTTP_200_OK)
async def get_dashboard(
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """GET /api/v1/proactive/dashboard — return the user's What Matters Now payload.

    Hard-filtered on the JWT `uid`. Returns `{hero, upcoming, user_has_seen_first_item}`.
    """
    request_id = str(uuid4())
    try:
        result = await proactive_service.load_dashboard(user_id=uid, db=db)
        return {"data": result.model_dump(), "meta": _meta(request_id)}
    except HTTPException:
        raise
    except Exception:
        logger.exception(
            "proactive_dashboard unhandled exception",
            extra={"request_id": request_id, "user_id": uid[:8]},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_technical_unavailable(request_id),
        )


@router.post(
    "/obligations/{obligation_id}/dismiss",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def dismiss(
    obligation_id: str,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
) -> None:
    """POST /api/v1/proactive/obligations/{obligation_id}/dismiss — soft-dismiss.

    Silent no-op when `obligation_id` doesn't belong to `uid` (T-04-03-02).
    """
    request_id = str(uuid4())
    try:
        await proactive_service.dismiss_obligation(
            user_id=uid, obligation_id=obligation_id, db=db
        )
        await db.commit()
    except HTTPException:
        raise
    except Exception:
        logger.exception(
            "proactive_dismiss unhandled exception",
            extra={"request_id": request_id, "user_id": uid[:8]},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_technical_unavailable(request_id),
        )


@router.post(
    "/obligations/{obligation_id}/seen",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def mark_seen(
    obligation_id: str,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
) -> None:
    """POST /api/v1/proactive/obligations/{obligation_id}/seen — record dashboard view.

    Used by the Android client to gate the D-09 notification-permission prompt
    (only ask after the user has actually seen at least one What Matters Now
    item). Silent no-op when not the user's obligation.
    """
    request_id = str(uuid4())
    try:
        await proactive_service.mark_obligation_seen(
            user_id=uid, obligation_id=obligation_id, db=db
        )
        await db.commit()
    except HTTPException:
        raise
    except Exception:
        logger.exception(
            "proactive_seen unhandled exception",
            extra={"request_id": request_id, "user_id": uid[:8]},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_technical_unavailable(request_id),
        )
