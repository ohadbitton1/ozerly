import asyncio
from datetime import datetime
import json
import logging
from typing import Optional

from fastapi import BackgroundTasks

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.db import Document

logger = logging.getLogger(__name__)


async def run_local_document_processing(user_id: str, document_id: str) -> None:
    """Run document processing in local-dev mode.

    The worker owns its database session. Request-scoped sessions are not safe
    to reuse after upload-complete returns.
    """
    from app.services.processing_service import process_document

    logger.info(
        "local document processing started",
        extra={"document_id": document_id, "step": "local_processing_start"},
    )

    async with AsyncSessionLocal() as db:
        try:
            await process_document(db=db, user_id=user_id, document_id=document_id)
            logger.info(
                "local document processing completed",
                extra={"document_id": document_id, "step": "local_processing_complete"},
            )
        except Exception as exc:
            logger.exception(
                "local document processing failed",
                extra={
                    "document_id": document_id,
                    "error_class": type(exc).__name__,
                    "step": "local_processing_failed",
                },
            )
            await db.rollback()
            await _mark_local_processing_failed(db, user_id, document_id)


async def _mark_local_processing_failed(db, user_id: str, document_id: str) -> None:
    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != user_id or doc.deleted_at is not None:
        return
    if doc.processing_status in {"ready", "deleted"}:
        return

    doc.processing_status = "needs_replacement"
    doc.status_detail = "Couldn't finish processing. Try again."
    doc.updated_at = datetime.utcnow()
    db.add(doc)
    await db.commit()


def enqueue_document_processing(
    user_id: str,
    document_id: str,
    background_tasks: Optional[BackgroundTasks] = None,
) -> Optional[str]:
    """Enqueue or schedule a document processing job.

    Returns the Cloud Tasks task name in production or a local dispatch marker
    in local-dev mode when cloud_tasks_worker_url is empty.

    T-02-11: Worker route validates Cloud Tasks OIDC identity in production.
    No source document text is ever included in the task payload.
    """
    if not settings.cloud_tasks_worker_url:
        dispatch_id = f"local-background:{document_id}"
        if background_tasks is not None:
            background_tasks.add_task(run_local_document_processing, user_id, document_id)
        else:
            asyncio.create_task(run_local_document_processing(user_id, document_id))

        logger.info(
            "document processing scheduled locally",
            extra={
                "document_id": document_id,
                "dispatch_id": dispatch_id,
                "step": "processing_dispatch",
            },
        )
        return dispatch_id

    try:
        from google.cloud import tasks_v2
        from google.protobuf import duration_pb2

        client = tasks_v2.CloudTasksClient()

        payload = json.dumps({
            "user_id": user_id,
            "document_id": document_id,
        }).encode("utf-8")

        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": f"{settings.cloud_tasks_worker_url}/api/v1/worker/process-document",
                "headers": {"Content-Type": "application/json"},
                "body": payload,
                "oidc_token": {
                    "service_account_email": settings.cloud_tasks_service_account_email,
                    "audience": settings.cloud_tasks_worker_url,
                },
            },
            "dispatch_deadline": duration_pb2.Duration(seconds=settings.processing_sla_seconds * 2),
        }

        parent = client.queue_path(
            settings.gcp_project_id,
            settings.gcp_location,
            settings.cloud_tasks_queue_name,
        )
        response = client.create_task(request={"parent": parent, "task": task})
        logger.info("Enqueued processing task=%s for document_id=%s", response.name, document_id)
        return response.name

    except Exception as exc:
        logger.error("Failed to enqueue processing task for document_id=%s: %s", document_id, exc)
        raise
