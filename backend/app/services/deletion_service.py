import hashlib
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import delete as _sa_delete, text as sa_text
from sqlalchemy.exc import ProgrammingError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core import storage, kms
from app.core.qdrant import count_vectors_for_document, delete_vectors_for_document, delete_user_collection
from app.models.db import (
    User,
    DeletionAuditLog,
    Document,
    Chunk,
    EntityCard,
    SessionPassage,
    NotificationSchedule,
    Obligation,
    ActionDraft,
    FcmDevice,
)

logger = logging.getLogger(__name__)

try:
    from google.api_core.exceptions import NotFound as GCSNotFound
except ImportError:
    GCSNotFound = Exception


def _compute_audit_hash(entity_id: str, user_id: str, deleted_at: datetime, paths: list) -> str:
    """SHA-256 of canonical JSON dict. Paths are sorted for determinism."""
    payload = json.dumps(
        {
            "entity_id": entity_id,
            "user_id": user_id,
            "deleted_at": deleted_at.isoformat(),
            "paths": sorted(paths),
        },
        sort_keys=True,
    ).encode()
    return hashlib.sha256(payload).hexdigest()


async def delete_document(
    db_session: AsyncSession,
    user_id: str,
    document_id: str,
    file_extension: str = "pdf",
    deleted_by: str = "user_request",
) -> DeletionAuditLog:
    """
    Canonical 9-step document deletion cascade.
    NEVER implement deletion logic elsewhere — single entry point per architecture.md.
    Execute steps in EXACTLY this order — never reorder.
    """
    gcs_paths_deleted: list = []
    deletion_time = datetime.now(timezone.utc)

    # Step 1: Soft delete document row
    doc = await db_session.get(Document, document_id)
    if doc is not None:
        doc.deleted_at = deletion_time
        await db_session.flush()
    logger.info("Deletion step 1: soft delete document %s for user %s", document_id, user_id)

    # Step 2: Delete GCS source file
    source_path = storage.get_gcs_path(user_id, document_id, f"original.{file_extension}")
    try:
        storage.delete_gcs_object(source_path)
        gcs_paths_deleted.append(source_path)
        logger.info("Deletion step 2: deleted GCS source %s", source_path)
    except GCSNotFound:
        logger.warning("Deletion step 2: GCS object not found (already deleted): %s", source_path)
    except Exception as e:
        logger.warning("Deletion step 2: GCS delete failed (non-blocking): %s — %s", source_path, e)

    # Step 3: Delete GCS OCR output
    ocr_path = storage.get_gcs_path(user_id, document_id, "ocr_output.json")
    try:
        storage.delete_gcs_object(ocr_path)
        gcs_paths_deleted.append(ocr_path)
        logger.info("Deletion step 3: deleted GCS OCR output %s", ocr_path)
    except GCSNotFound:
        logger.warning("Deletion step 3: GCS OCR object not found: %s", ocr_path)
    except Exception as e:
        logger.warning("Deletion step 3: GCS OCR delete failed (non-blocking): %s — %s", ocr_path, e)

    # Step 4: Delete chunks
    await db_session.execute(_sa_delete(Chunk).where(Chunk.document_id == document_id))
    await db_session.flush()
    logger.info("Deletion step 4: deleted chunks for document %s", document_id)

    # Step 5: Delete Qdrant vectors by document_id payload filter
    pre_count = await count_vectors_for_document(user_id, document_id)
    await delete_vectors_for_document(user_id, document_id)
    logger.info("Deletion step 5: deleted %d Qdrant vectors for document %s", pre_count, document_id)

    # Step 6: Delete entity_cards
    await db_session.execute(_sa_delete(EntityCard).where(EntityCard.document_id == document_id))
    await db_session.flush()
    logger.info("Deletion step 6: deleted entity_cards for document %s", document_id)

    # Step 7: Delete session_passages
    await db_session.execute(_sa_delete(SessionPassage).where(SessionPassage.document_id == document_id))
    await db_session.flush()
    logger.info("Deletion step 7: deleted session_passages for document %s", document_id)

    # Step 7a: Delete notification_schedules (Phase 4)
    await db_session.execute(
        _sa_delete(NotificationSchedule).where(NotificationSchedule.document_id == document_id)
    )
    await db_session.flush()
    logger.info("Deletion step 7a: deleted notification_schedules for document %s", document_id)

    # Step 7b: Delete obligations (Phase 4)
    await db_session.execute(
        _sa_delete(Obligation).where(Obligation.document_id == document_id)
    )
    await db_session.flush()
    logger.info("Deletion step 7b: deleted obligations for document %s", document_id)

    # Step 7c: Delete action_drafts (Phase 4)
    await db_session.execute(
        _sa_delete(ActionDraft).where(ActionDraft.document_id == document_id)
    )
    await db_session.flush()
    logger.info("Deletion step 7c: deleted action_drafts for document %s", document_id)

    # Step 8: Write audit log — MUST happen BEFORE hard delete (step 9)
    audit_hash = _compute_audit_hash(document_id, user_id, deletion_time, gcs_paths_deleted)
    audit_entry = DeletionAuditLog(
        entity_type="document",
        entity_id=document_id,
        user_id=user_id,
        deleted_at=deletion_time,
        deleted_by=deleted_by,
        pre_deletion_embedding_count=pre_count,
        storage_paths_deleted=gcs_paths_deleted,
        kms_key_destroyed=False,
        audit_hash=audit_hash,
    )
    db_session.add(audit_entry)
    await db_session.flush()
    logger.info("Deletion step 8: wrote audit log for document %s (hash: %s)", document_id, audit_hash[:8])

    # Step 9: Hard delete document row
    await db_session.execute(_sa_delete(Document).where(Document.id == document_id))
    logger.info("Deletion step 9: hard delete document %s", document_id)

    await db_session.commit()
    return audit_entry


async def delete_account(
    db_session: AsyncSession,
    user_id: str,
    deleted_by: str = "user_request",
) -> DeletionAuditLog:
    """
    Account deletion: delete all user documents (each via 9-step cascade),
    then destroy KMS key, delete Qdrant collection, write account-level audit record,
    and soft-delete user row.

    Single canonical entry point for account deletion per architecture.md.
    NFR-13: completes within GDPR/CCPA erasure window.
    NFR-14: KMS key scheduled for destruction (cryptographic inaccessibility is immediate).
    """
    deletion_time = datetime.now(timezone.utc)

    # Fetch all non-deleted documents for this user
    document_rows: list = []
    try:
        result = await db_session.execute(
            sa_text("SELECT id, file_extension FROM documents WHERE user_id = :uid AND deleted_at IS NULL"),
            {"uid": user_id},
        )
        document_rows = result.fetchall()
    except ProgrammingError:
        logger.warning("delete_account: documents table not yet accessible (Phase 1 expected)")

    for row in document_rows:
        await delete_document(db_session, user_id, row.id, row.file_extension, deleted_by="account_deletion")

    # Fetch user record for kms_key_name
    user = await db_session.get(User, user_id)
    if user is None:
        raise ValueError(f"User {user_id} not found for account deletion")

    # Destroy Cloud KMS key (cryptographic erasure — 30-day pending window, immediate inaccessibility).
    # kms_key_name may be null when the user was provisioned with KMS disabled.
    if user.kms_key_name:
        kms.destroy_user_key(user.kms_key_name)
        logger.info("Account deletion: KMS key scheduled for destruction for user %s", user_id)
    else:
        logger.info("Account deletion: no KMS key to destroy for user %s (KMS disabled at provisioning)", user_id)

    # Delete Qdrant collection (all vectors for this user in one call)
    await delete_user_collection(user_id)
    logger.info("Account deletion: Qdrant collection deleted for user %s", user_id)

    # Phase 4: cascade fcm_devices (user-scoped). notification_audit remains
    # append-only and intentionally survives account deletion.
    await db_session.execute(
        _sa_delete(FcmDevice).where(FcmDevice.user_id == user_id)
    )
    await db_session.flush()
    logger.info("delete_account: deleted fcm_devices for user %s", user_id[:8])

    # Write account-level audit log
    audit_hash = _compute_audit_hash(user_id, user_id, deletion_time, [])
    audit_entry = DeletionAuditLog(
        entity_type="account",
        entity_id=user_id,
        user_id=user_id,
        deleted_at=deletion_time,
        deleted_by=deleted_by,
        pre_deletion_embedding_count=0,
        storage_paths_deleted=[],
        kms_key_destroyed=True,  # Scheduled for destruction — cryptographically inaccessible now
        audit_hash=audit_hash,
    )
    db_session.add(audit_entry)
    await db_session.flush()

    # Soft delete user row
    user.deleted_at = deletion_time
    await db_session.commit()

    logger.info("Account deletion complete for user %s (audit hash: %s)", user_id, audit_hash[:8])
    return audit_entry
