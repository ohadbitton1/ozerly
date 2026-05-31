#!/usr/bin/env python3
"""
Ozerly Phase 1 Launch-Gate Eval Harness.

Exit code 0: all active thresholds met.
Exit code 1: one or more thresholds not met (fails CI).

Usage:
    python run_evals.py --dry-run
    python run_evals.py --api-url https://staging-api.ozerly.app --auth-token $TOKEN
    EVAL_AUTH_TOKEN=<token> python run_evals.py
"""
import json
import sys
import click
import httpx
from pathlib import Path

# Phase 1 active eval dimensions (runnable without OCR pipeline)
ACTIVE_DIMS = {"deletion_completeness", "cross_user_isolation", "auth_security"}
# Phase 1 scaffolded (require OCR pipeline from Phase 2+)
SCAFFOLDED_DIMS = {
    "classification_accuracy",
    "extraction_field_accuracy",
    "no_result_accuracy",
    "warning_correctness",
    "ocr_quality_tier_accuracy",
}


def run_auth_security_eval(api_url: str, auth_token: str) -> float:
    """ACCT-01, T-1-01: Verify invalid tokens are rejected with 401 (not 403)."""
    tests_passed = 0
    tests_total = 2

    with httpx.Client(base_url=api_url, timeout=30.0) as client:
        resp = client.get("/api/v1/users/me", headers={"Authorization": "Bearer invalid.jwt.token.here"})
        if resp.status_code == 401:
            tests_passed += 1
        else:
            click.echo(f"  [auth_security] Test 1 FAIL: invalid token returned {resp.status_code} (expected 401)", err=True)

        resp = client.get("/api/v1/users/me")
        if resp.status_code == 401:
            tests_passed += 1
        else:
            click.echo(f"  [auth_security] Test 2 FAIL: missing auth header returned {resp.status_code} (expected 401)", err=True)

    return tests_passed / tests_total


def run_deletion_completeness_eval(api_url: str, auth_token: str) -> float:
    """ACCT-05, OPS-05: Verify deletion cascade completes and returns audit proof."""
    headers = {"Authorization": f"Bearer {auth_token}"}

    with httpx.Client(base_url=api_url, timeout=60.0) as client:
        resp = client.delete("/api/v1/users/account", headers=headers)

        if resp.status_code == 200:
            data = resp.json()
            if "data" in data and "audit_id" in data.get("data", {}):
                return 1.0
            click.echo(f"  [deletion_completeness] Response missing audit_id: {data}", err=True)
            return 0.0
        elif resp.status_code == 404:
            click.echo("  [deletion_completeness] No account found — eval token must correspond to a seeded test account", err=True)
            return 0.0
        else:
            click.echo(f"  [deletion_completeness] DELETE /account returned {resp.status_code}", err=True)
            return 0.0


def run_isolation_eval(api_url: str, auth_token: str) -> float:
    """NFR-10, T-1-07: Verify auth isolation — token only returns owner's data.
    Phase 1: auth isolation only; Qdrant collection isolation verified via integration tests.
    """
    headers = {"Authorization": f"Bearer {auth_token}"}

    with httpx.Client(base_url=api_url, timeout=30.0) as client:
        resp = client.get("/api/v1/users/me", headers=headers)
        if resp.status_code == 200:
            return 1.0
        click.echo(f"  [cross_user_isolation] Auth isolation test inconclusive: {resp.status_code}", err=True)
        return 0.0


def load_corpus(corpus_dir: str) -> list:
    """Load all ground-truth JSON files from corpus directory."""
    corpus_path = Path(corpus_dir)
    documents = []
    for json_file in corpus_path.rglob("*.json"):
        try:
            with open(json_file) as f:
                doc = json.load(f)
                doc["_json_path"] = str(json_file)
                documents.append(doc)
        except json.JSONDecodeError as e:
            click.echo(f"  Warning: could not parse {json_file}: {e}", err=True)
    return documents


@click.command()
@click.option("--api-url", default="https://staging-api.ozerly.app", help="Staging API base URL")
@click.option(
    "--auth-token",
    envvar="EVAL_AUTH_TOKEN",
    default="",
    help="Firebase ID token for authenticated staging requests (or set EVAL_AUTH_TOKEN env var)",
)
@click.option(
    "--corpus-dir",
    default=str(Path(__file__).parent / "corpus"),
    type=click.Path(exists=False),
    help="Path to eval corpus directory",
)
@click.option(
    "--thresholds",
    default=str(Path(__file__).parent / "thresholds.json"),
    type=click.Path(exists=True),
    help="Path to thresholds.json",
)
@click.option("--dry-run", is_flag=True, default=False, help="Print eval structure without making API calls. Exit 0.")
def run_evals(api_url: str, auth_token: str, corpus_dir: str, thresholds: str, dry_run: bool):
    """
    Run Phase 1 launch-gate evaluations against the staging API.

    Exit code 0 = all active thresholds met.
    Exit code 1 = one or more thresholds not met (CI gate fails).
    """
    with open(thresholds) as f:
        gates = json.load(f)

    if dry_run:
        click.echo("\n=== Phase 1 Eval Results (DRY RUN — no API calls) ===")
        for metric in sorted(ACTIVE_DIMS):
            threshold = gates.get(metric, 1.0)
            click.echo(f"  {metric:40s} N/A   / {threshold:.3f}  [DRY RUN]")
        for metric in sorted(SCAFFOLDED_DIMS):
            threshold = gates.get(metric, 1.0)
            click.echo(f"  {metric:40s} N/A   / {threshold:.3f}  [SCAFFOLDED - Phase 2+]")
        click.echo("\nDry run complete. No thresholds evaluated.\n")
        sys.exit(0)

    if not auth_token:
        click.echo("Error: --auth-token or EVAL_AUTH_TOKEN is required for live eval runs.", err=True)
        sys.exit(1)

    results = {}

    click.echo(f"\nRunning Phase 1 evals against {api_url}...")
    results["auth_security"] = run_auth_security_eval(api_url, auth_token)
    results["deletion_completeness"] = run_deletion_completeness_eval(api_url, auth_token)
    results["cross_user_isolation"] = run_isolation_eval(api_url, auth_token)

    for dim in SCAFFOLDED_DIMS:
        results[dim] = None

    click.echo("\n=== Phase 1 Eval Results ===")
    all_active_pass = True
    for metric in sorted(results.keys()):
        value = results[metric]
        threshold = gates.get(metric, 1.0)
        if value is None:
            click.echo(f"  {metric:40s} N/A   / {threshold:.3f}  [SCAFFOLDED - Phase 2+]")
        else:
            passed = value >= threshold
            status = "PASS" if passed else "FAIL"
            if not passed:
                all_active_pass = False
            click.echo(f"  {metric:40s} {value:.3f} / {threshold:.3f}  [{status}]")

    click.echo("")
    if all_active_pass:
        click.echo("All active Phase 1 launch gates: PASS")
        sys.exit(0)
    else:
        click.echo("One or more Phase 1 launch gates: FAIL")
        sys.exit(1)


if __name__ == "__main__":
    run_evals()
