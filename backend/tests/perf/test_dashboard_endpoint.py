"""Server-side sub-budget test for the proactive dashboard endpoint."""

from statistics import quantiles
from time import perf_counter
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.main import app
from app.services.proactive_service import DashboardResponse


TEST_UID = "perf-user"


def _override_uid():
    return TEST_UID


async def _override_db():
    db = MagicMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()
    yield db


def test_dashboard_endpoint_p95_under_200ms_for_small_payload():
    """NFR-04 server sub-budget: mocked DB/service route overhead p95 < 200ms."""
    app.dependency_overrides[get_current_uid] = _override_uid
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with patch(
            "app.api.v1.proactive_router.proactive_service.load_dashboard",
            new_callable=AsyncMock,
            return_value=DashboardResponse(hero=None, upcoming=[]),
        ):
            with TestClient(app) as client:
                latencies = []
                for _ in range(30):
                    start = perf_counter()
                    response = client.get("/api/v1/proactive/dashboard")
                    latencies.append((perf_counter() - start) * 1000)
                    assert response.status_code == 200
    finally:
        app.dependency_overrides.clear()

    p95_ms = quantiles(latencies, n=20)[18]
    assert p95_ms < 200.0
