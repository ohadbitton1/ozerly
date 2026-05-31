"""Startup schema sanity check.

Verifies that the Phase 3 audit columns added in migration 0005 are present on
the `qa_sessions` table. Raises a clear `RuntimeError` with the remediation
command when columns are missing so dev environments fail fast instead of
silently swallowing audit-insert errors.

Runs ONLY from the FastAPI lifespan — never at module import time — so importing
`app.main` (e.g. from tests or Alembic) does not touch the database.

Async-engine note: SQLAlchemy's `Inspector` does not accept an `AsyncEngine`.
Acquire a sync connection inside `AsyncConnection.run_sync(...)` and inspect
that.
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

REQUIRED_QA_SESSIONS_COLUMNS = {
    "scoped_document_id",
    "validated_passage_ids",
    "answerability",
    "response_state",
    "intent",
}

# Phase 4 — proactive intelligence, notifications, and actions.
# Soft-warn-only: local dev still boots pre-migration; CI/prod surface missing
# tables in logs so operators can run `alembic upgrade head`.
PHASE4_REQUIRED_TABLES = (
    "obligations",
    "notification_schedules",
    "fcm_devices",
    "action_drafts",
    "notification_audit",
)


async def assert_qa_sessions_schema(engine: AsyncEngine) -> None:
    """Raise RuntimeError if qa_sessions is missing Phase 3 audit columns.

    Args:
        engine: the application's async SQLAlchemy engine.

    Raises:
        RuntimeError: if the table is missing or required columns are absent.
    """

    def _read_columns(sync_conn) -> set[str]:
        inspector = inspect(sync_conn)
        if not inspector.has_table("qa_sessions"):
            return set()
        return {col["name"] for col in inspector.get_columns("qa_sessions")}

    async with engine.begin() as conn:
        columns = await conn.run_sync(_read_columns)

    if not columns:
        message = (
            "qa_sessions table is missing. "
            "Run: cd backend && uv run alembic upgrade head"
        )
        logger.error(message)
        raise RuntimeError(message)

    missing = REQUIRED_QA_SESSIONS_COLUMNS - columns
    if missing:
        message = (
            "Database schema is out of date. "
            f"qa_sessions is missing columns: {sorted(missing)}. "
            "Run: cd backend && uv run alembic upgrade head"
        )
        logger.error(message)
        raise RuntimeError(message)

    logger.info("qa_sessions schema check passed (%d columns)", len(columns))

    # Phase 4 — soft-warn-only existence checks for the five new tables.
    # Mirrors the Phase 3 posture: never fatal, but emits a clear remediation
    # log line when a table is missing so operators can run `alembic upgrade head`.
    await _warn_missing_phase4_tables(engine)


async def _warn_missing_phase4_tables(engine: AsyncEngine) -> None:
    """Emit a logger.warning for each Phase 4 table that is missing.

    Soft assertion — never raises. Local dev environments often run pre-migration
    against a stale database; this preserves boot while making the missing schema
    visible in logs.
    """

    def _existing_tables(sync_conn) -> set[str]:
        inspector = inspect(sync_conn)
        return set(inspector.get_table_names())

    async with engine.begin() as conn:
        tables = await conn.run_sync(_existing_tables)

    for table_name in PHASE4_REQUIRED_TABLES:
        if table_name not in tables:
            logger.warning(
                "Phase 4 table %r is missing. "
                "Run: cd backend && uv run alembic upgrade head",
                table_name,
            )
        else:
            logger.info("Phase 4 schema check: %r present", table_name)
