from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.models.db import (
    ActionDraft,
    Document,
    FcmDevice,
    NotificationAudit,
    NotificationSchedule,
    Obligation,
    User,
)
from app.services import deletion_service


def _doc():
    return Document(
        id="doc-001",
        user_id="user-001",
        display_name="Lease.pdf",
        original_filename="Lease.pdf",
        content_type="application/pdf",
        file_extension="pdf",
        gcs_path="user-001/doc-001/original.pdf",
        processing_status="ready",
    )


def _user():
    return User(
        id="user-001",
        email="user@example.com",
        kms_key_name="projects/test/locations/global/keyRings/ozerly/cryptoKeys/user-001",
        vault_version=1,
    )


def _execute_result(fetchall_rows=None):
    result = MagicMock()
    result.fetchall.return_value = fetchall_rows or []
    return result


async def test_delete_document_cascades_phase4_rows():
    db = MagicMock()
    db.get = AsyncMock(return_value=_doc())
    db.execute = AsyncMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    with patch("app.services.deletion_service.storage.delete_gcs_object"), \
         patch("app.services.deletion_service.count_vectors_for_document", new_callable=AsyncMock, return_value=0), \
         patch("app.services.deletion_service.delete_vectors_for_document", new_callable=AsyncMock):
        await deletion_service.delete_document(
            db_session=db,
            user_id="user-001",
            document_id="doc-001",
        )

    statements = "\n".join(str(call.args[0]) for call in db.execute.await_args_list)
    assert "notification_schedules" in statements
    assert "obligations" in statements
    assert "action_drafts" in statements
    assert "notification_audit" not in statements
    assert "_sa_delete(NotificationAudit)" not in deletion_service.__loader__.get_source(
        deletion_service.__name__
    )


async def test_delete_account_cascades_fcm_devices():
    db = MagicMock()
    db.execute = AsyncMock(return_value=_execute_result([]))
    db.get = AsyncMock(return_value=_user())
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.add = MagicMock()

    with patch("app.services.deletion_service.kms.destroy_user_key"), \
         patch("app.services.deletion_service.delete_user_collection", new_callable=AsyncMock):
        await deletion_service.delete_account(db_session=db, user_id="user-001")

    statements = "\n".join(str(call.args[0]) for call in db.execute.await_args_list)
    assert "fcm_devices" in statements
    assert "notification_audit" not in statements


def test_phase4_deletion_service_imports_cascade_models_without_audit_delete():
    import inspect

    source = inspect.getsource(deletion_service)
    assert "FcmDevice" in source
    assert "NotificationSchedule" in source
    assert "Obligation" in source
    assert "ActionDraft" in source
    assert "_sa_delete(NotificationAudit)" not in source
