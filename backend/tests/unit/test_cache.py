import json
import re
from unittest.mock import AsyncMock

import pytest
from redis.asyncio import Redis

from app.core import cache


def test_redis_client_created_from_settings_url():
    assert isinstance(cache.redis_client, Redis)


def test_build_cache_key_returns_64_char_hex_string():
    key = cache.build_cache_key("u1", "when does my lease expire", 3)

    assert len(key) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", key)


def test_build_cache_key_is_deterministic():
    first = cache.build_cache_key("u1", "when does my lease expire", 3)
    second = cache.build_cache_key("u1", "when does my lease expire", 3)

    assert first == second


async def test_cache_get_returns_none_when_key_absent(monkeypatch):
    mock_redis = AsyncMock()
    mock_redis.get.return_value = None
    monkeypatch.setattr(cache, "redis_client", mock_redis)

    assert await cache.cache_get("missing") is None


async def test_cache_set_uses_setex_with_json_payload(monkeypatch):
    mock_redis = AsyncMock()
    monkeypatch.setattr(cache, "redis_client", mock_redis)

    value = {"answer_text": "Lease expires May 31."}
    await cache.cache_set("cache-key", value, ttl_seconds=123)

    mock_redis.setex.assert_awaited_once_with("cache-key", 123, json.dumps(value))
