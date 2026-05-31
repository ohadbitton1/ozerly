"""One-time server-side backfill of proactive obligations for already-`ready` documents.

Why this exists
---------------
The ongoing mechanism (Phase 4) derives obligations inline when a document finishes
processing — see ``process_document`` in ``app/services/processing_service.py``. That
inline trigger only fires on *new* completions. Documents that became ``ready`` BEFORE
the inline trigger existed never had their obligations derived, so they sit in the vault
with zero proactive obligations until the daily Cloud Scheduler scan runs.

This script repairs that pre-change window. It is a **server-side data repair only** — it
makes the correct obligation/schedule rows exist in the database. It does NOT push,
signal, or otherwise cause an already-open app to live-refresh; a backfilled obligation
becomes visible in the app on the next natural Vault open / app launch.

Behavior
--------
- With no arguments: re-derives obligations + reconciles schedules for EVERY user, reusing
  ``proactive_service.scan_all_users`` (the same entry point as the daily worker).
- With ``--user-id <id>``: backfills a single user via ``proactive_service._scan_user``
  (the same per-user entry point as the worker endpoint).

Idempotent and re-runnable: obligations upsert by ``(document_id, obligation_type)`` and
schedules reconcile by ``(obligation_id, event_type)``, so running it twice creates no
duplicate rows and preserves user state (``is_dismissed`` / ``last_seen_in_app_at``).

Usage
-----
    cd backend
    uv run python scripts/backfill_proactive_obligations.py                 # all users
    uv run python scripts/backfill_proactive_obligations.py --user-id <uuid>
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from typing import Optional

from app.core.database import AsyncSessionLocal
from app.services import proactive_service

logger = logging.getLogger(__name__)


async def backfill(user_id: Optional[str] = None) -> None:
    """Run the proactive scan as a one-time backfill.

    Opens its own session (this runs outside the FastAPI request lifecycle) and
    delegates to the existing scan entry points — no new derivation logic.
    """
    async with AsyncSessionLocal() as db:
        if user_id:
            logger.info(
                "proactive backfill: starting (single user)",
                extra={"step": "backfill_start", "user_id": user_id[:8]},
            )
            await proactive_service._scan_user(db=db, user_id=user_id)
        else:
            logger.info(
                "proactive backfill: starting (all users)",
                extra={"step": "backfill_start"},
            )
            await proactive_service.scan_all_users(db=db)
    logger.info("proactive backfill: complete", extra={"step": "backfill_complete"})


def main() -> None:
    parser = argparse.ArgumentParser(
        description="One-time backfill of proactive obligations for already-ready documents.",
    )
    parser.add_argument(
        "--user-id",
        dest="user_id",
        default=None,
        help="Backfill a single user (defaults to all users when omitted).",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    asyncio.run(backfill(user_id=args.user_id))


if __name__ == "__main__":
    main()
