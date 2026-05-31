"""
Internal Cloud Tasks worker endpoint.

Route: POST /api/v1/worker/process-document

Authenticates incoming requests:
  - Production (cloud_tasks_worker_url is set): validates Google OIDC token in the
    Authorization header sent by Cloud Tasks.
  - Local development (cloud_tasks_worker_url is empty): allows the call without
    OIDC validation so the worker can be invoked directly for testing.

Threat mitigations:
  T-02-11: Worker route validates Cloud Tasks OIDC service-account identity in
           non-local config. No unauthenticated bypass is permitted in production.
  T-02-13: Request payload (user_id, document_id) is logged by ID only — source
           text is never in the request body.
"""

import logging
from typing import Optional

import google.auth.transport.requests  # type: ignore
import google.oauth2.id_token  # type: ignore
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.core.database import get_db_session
from app.services.processing_service import process_document

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/worker", tags=["worker"])


class ProcessDocumentRequest(BaseModel):
    user_id: str
    document_id: str


async def _verify_cloud_tasks_oidc(
    authorization: Optional[str] = Header(default=None),
) -> None:
    """Verify that the request carries a valid Cloud Tasks OIDC token.

    In local mode (cloud_tasks_worker_url == ""), skip verification to allow
    direct invocation without credentials.

    T-02-11: In production, the token audience must match the worker URL and
    the service account must be the configured Cloud Tasks service account.
    """
    if not settings.cloud_tasks_worker_url:
        # Local development — skip OIDC verification
        return

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )

    token = authorization.removeprefix("Bearer ").strip()

    try:
        request = google.auth.transport.requests.Request()
        id_info = google.oauth2.id_token.verify_firebase_token(
            token, request, audience=settings.cloud_tasks_worker_url
        )
    except Exception as exc:
        logger.warning(
            "worker_router: OIDC token verification failed",
            extra={"error_class": type(exc).__name__, "step": "oidc_verify"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OIDC token",
        ) from exc

    # Verify the service account matches what we expect (T-02-11)
    if settings.cloud_tasks_service_account_email:
        caller_email = id_info.get("email", "")
        if caller_email != settings.cloud_tasks_service_account_email:
            logger.warning(
                "worker_router: unexpected OIDC service account",
                extra={"step": "oidc_sa_check"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized service account",
            )


@router.post("/process-document", status_code=status.HTTP_204_NO_CONTENT)
async def process_document_task(
    body: ProcessDocumentRequest,
    db: AsyncSession = Depends(get_db_session),
    _: None = Depends(_verify_cloud_tasks_oidc),
) -> None:
    """POST /api/v1/worker/process-document — Cloud Tasks worker endpoint.

    Accepts {"user_id": "...", "document_id": "..."} and triggers the full
    document processing pipeline.

    T-02-11: Authenticated by Cloud Tasks OIDC token in production.
    T-02-13: Only IDs are logged, never document content.
    """
    logger.info(
        "worker: process-document received",
        extra={"document_id": body.document_id, "step": "worker_start"},
    )

    await process_document(
        db=db,
        user_id=body.user_id,
        document_id=body.document_id,
    )


# ---------------------------------------------------------------------------
# Phase 4 — proactive scan worker endpoints
# Added by Plan 04-03. Plan 04-04 will add the `/notification-dispatch`
# endpoint just below this section using the same `_verify_cloud_tasks_oidc`
# dependency and the same `from app.services import ... # lazy import` idiom.
# ---------------------------------------------------------------------------


@router.post("/proactive-scan", status_code=status.HTTP_204_NO_CONTENT)
async def proactive_scan_task(
    db: AsyncSession = Depends(get_db_session),
    _: None = Depends(_verify_cloud_tasks_oidc),
) -> None:
    """POST /api/v1/worker/proactive-scan — daily Cloud Scheduler trigger.

    Re-derives obligations + reconciles notification schedules for every user.
    Idempotent: running twice in a row produces no duplicate rows
    (T-04-03-04 + uq_obligations_doc_type + per-row schedule reconciliation).
    """
    from app.services import proactive_service  # lazy import — avoids circular deps

    logger.info(
        "worker: proactive-scan received",
        extra={"step": "proactive_scan_start"},
    )
    await proactive_service.scan_all_users(db=db)
    logger.info(
        "worker: proactive-scan complete",
        extra={"step": "proactive_scan_complete"},
    )


@router.post("/proactive-scan/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def proactive_scan_single_user_task(
    user_id: str,
    db: AsyncSession = Depends(get_db_session),
    _: None = Depends(_verify_cloud_tasks_oidc),
) -> None:
    """POST /api/v1/worker/proactive-scan/{user_id} — per-user opportunistic scan.

    Enqueued by Phase 2's replace endpoint so a freshly-replaced document
    has its derived obligations refreshed without waiting for the daily
    full-scan tick. Bounded work — one user only.

    Authenticated by the same OIDC token dependency as the daily endpoint.
    The `user_id` path param identifies which user to scan; it does NOT grant
    the caller any data — only the service-account OIDC token does.
    """
    from app.services import proactive_service  # lazy import — avoids circular deps

    logger.info(
        "worker: proactive-scan single user",
        extra={
            "step": "proactive_scan_user_start",
            "user_id": user_id[:8],
        },
    )
    await proactive_service._scan_user(user_id=user_id, db=db)
    logger.info(
        "worker: proactive-scan single user complete",
        extra={
            "step": "proactive_scan_user_complete",
            "user_id": user_id[:8],
        },
    )


@router.post("/notification-dispatch", status_code=status.HTTP_204_NO_CONTENT)
async def notification_dispatch_task(
    db: AsyncSession = Depends(get_db_session),
    _: None = Depends(_verify_cloud_tasks_oidc),
) -> None:
    """POST /api/v1/worker/notification-dispatch — dispatch due pushes."""
    from app.services import notification_service  # lazy import

    logger.info(
        "worker: notification-dispatch received",
        extra={"step": "dispatch_start"},
    )
    await notification_service.dispatch_due(db=db)
    await db.commit()
