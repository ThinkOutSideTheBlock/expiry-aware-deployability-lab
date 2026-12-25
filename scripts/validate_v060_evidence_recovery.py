#!/usr/bin/env python3
"""Validate the v0.6 evidence-retrieval scenario outputs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs" / "v0.6.0"
REQUIRED = {
    "verified": "verified",
    "transient_retry": "verified",
    "expired": "expired",
    "missing": "missing",
    "corrupted": "corrupted",
    "identity_mismatch": "identity_mismatch",
    "transport_exhausted": "retry_exhausted",
    "delayed_response": "verified",
}


def main() -> int:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    csv_path = output / "evidence_recovery_scenarios.csv"
    summary_path = output / "evidence_recovery_summary.json"
    if not csv_path.is_file() or not summary_path.is_file():
        raise SystemExit("missing v0.6 scenario outputs; run the scenario runner first")

    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != len(REQUIRED):
        raise SystemExit(f"expected {len(REQUIRED)} scenario rows, got {len(rows)}")
    if {row["scenario"] for row in rows} != set(REQUIRED):
        raise SystemExit("scenario names do not match the v0.6 specification")

    for row in rows:
        expected = REQUIRED[row["scenario"]]
        if row["expected_status"] != expected or row["retrieval_status"] != expected:
            raise SystemExit(f"unexpected status for {row['scenario']}: {row['retrieval_status']}")
        verified = row["retrieval_status"] == "verified"
        if (row["verified"].lower() == "true") != verified:
            raise SystemExit(f"verified flag conflicts with status for {row['scenario']}")
        attempts = int(row["application_attempts"])
        if not 1 <= attempts <= 3:
            raise SystemExit(f"attempt bound violated for {row['scenario']}")

    transient = next(row for row in rows if row["scenario"] == "transient_retry")
    if int(transient["application_attempts"]) != 2:
        raise SystemExit("transient recovery must complete on the second application attempt")
    exhausted = next(row for row in rows if row["scenario"] == "transport_exhausted")
    if int(exhausted["application_attempts"]) != 3:
        raise SystemExit("permanent transport failure must consume exactly three attempts")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("stage") != "v0.6.0" or summary.get("scenario_count") != len(REQUIRED):
        raise SystemExit("summary metadata is inconsistent")
    if not summary.get("expected_status_match") or not summary.get("all_verified_flags_match_status"):
        raise SystemExit("summary reports an unexpected scenario result")
    print(f"v0.6 evidence retrieval validation passed ({len(rows)} scenarios)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
