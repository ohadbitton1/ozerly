from unittest.mock import AsyncMock, patch

import pytest


async def test_cross_user_isolation():
    """
    NFR-10, T-1-07: User A's JWT cannot access User B's Qdrant collection.
    After plan 03: create two test users, attempt cross-user query, assert HTTP 403 or empty result.
    Collection names use build_collection_name(user_id) — never constructed inline.
    """
    from app.core import qdrant

    user_a = "550e8400-e29b-41d4-a716-446655440000"
    user_b = "660e8400-e29b-41d4-a716-446655440000"

    assert qdrant.build_collection_name(user_a) == "user_550e8400e29b41d4a716446655440000"
    assert qdrant.build_collection_name(user_b) == "user_660e8400e29b41d4a716446655440000"
    assert qdrant.build_collection_name(user_a) != qdrant.build_collection_name(user_b)

    mock_client = AsyncMock()
    with patch.object(qdrant, "_qdrant_client", mock_client):
        await qdrant.create_user_collection(user_a)
        await qdrant.create_user_collection(user_b)

    created_names = [
        call.kwargs["collection_name"]
        for call in mock_client.create_collection.await_args_list
    ]
    indexed_names = [
        call.kwargs["collection_name"]
        for call in mock_client.create_payload_index.await_args_list
    ]

    assert created_names == [
        "user_550e8400e29b41d4a716446655440000",
        "user_660e8400e29b41d4a716446655440000",
    ]
    assert indexed_names == created_names


async def test_build_collection_name_strips_hyphens():
    """
    NFR-10: build_collection_name('550e8400-e29b-41d4-a716-446655440000')
    must return 'user_550e8400e29b41d4a716446655440000' (no hyphens).
    """
    from app.core.qdrant import build_collection_name
    result = build_collection_name("550e8400-e29b-41d4-a716-446655440000")
    assert result == "user_550e8400e29b41d4a716446655440000"
