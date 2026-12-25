#!/usr/bin/env python3
"""Validate the v0.3.0 matched benchmark outputs without external access."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
HISTORICAL_EVENT_ENGINE_REF = "18db0544ce115ac02b83bce1acb6e9fa19f6b91b"

REQUIRED_COLUMNS = {
    "scenario",
    "seed",
    "claim_index",
    "cash_fact_match",
    "renewal_effective_match",
    "recovery_case_expectation_match",
    "evidence_parity_eligible",
    "evidence_retrieval_match",
    "decision_parity_eligible",
    "decision_outcome_match",
    "recovery_application_match",
    "operation_parity_eligible",
    "operation_permission_match",
    "reconciliation_status",
    "event_pending_events",
}


def check(name: str, passed: bool, detail: str = "") -> bool:
    status = "PASS" if passed else "FAIL"
    suffix = f" — {detail}" if detail else ""
    print(f"{status} {name}{suffix}")
    return passed


def validate(output_dir: Path, *, historical_git: bool = False) -> bool:
    claims_path = output_dir / "matched_claims.csv"
    summary_path = output_dir / "matched_summary.csv"
    manifest_path = output_dir / "run_manifest.json"
    required_files = (claims_path, summary_path, manifest_path)
    if not all(path.is_file() for path in required_files):
        missing = [str(path) for path in required_files if not path.is_file()]
        return check("required artefacts", False, f"missing: {missing}")

    rows = pd.read_csv(claims_path)
    summary = pd.read_csv(summary_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    passed = True

    passed &= check("benchmark schema", REQUIRED_COLUMNS.issubset(rows.columns))
    expected_n = int(manifest["sampling"]["expected_trace_count"])
    passed &= check("trace count", len(rows) == expected_n, f"{len(rows)} / {expected_n}")
    passed &= check(
        "unique scenario/seed/claim keys",
        not rows.duplicated(["scenario", "seed", "claim_index"]).any(),
    )
    for column in (
        "cash_fact_match",
        "renewal_effective_match",
        "recovery_case_expectation_match",
    ):
        passed &= check(f"{column} exact replay", bool(rows[column].astype(bool).all()))

    for column, eligible_column in (
        ("operation_permission_match", "operation_parity_eligible"),
        ("evidence_retrieval_match", "evidence_parity_eligible"),
        ("decision_outcome_match", "decision_parity_eligible"),
    ):
        eligible = rows[eligible_column].astype(bool)
        values = rows.loc[eligible, column]
        passed &= check(
            f"{column} on eligible traces",
            bool(values.notna().all() and values.astype(bool).all()),
            f"n={int(eligible.sum())}",
        )

    recovery_eligible = rows["recovery_application_match"].notna()
    recovery_values = rows.loc[recovery_eligible, "recovery_application_match"]
    passed &= check(
        "recovery application parity",
        bool(recovery_values.astype(bool).all()),
        f"n={len(recovery_values)}",
    )
    passed &= check(
        "reconciliation complete",
        bool((rows["reconciliation_status"] == "consistent").all()),
    )
    passed &= check(
        "event queue drained",
        bool((rows["event_pending_events"] == 0).all()),
    )
    passed &= check(
        "summary includes overall and scenario rows",
        set(rows["scenario"].unique()).union({"overall"}).issubset(
            set(summary["scenario"].astype(str))
        ),
    )
    passed &= check(
        "manifest matched replay contract",
        manifest.get("matched_replay_contract", {}).get(
            "same_exogenous_population_draws"
        )
        is True
        and manifest.get("event_transport", {}).get("max_latency_days") == 0,
    )
    source_hashes = manifest.get("source_file_sha256", {})
    passed &= check(
        "manifest source fingerprint",
        isinstance(source_hashes, dict)
        and bool(source_hashes)
        and all(
            isinstance(value, str)
            and len(value) == 64
            and all(character in "0123456789abcdef" for character in value)
            for value in source_hashes.values()
        ),
        f"{len(source_hashes) if isinstance(source_hashes, dict) else 0} files hashed",
    )
    passed &= check(
        "manifest records working-tree state",
        "source_worktree_dirty" in manifest and "source_branch" in manifest,
    )
    source_hashes_match = bool(source_hashes)
    if historical_git:
        source_refs = tuple(
            ref
            for ref in (manifest.get("source_git_commit"), HISTORICAL_EVENT_ENGINE_REF)
            if isinstance(ref, str) and ref
        )
        for relative_path, expected_hash in source_hashes.items():
            matched = False
            for source_ref in source_refs:
                result = subprocess.run(
                    [
                        "git",
                        "-c",
                        f"safe.directory={PROJECT_ROOT}",
                        "show",
                        f"{source_ref}:{relative_path}",
                    ],
                    cwd=PROJECT_ROOT,
                    capture_output=True,
                    check=False,
                )
                if result.returncode == 0:
                    actual_hash = hashlib.sha256(result.stdout).hexdigest()
                    if actual_hash == expected_hash:
                        matched = True
                        break
            if not matched:
                source_hashes_match = False
                break
        source_fingerprint_label = "manifest source fingerprints match historical Git blobs"
    else:
        for relative_path, expected_hash in source_hashes.items():
            source_path = PROJECT_ROOT / relative_path
            if not source_path.is_file():
                source_hashes_match = False
                break
            actual_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
            if actual_hash != expected_hash:
                source_hashes_match = False
                break
        source_fingerprint_label = "manifest source fingerprints match current files"
    passed &= check(source_fingerprint_label, source_hashes_match)
    return bool(passed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir",
        default="outputs/v0.3.0-matched-benchmark",
    )
    parser.add_argument(
        "--historical-git",
        action="store_true",
        help=(
            "verify recorded source hashes against the historical Git blobs; "
            "use after later releases have changed shared source files"
        ),
    )
    args = parser.parse_args()
    print("===== v0.3.0 MATCHED BENCHMARK VALIDATION =====")
    passed = validate(Path(args.input_dir), historical_git=args.historical_git)
    print("OVERALL RESULT: " + ("PASS" if passed else "FAIL"))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
