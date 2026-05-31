"""Migration ↔ ORM column drift test.

Pins the Phase 3 audit columns added by migration 0005 to the ORM definition on
`QASession`. If either side adds or removes a column without the other, this
test fails — catching drift before it reaches UAT.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.models.db import QASession

PHASE3_AUDIT_COLUMNS = {
    "scoped_document_id",
    "validated_passage_ids",
    "answerability",
    "response_state",
    "intent",
}

_MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "versions"
    / "0005_qa_audit_phase3_columns.py"
)


def _migration_added_columns() -> set[str]:
    """Parse the migration source for column names passed to op.add_column."""
    source = _MIGRATION_PATH.read_text(encoding="utf-8")
    upgrade_match = re.search(
        r"def upgrade\(\) -> None:(.*?)def downgrade",
        source,
        re.DOTALL,
    )
    upgrade_body = upgrade_match.group(1) if upgrade_match else source
    return set(re.findall(r"sa\.Column\(\s*\"([^\"]+)\"", upgrade_body))


def _orm_columns(model) -> set[str]:
    return set(model.__table__.columns.keys())


def test_migration_0005_adds_expected_columns():
    added = _migration_added_columns()
    assert PHASE3_AUDIT_COLUMNS.issubset(added), (
        f"migration 0005 should add at least {sorted(PHASE3_AUDIT_COLUMNS)}, "
        f"actually adds {sorted(added)}"
    )


def test_orm_qa_session_has_phase3_columns():
    columns = _orm_columns(QASession)
    missing = PHASE3_AUDIT_COLUMNS - columns
    assert not missing, (
        f"QASession ORM is missing Phase 3 columns {sorted(missing)} — "
        "ORM and migration 0005 must stay in sync."
    )


def test_migration_and_orm_phase3_columns_match():
    added = _migration_added_columns() & PHASE3_AUDIT_COLUMNS
    orm = _orm_columns(QASession) & PHASE3_AUDIT_COLUMNS
    assert added == orm, (
        "Phase 3 column sets diverge: "
        f"migration adds {sorted(added)}, ORM has {sorted(orm)}"
    )
