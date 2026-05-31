from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.core import qdrant


async def test_count_vectors_returns_zero_when_collection_missing():
    with patch.object(
        qdrant._qdrant_client,
        "collection_exists",
        new_callable=AsyncMock,
        return_value=False,
    ) as collection_exists, patch.object(
        qdrant._qdrant_client,
        "count",
        new_callable=AsyncMock,
    ) as count:
        result = await qdrant.count_vectors_for_document("user-001", "doc-001")

    assert result == 0
    collection_exists.assert_awaited_once_with(collection_name="user_user001")
    count.assert_not_called()


async def test_delete_vectors_skips_delete_when_collection_missing():
    with patch.object(
        qdrant._qdrant_client,
        "collection_exists",
        new_callable=AsyncMock,
        return_value=False,
    ), patch.object(
        qdrant._qdrant_client,
        "delete",
        new_callable=AsyncMock,
    ) as delete:
        result = await qdrant.delete_vectors_for_document("user-001", "doc-001")

    assert result == 0
    delete.assert_not_called()


async def test_delete_user_collection_skips_missing_collection():
    with patch.object(
        qdrant._qdrant_client,
        "collection_exists",
        new_callable=AsyncMock,
        return_value=False,
    ), patch.object(
        qdrant._qdrant_client,
        "delete_collection",
        new_callable=AsyncMock,
    ) as delete_collection:
        await qdrant.delete_user_collection("user-001")

    delete_collection.assert_not_called()


async def test_count_vectors_counts_existing_collection():
    with patch.object(
        qdrant._qdrant_client,
        "collection_exists",
        new_callable=AsyncMock,
        return_value=True,
    ), patch.object(
        qdrant._qdrant_client,
        "count",
        new_callable=AsyncMock,
        return_value=SimpleNamespace(count=3),
    ) as count:
        result = await qdrant.count_vectors_for_document("user-001", "doc-001")

    assert result == 3
    count.assert_awaited_once()
