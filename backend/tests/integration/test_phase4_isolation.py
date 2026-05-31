"""Router isolation tests for Phase 4 proactive dashboard and writes."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.main import app
from app.services.proactive_service import DashboardResponse, ObligationCard


def _mock_db():
    db = MagicMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()
    return db


async def _override_db():
    yield _mock_db()


def _override_uid_a():
    return "user-A"


def _dashboard_response(document_id: str) -> DashboardResponse:
    return DashboardResponse(
        hero=ObligationCard(
            obligation_id=str(uuid4()),
            document_id=document_id,
            document_name="Lease",
            obligation_type="lease_notice",
            action_prompt="Give notice by July 3",
            rule_explanation="lease end date minus 60 days",
            calculated_deadline=date(2026, 7, 3).isoformat(),
            display_date=date(2026, 7, 3).isoformat(),
            confidence="high",
            source_field_name="lease_end_date",
        ),
        upcoming=[],
        user_has_seen_first_item=False,
    )


def test_dashboard_user_id_comes_only_from_jwt_dependency():
    """GET /dashboard passes the JWT uid to the service and returns its envelope."""
    app.dependency_overrides[get_current_uid] = _override_uid_a
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with patch(
            "app.api.v1.proactive_router.proactive_service.load_dashboard",
            new_callable=AsyncMock,
            return_value=_dashboard_response("doc-A"),
        ) as load_dashboard:
            with TestClient(app) as client:
                response = client.get("/api/v1/proactive/dashboard")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["hero"]["document_id"] == "doc-A"
    assert "request_id" in payload["meta"]
    load_dashboard.assert_awaited_once()
    assert load_dashboard.await_args.kwargs["user_id"] == "user-A"


def test_dismiss_path_param_cannot_supply_user_id():
    """Dismiss writes pass JWT uid plus path obligation_id to the service."""
    app.dependency_overrides[get_current_uid] = _override_uid_a
    app.dependency_overrides[get_db_session] = _override_db
    obligation_id = str(uuid4())
    try:
        with patch(
            "app.api.v1.proactive_router.proactive_service.dismiss_obligation",
            new_callable=AsyncMock,
        ) as dismiss:
            with TestClient(app) as client:
                response = client.post(
                    f"/api/v1/proactive/obligations/{obligation_id}/dismiss"
                )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 204
    dismiss.assert_awaited_once()
    assert dismiss.await_args.kwargs["user_id"] == "user-A"
    assert dismiss.await_args.kwargs["obligation_id"] == obligation_id


async def test_service_dismiss_is_silent_noop_for_other_user_row():
    """The service does not suppress schedules if the obligation is not owned by uid."""
    from app.services import proactive_service

    db = MagicMock()
    no_owned_row = MagicMock()
    no_owned_row.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=no_owned_row)

    await proactive_service.dismiss_obligation(
        user_id="user-A",
        obligation_id=str(uuid4()),
        db=db,
    )

    assert db.execute.await_count == 1


async def test_dashboard_query_filters_on_user_id():
    """Compiled dashboard SQL includes the user_id predicate."""
    from app.services import proactive_service

    rows_result = MagicMock()
    rows_result.all.return_value = [
        (
            SimpleNamespace(
                id=uuid4(),
                document_id="doc-A",
                obligation_type="lease_notice",
                action_prompt="Give notice",
                rule_explanation="rule",
                calculated_deadline=date(2026, 7, 3),
                display_date=date(2026, 7, 3),
                confidence="high",
                source_field_name="lease_end_date",
                source_page_number=None,
            ),
            "Lease",
        )
    ]
    seen_result = MagicMock()
    seen_result.first.return_value = None

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[rows_result, seen_result])

    await proactive_service.load_dashboard(user_id="user-A", db=db)

    compiled = db.execute.await_args_list[0].args[0].compile()
    assert "user_id" in str(compiled)
    assert "user-A" in compiled.params.values()
