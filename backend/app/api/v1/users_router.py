from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth import get_current_uid
from app.core.config import settings
from app.core.database import get_db_session
from app.core.kms import create_user_key
from app.core.qdrant import create_user_collection
from app.models.db import User
from app.models.requests import UserCreateRequest
from app.models.responses import UserResponse

router = APIRouter(prefix="/api/v1/users", tags=["users"])


def _meta() -> dict:
    return {"request_id": str(uuid4()), "timestamp": datetime.utcnow().isoformat()}


@router.post("", status_code=status.HTTP_201_CREATED)
async def register_user(
    body: UserCreateRequest,
    response: Response,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """Idempotent get-or-create for the authenticated Firebase user.

    Safe to call on every sign-up, sign-in, and cold start: if the row already
    exists it is returned with 200 and no external resources are re-provisioned.
    Only genuinely new users provision KMS/Qdrant and return 201.
    """
    existing = await db.get(User, uid)
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return _user_payload(existing)

    # KMS provisioning is skipped when disabled (e.g. local UAT where the Cloud
    # KMS API is not enabled). create_user_key itself is idempotent on retry.
    kms_key_name = create_user_key(uid) if settings.kms_enabled else None
    await create_user_collection(uid)  # idempotent (checks existence)

    user = User(id=uid, email=body.email, kms_key_name=kms_key_name)
    db.add(user)
    try:
        await db.commit()
        await db.refresh(user)
    except IntegrityError:
        # Concurrent create raced us — the row now exists; return it as success.
        await db.rollback()
        existing = await db.get(User, uid)
        if existing is None:
            raise
        response.status_code = status.HTTP_200_OK
        return _user_payload(existing)

    return _user_payload(user)


def _user_payload(user: User) -> dict:
    return {
        "data": UserResponse(
            id=user.id,
            email=user.email,
            created_at=user.created_at,
            vault_version=user.vault_version,
        ).model_dump(),
        "meta": _meta(),
    }


@router.get("/me")
async def get_current_user(
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    user = await db.get(User, uid)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {
        "data": UserResponse(
            id=user.id,
            email=user.email,
            created_at=user.created_at,
            vault_version=user.vault_version,
        ).model_dump(),
        "meta": _meta(),
    }


@router.delete("/account", status_code=200)
async def delete_account_endpoint(
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """ACCT-05, NFR-13, NFR-14: Full GDPR/CCPA account deletion cascade."""
    from app.services.deletion_service import delete_account as _delete_account

    user = await db.get(User, uid)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    audit_entry = await _delete_account(db, uid, deleted_by="user_request")

    return {
        "data": {
            "message": "Account and all associated data have been deleted.",
            "audit_id": str(audit_entry.id),
        },
        "meta": _meta(),
    }
