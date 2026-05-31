"""Multi-signal confidence scoring for Phase 3 Grounded Q&A.

`compute()` is the new entry point used by the rewritten qa_service.ask
pipeline. It blends answerability, evidence coverage, OCR floor, the
high-stakes category, and list completeness into a single
(level, warning, ocr_min) triple.

`score()` is the legacy entry point (OCR-only) preserved for any caller
that did not migrate yet — it now delegates to compute() with sensible
defaults so behavior is consistent.
"""

from __future__ import annotations

import logging
from typing import Literal

from sqlalchemy import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.models.db import ConfidenceThreshold

logger = logging.getLogger(__name__)

HIGH_STAKES_DOMAINS = {"insurance", "contracts", "bills", "legal", "financial"}

ConfidenceLevel = Literal["none", "low", "medium", "high"]
WarningState = Literal["none", "high_stakes", "low_confidence"]


async def compute(
    *,
    answerability: str,
    coverage: float,
    ocr_min: float,
    high_stakes: str,
    is_complete_list: bool,
    document_category: str,
    db: AsyncSession,
    structured_field_support: bool = False,
    focused_single_fact: bool = False,
) -> tuple[ConfidenceLevel, WarningState, float]:
    """Compute confidence + warning state from the new multi-signal inputs.

    Args:
        answerability: "answerable" | "partially_answerable" | "not_answerable"
        coverage: fraction of evidence_nodes that survived citation validation (0.0..1.0)
        ocr_min: lowest OCR confidence across cited chunks (0.0..1.0)
        high_stakes: "insurance" | "legal" | "financial" | "none"
        is_complete_list: False if LLM indicated the list answer is incomplete
        document_category: the queried document_category for threshold lookup
        db: AsyncSession for ConfidenceThreshold lookup
        structured_field_support: True when at least one validated citation has
            source_type == "structured_field". Enables the focused single-fact
            high-confidence override below.
        focused_single_fact: True only for focused amount/date/fact lookups
            with is_complete_list=True and wants_all_matching=False. Combined
            with structured_field_support + high OCR, this lets a single-fact
            answer keep High confidence even when an additional claimed chunk
            failed citation validation. List/partial answers do NOT take this
            path.

    Returns:
        (level, warning, ocr_min) — ocr_min is echoed back so the audit log
        captures the same value used in scoring.
    """
    coverage = max(0.0, min(1.0, float(coverage or 0.0)))
    ocr_min = max(0.0, min(1.0, float(ocr_min or 0.0)))

    low_threshold, high_floor = await _load_thresholds(db, document_category)
    high_stakes_floor = float(settings.high_stakes_ocr_floor)

    if answerability == "not_answerable":
        # No-result: caller wraps as no_result and UI hides the label.
        return "none", "none", ocr_min

    is_high_stakes = (high_stakes or "none").lower() in HIGH_STAKES_DOMAINS or (
        (document_category or "").lower() in HIGH_STAKES_DOMAINS
    )

    # Targeted high-confidence override for single-fact structured-field
    # answers. Keeps list / partial / chunk-only answers on the conservative
    # path. See feedback-confidence-thresholds memory for rationale.
    if (
        answerability == "answerable"
        and is_complete_list
        and focused_single_fact
        and structured_field_support
        and ocr_min >= high_floor
    ):
        logger.debug(
            "confidence override (focused single-fact + structured field): "
            "ocr_min=%.2f coverage=%.2f → high/none",
            ocr_min, coverage,
        )
        return "high", "none", ocr_min

    level: ConfidenceLevel
    if (
        answerability == "answerable"
        and is_complete_list
        and coverage >= 0.7
        and ocr_min >= high_floor
    ):
        level = "high"
    elif coverage >= 0.4 and ocr_min >= low_threshold:
        level = "medium"
    else:
        level = "low"

    warning: WarningState = "none"
    if is_high_stakes and ocr_min < high_stakes_floor:
        warning = "high_stakes"
    elif level == "low" or answerability == "partially_answerable" or not is_complete_list:
        warning = "low_confidence"

    if is_high_stakes and warning == "none" and level != "high":
        # High-stakes with medium confidence — keep the warning so users verify.
        warning = "low_confidence"

    logger.debug(
        "confidence computed: ans=%s coverage=%.2f ocr_min=%.2f high_stakes=%s level=%s warning=%s",
        answerability, coverage, ocr_min, high_stakes, level, warning,
    )
    return level, warning, ocr_min


async def score(
    source_nodes: list,
    document_category: str,
    db: AsyncSession,
) -> tuple[str, str, float]:
    """Legacy OCR-only entry point.

    Delegates to compute() with answerability="answerable", coverage=1.0, and
    is_complete_list=True so callers that didn't migrate still get a sensible
    answer. New code should call compute() directly.
    """
    ocr_scores = []
    for source_node in source_nodes:
        node = getattr(source_node, "node", None)
        metadata = getattr(node, "metadata", {}) if node is not None else {}
        ocr_scores.append(float(metadata.get("ocr_confidence", 1.0)))

    ocr_min = min(ocr_scores) if ocr_scores else 0.0
    high_stakes = (
        "insurance"
        if (document_category or "").lower() in HIGH_STAKES_DOMAINS
        else "none"
    )
    return await compute(
        answerability="answerable",
        coverage=1.0,
        ocr_min=ocr_min,
        high_stakes=high_stakes,
        is_complete_list=True,
        document_category=document_category,
        db=db,
    )


async def _load_thresholds(db: AsyncSession, document_category: str) -> tuple[float, float]:
    try:
        result = await db.execute(
            select(ConfidenceThreshold).where(
                ConfidenceThreshold.category == document_category
            )
        )
        row = result.scalar_one_or_none()
    except Exception as exc:
        logger.debug("threshold lookup failed (%s); falling back to defaults", exc)
        row = None
    low_threshold = float(
        row.low_threshold if row else settings.low_confidence_threshold_default
    )
    high_floor = float(
        row.high_threshold if row else settings.high_confidence_floor
    )
    return low_threshold, high_floor
