"""Unit tests for confidence_service (Phase 3 follow-up).

Covers both legacy OCR-only score() and the new multi-signal compute() entry
points. Tests do not exercise env-var monkeypatching because Settings is
loaded at module import; thresholds are validated via the ConfidenceThreshold
DB row override path instead.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.confidence_service import compute, score


def _ocr_node(ocr_confidence: float):
    node = MagicMock()
    node.node = MagicMock()
    node.node.metadata = {"ocr_confidence": ocr_confidence}
    return node


def _mock_db(threshold=None):
    mock_db = MagicMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = threshold
    mock_db.execute = AsyncMock(return_value=mock_result)
    return mock_db


async def test_score_high_when_ocr_min_above_floor():
    level, warning, ocr_min = await score([_ocr_node(0.9)], "other", _mock_db())
    assert level == "high"
    assert warning == "none"
    assert ocr_min == pytest.approx(0.9)


async def test_score_medium_when_between_thresholds():
    level, warning, ocr_min = await score([_ocr_node(0.55)], "other", _mock_db())
    assert level == "medium"
    assert warning == "none"
    assert ocr_min == pytest.approx(0.55)


async def test_score_low_below_low_threshold():
    level, warning, ocr_min = await score([_ocr_node(0.3)], "other", _mock_db())
    assert level == "low"
    assert warning == "low_confidence"
    assert ocr_min == pytest.approx(0.3)


async def test_score_high_stakes_warning_triggered_for_insurance():
    level, warning, _ = await score([_ocr_node(0.4)], "insurance", _mock_db())
    assert warning == "high_stakes"


async def test_db_threshold_overrides_defaults_via_score():
    threshold = MagicMock(low_threshold=0.5, high_threshold=0.8)
    level, _, _ = await score([_ocr_node(0.45)], "other", _mock_db(threshold))
    assert level == "low"


# ---------------------------------------------------------------------------
# Multi-signal compute() tests
# ---------------------------------------------------------------------------


async def test_compute_not_answerable_returns_none_level():
    level, warning, ocr_min = await compute(
        answerability="not_answerable",
        coverage=0.0,
        ocr_min=0.97,
        high_stakes="insurance",
        is_complete_list=True,
        document_category="insurance",
        db=_mock_db(),
    )
    assert level == "none"
    assert warning == "none"
    assert ocr_min == pytest.approx(0.97)


async def test_compute_high_requires_full_coverage_and_high_ocr():
    level, warning, _ = await compute(
        answerability="answerable",
        coverage=1.0,
        ocr_min=0.99,
        high_stakes="none",
        is_complete_list=True,
        document_category="default",
        db=_mock_db(),
    )
    assert level == "high"
    assert warning == "none"


async def test_compute_partial_list_downgrades_to_low_confidence_warning():
    level, warning, _ = await compute(
        answerability="answerable",
        coverage=1.0,
        ocr_min=0.99,
        high_stakes="none",
        is_complete_list=False,
        document_category="default",
        db=_mock_db(),
    )
    assert warning == "low_confidence"
    assert level in {"medium", "low"}


async def test_compute_high_stakes_with_low_ocr_yields_high_stakes_warning():
    level, warning, _ = await compute(
        answerability="answerable",
        coverage=1.0,
        ocr_min=0.3,
        high_stakes="insurance",
        is_complete_list=True,
        document_category="insurance",
        db=_mock_db(),
    )
    assert warning == "high_stakes"
    assert level == "low"


async def test_compute_partial_coverage_lowers_to_medium():
    level, warning, _ = await compute(
        answerability="answerable",
        coverage=0.5,
        ocr_min=0.8,
        high_stakes="none",
        is_complete_list=True,
        document_category="default",
        db=_mock_db(),
    )
    assert level == "medium"


async def test_compute_high_confidence_focused_amount_lookup():
    """UAT regression: 'What is the total monthly premium?' must return high
    confidence with no warning when the LLM cited the one premium chunk and
    it validated. Faithfulness coverage (validated / supporting) is 1.0 here,
    not validated / retrieved which would have produced a spurious 0.2.
    """
    level, warning, ocr_min = await compute(
        answerability="answerable",
        coverage=1.0,
        ocr_min=1.0,
        high_stakes="insurance",
        is_complete_list=True,
        document_category="insurance",
        db=_mock_db(),
    )
    assert level == "high"
    assert warning == "none"
    assert ocr_min == pytest.approx(1.0)
