"""Async Redis answer cache for Q&A responses.

Cache key: SHA256(user_id:query_normalized:vault_version)
TTL: 3600 seconds (1 hour)
Invalidation: vault_version incremented on document upload/delete.
"""

import hashlib
import json
import logging

from redis.asyncio import Redis

from app.core.config import settings

logger = logging.getLogger(__name__)

redis_client: Redis = Redis.from_url(settings.redis_url, decode_responses=True)


def build_cache_key(
    user_id: str,
    query_normalized: str,
    vault_version: int,
    prompt_version: str = "v2",
) -> str:
    """Build a deterministic SHA-256 cache key.

    Includes vault_version so cache busts automatically when the user's
    document set changes. Includes prompt_version so a prompt/pipeline bump
    invalidates stale answers from prior phase iterations.
    """
    raw = f"{user_id}:{query_normalized}:{vault_version}:{prompt_version}"
    return hashlib.sha256(raw.encode()).hexdigest()


def normalize_query(query: str) -> str:
    return query.strip().lower()


async def cache_get(key: str) -> dict | None:
    try:
        cached = await redis_client.get(key)
        if cached is None:
            return None
        return json.loads(cached)
    except Exception as exc:
        logger.warning("Redis cache_get failed (key=%s): %s", key[:8], exc)
        return None


async def cache_set(key: str, value: dict, ttl_seconds: int = 3600) -> None:
    try:
        await redis_client.setex(key, ttl_seconds, json.dumps(value))
    except Exception as exc:
        logger.warning("Redis cache_set failed (key=%s): %s", key[:8], exc)
