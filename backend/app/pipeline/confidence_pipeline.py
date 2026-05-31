"""
Confidence pipeline — normalizes extracted field confidence scores.

Confidence is stored as float 0.0–1.0. Display thresholds are NOT hardcoded here;
Android decides what is "low confidence" from the float value.

Threat mitigations:
  T-02-13: Field values are not logged; only field names and confidence are logged.
"""

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


def normalize_field_confidence(
    fields: Dict[str, Any],
    ocr_result: Any,
) -> List[Dict[str, Any]]:
    """Normalize extracted fields into a flat list with confidence scores.

    Each returned item contains:
      - field_name: str — the name of the field family (e.g. "dates")
      - value: Any — the extracted value(s)
      - confidence: float — 0.0..1.0

    Confidence is derived from the OCR page confidence for the page where the
    field was found. When page-level confidence is not available, defaults to
    the mean OCR confidence across all pages.

    Args:
        fields: Dict of field_name -> value(s) as returned by extract_entities
                OR a simpler dict of field_name -> value for display card use.
        ocr_result: OcrResult instance with .pages list of page confidence dicts.

    Returns:
        List of dicts: [{field_name, value, confidence}, ...]
    """
    # Compute mean OCR confidence across all pages as the default confidence
    pages = getattr(ocr_result, "pages", [])
    if pages:
        mean_conf = sum(p.get("confidence", 1.0) for p in pages) / len(pages)
    else:
        mean_conf = 1.0

    mean_conf = round(float(mean_conf), 4)

    result: List[Dict[str, Any]] = []
    for field_name, value in fields.items():
        # Apply per-field confidence modifiers based on field type reliability.
        # These are empirically tuned multipliers; not display thresholds.
        modifier = _CONFIDENCE_MODIFIERS.get(field_name, 1.0)
        confidence = round(min(1.0, max(0.0, mean_conf * modifier)), 4)

        result.append(
            {
                "field_name": field_name,
                "value": value,
                "confidence": confidence,
            }
        )

    return result


# ---------------------------------------------------------------------------
# Per-field confidence modifiers (empirical; tuned against synthetic corpus).
# Values > 1.0 are clamped to 1.0 above.
# ---------------------------------------------------------------------------

_CONFIDENCE_MODIFIERS: Dict[str, float] = {
    # High reliability fields — structural patterns are very reliable
    "dates": 1.0,
    "amounts": 1.0,
    "policy_numbers": 1.0,
    "serial_numbers": 1.0,
    # Medium reliability — party extraction has more noise
    "parties": 0.85,
    "coverage_limits": 0.9,
    "renewal_windows": 0.9,
    # Lower reliability — obligation sentences can be imprecise
    "obligations": 0.75,
}
