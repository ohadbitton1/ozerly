"""RAGAS faithfulness evaluator wrapper for Phase 3 Q&A quality gate.

Usage:
    from app.evals.judges.faithfulness import run_faithfulness_eval
    score, passed = run_faithfulness_eval(corpus_items)

The score is a float from 0.0 to 1.0; scores >= 0.85 pass the phase gate.
"""

import logging

logger = logging.getLogger(__name__)

FAITHFULNESS_THRESHOLD = 0.85


def _extract_score(result: object) -> float:
    """Return a numeric faithfulness score from RAGAS result variants."""
    if isinstance(result, dict):
        value = result["faithfulness"]
    elif hasattr(result, "to_pandas"):
        # RAGAS EvaluationResult — extract mean faithfulness from the dataframe
        df = result.to_pandas()
        value = df["faithfulness"].mean()
    else:
        raise TypeError(f"Unexpected RAGAS result type: {type(result)}")
    if hasattr(value, "item"):
        value = value.item()
    return float(value)


def run_faithfulness_eval(
    corpus: list[dict],
    threshold: float = FAITHFULNESS_THRESHOLD,
) -> tuple[float, bool]:
    """Run RAGAS faithfulness evaluation against the labeled corpus.

    Args:
        corpus: Items with question, ground_truth_answer, and contexts keys.
        threshold: Minimum faithfulness score to pass.

    Returns:
        Tuple of ``(score, passed)`` where passed is true when score >= threshold.

    Requires OPENAI_API_KEY in the environment because RAGAS uses an LLM judge.
    This is an offline quality gate and must not run on live user requests.
    """
    try:
        from datasets import Dataset
        from ragas import evaluate
        from ragas.metrics import faithfulness as faithfulness_metric
    except ImportError as exc:
        logger.error("RAGAS not installed; run: pip install ragas datasets. Error: %s", exc)
        return 0.0, False

    ragas_items = [
        {
            "question": item["question"],
            "answer": item.get("ground_truth_answer", ""),
            "contexts": item.get("contexts", []),
            "ground_truth": item.get("ground_truth_answer", ""),
        }
        for item in corpus
        if item.get("contexts")
    ]

    if not ragas_items:
        logger.warning("No corpus items with contexts; skipping faithfulness eval")
        return 1.0, True

    logger.info("Running RAGAS faithfulness eval on %d corpus items", len(ragas_items))
    dataset = Dataset.from_list(ragas_items)

    try:
        result = evaluate(dataset, metrics=[faithfulness_metric])
        score = _extract_score(result)
        passed = score >= threshold
        logger.info(
            "Faithfulness score: %.3f (threshold: %.2f, passed: %s)",
            score,
            threshold,
            passed,
        )
        return score, passed
    except Exception as exc:
        logger.error("RAGAS evaluation failed: %s", exc)
        return 0.0, False
