"""Shared fake for firebase_admin.messaging — used by Plan 04-04 dispatch tests."""
from dataclasses import dataclass, field
from typing import Any


@dataclass
class FakeResponse:
    success: bool = True
    message_id: str | None = "fake-msg-id"
    exception: Exception | None = None


@dataclass
class FakeBatchResponse:
    responses: list[FakeResponse] = field(default_factory=list)
    success_count: int = 0
    failure_count: int = 0


def make_batch_response(success_count: int = 1, failure_count: int = 0) -> FakeBatchResponse:
    """Return a deterministic BatchResponse-shaped fake."""
    ok = [FakeResponse(success=True) for _ in range(success_count)]
    bad = [FakeResponse(success=False, message_id=None, exception=Exception("FakeUnregistered"))
           for _ in range(failure_count)]
    return FakeBatchResponse(responses=ok + bad, success_count=success_count, failure_count=failure_count)
