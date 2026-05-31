"""FCM device registration routes.

User identity comes only from Firebase JWT auth. Device tokens are user-scoped,
and logs never include token strings.
"""

import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete as sa_delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.models.db import FcmDevice, User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["notifications"])


def _meta(request_id: str | None = None) -> dict:
    return {
        "request_id": request_id or str(uuid4()),
        "timestamp": datetime.utcnow().isoformat(),
    }


class RegisterDeviceRequest(BaseModel):
    fcm_token: str = Field(min_length=10, max_length=4096)
    os: str = Field(default="android")
    app_version: str | None = None
    notification_permission_granted: bool = False
    timezone: str | None = None
    device_label: str | None = None


@router.post("/devices", status_code=status.HTTP_200_OK)
async def register_device(
    body: RegisterDeviceRequest,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    request_id = str(uuid4())
    try:
        if body.timezone:
            try:
                from zoneinfo import ZoneInfo

                ZoneInfo(body.timezone)
                await db.execute(
                    update(User).where(User.id == uid).values(timezone=body.timezone)
                )
            except Exception:
                logger.warning(
                    "invalid timezone discarded",
                    extra={"user_id": uid[:8]},
                )

        now_utc = datetime.now(timezone.utc)
        stmt = (
            pg_insert(FcmDevice)
            .values(
                user_id=uid,
                fcm_token=body.fcm_token,
                device_label=body.device_label,
                os=body.os,
                app_version=body.app_version,
                last_registered_at=now_utc,
                notification_permission_granted=body.notification_permission_granted,
                revoked_at=None,
            )
            .on_conflict_do_update(
                constraint="uq_fcm_devices_user_token",
                set_={
                    "last_registered_at": now_utc,
                    "notification_permission_granted": body.notification_permission_granted,
                    "device_label": body.device_label,
                    "app_version": body.app_version,
                    "revoked_at": None,
                },
            )
        )
        await db.execute(stmt)
        await db.commit()
        return {"data": {"registered": True}, "meta": _meta(request_id)}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "register_device failed",
            extra={"user_id": uid[:8], "request_id": request_id},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "data": {"response_state": "technical_unavailable"},
                "meta": _meta(request_id),
            },
        ) from exc


@router.delete("/devices/{token}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_device(
    token: str,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
) -> None:
    await db.execute(
        sa_delete(FcmDevice).where(
            (FcmDevice.user_id == uid) & (FcmDevice.fcm_token == token)
        )
    )
    await db.commit()
