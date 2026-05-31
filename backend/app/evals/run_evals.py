"""Ozerly evaluation harness.

Usage:
    python -m app.evals.run_evals --qa-faithfulness
    python -m app.evals.run_evals --qa-context-recall
    python -m app.evals.run_evals --eval-threshold=0.90

Exit codes:
    0 = all requested evals pass threshold
    1 = one or more evals below threshold or error
"""

import argparse
import json
import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

CORPUS_DIR = Path(__file__).parent / "corpus"
CORPUS_FILES = [
    "lease_qa.json",
    "insurance_qa.json",
    "financial_qa.json",
    "high_stakes_qa.json",
]


def load_corpus(files: list[str] = CORPUS_FILES) -> list[dict]:
    """Load and merge labeled Q&A corpus from JSON files."""
    items: list[dict] = []
    for filename in files:
        path = CORPUS_DIR / filename
        if not path.exists():
            logger.warning("Corpus file not found: %s", path)
            continue
        with path.open(encoding="utf-8") as file:
            file_items = json.load(file)
        items.extend(file_items)
        logger.info("Loaded %d items from %s", len(file_items), filename)
    logger.info("Total corpus: %d items", len(items))
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description="Ozerly Q&A eval harness")
    parser.add_argument(
        "--qa-faithfulness",
        action="store_true",
        help="Run RAGAS faithfulness eval",
    )
    parser.add_argument(
        "--qa-context-recall",
        action="store_true",
        help="Run RAGAS context recall eval",
    )
    parser.add_argument(
        "--eval-threshold",
        type=float,
        default=0.85,
        help="Pass threshold (default 0.85)",
    )
    args = parser.parse_args()

    if not args.qa_faithfulness and not args.qa_context_recall:
        parser.print_help()
        return 0

    corpus = load_corpus()
    if not corpus:
        logger.error("No corpus items loaded; ensure backend/app/evals/corpus/*.json files exist")
        return 1

    all_passed = True

    if args.qa_faithfulness:
        from app.evals.judges.faithfulness import run_faithfulness_eval

        score, passed = run_faithfulness_eval(corpus, threshold=args.eval_threshold)
        if not passed:
            logger.error(
                "FAITHFULNESS GATE FAILED: score=%.3f < threshold=%.2f",
                score,
                args.eval_threshold,
            )
            all_passed = False
        else:
            logger.info("Faithfulness gate PASSED: %.3f >= %.2f", score, args.eval_threshold)

    if args.qa_context_recall:
        logger.warning(
            "Context recall eval requires a live LLM. "
            "Run manually with OPENAI_API_KEY set. Marking as not-run."
        )
        all_passed = False  # Fail the gate so CI is not silently bypassed

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
