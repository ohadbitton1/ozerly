"""Phase 1 onwards: routers are imported and registered in `app.main`.

Phase 4 (Plan 04-03) registers the proactive_router alongside the existing
admin/users/documents/qa/worker routers; see `app/main.py` for the canonical
include_router() block. Listed here as a discoverable index for future plans.

Plan 04-04 added notifications_router (FCM device registration + dispatch
worker) and Plan 04-05 adds actions_router — both are listed here and
registered in `app/main.py` in the same style.
"""

# Re-export router modules so tools and tests can introspect the registry
# in one place. Lazy attribute access (no import side-effects required here).

__all__ = [
    "admin_router",
    "users_router",
    "documents_router",
    "qa_router",
    "worker_router",
    "proactive_router",
    "notifications_router",
    "actions_router",
]
