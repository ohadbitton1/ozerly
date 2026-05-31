"""Firebase Cloud Messaging client wrapper.

Thin module-level helper around firebase_admin.messaging.send_each_for_multicast.
Lazy imports firebase_admin so import-time cost stays low and tests can mock
the module before first use.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FcmDispatchResult:
    success_count: int
    failure_count: int
    message_ids: list[Optional[str]]
    unregistered_token_indices: list[int]


async def send_multicast_data(
    *,
    tokens: list[str],
    data: dict[str, str],
    notification_title: Optional[str] = None,
    notification_body: Optional[str] = None,
    priority: str = "normal",
) -> FcmDispatchResult:
    """Send a multicast FCM message and return per-token outcomes.

    FCM `data` payload values must be strings, and Ozerly notifications must
    always include `data.deep_link` so Android can route the user to context.
    """
    from firebase_admin import messaging

    if "deep_link" not in data:
        raise ValueError("FCM payload must include data.deep_link (D-08)")
    if not all(isinstance(v, str) for v in data.values()):
        raise ValueError("FCM data values must all be strings")

    notification = None
    if notification_title is not None or notification_body is not None:
        notification = messaging.Notification(
            title=notification_title or "",
            body=notification_body or "",
        )

    msg = messaging.MulticastMessage(
        tokens=tokens,
        data=data,
        notification=notification,
        android=messaging.AndroidConfig(priority=priority),
    )

    response = await asyncio.to_thread(messaging.send_each_for_multicast, msg)

    unregistered: list[int] = []
    message_ids: list[Optional[str]] = []
    for idx, resp in enumerate(response.responses):
        if resp.success:
            message_ids.append(resp.message_id)
            continue

        message_ids.append(None)
        exc = resp.exception
        if exc is not None and exc.__class__.__name__ in {
            "UnregisteredError",
            "InvalidArgumentError",
            "SenderIdMismatchError",
        }:
            unregistered.append(idx)

    logger.info(
        "fcm dispatch complete",
        extra={
            "step": "fcm_send_complete",
            "tokens": len(tokens),
            "success_count": response.success_count,
            "failure_count": response.failure_count,
            "unregistered": len(unregistered),
        },
    )
    return FcmDispatchResult(
        success_count=response.success_count,
        failure_count=response.failure_count,
        message_ids=message_ids,
        unregistered_token_indices=unregistered,
    )
