#!/usr/bin/env python3
"""Validate the v0.7 deterministic adversarial transport matrix."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs" / "v0.7.0"
REQUIRED = {
    "nominal",
    "latency_and_duplicates",
    "independent_failures",
    "correlated_outage_recovery",
    "sustained_outage_exhaustion",
    "combined_stress",
}


def main() -> int:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    csv_path = output / "adversarial_transport_matrix.csv"
    summary_path = output / "adversarial_transport_summary.json"
    if not csv_path.is_file() or not summary_path.is_file():
        raise SystemExit("missing v0.7 matrix outputs; run the matrix runner first")

    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != len(REQUIRED) or {row["scenario"] for row in rows} != REQUIRED:
        raise SystemExit("scenario matrix is incomplete or contains unexpected scenarios")

    for row in rows:
        messages = int(row["message_count"])
        attempts = int(row["total_attempts"])
        failed_attempts = int(row["failed_attempts"])
        retries = int(row["transport_retries"])
        scheduled = int(row["scheduled_messages"])
        final_failed = int(row["final_failed_messages"])
        processed = int(row["handlers_processed"])
        duplicates = int(row["duplicates_dropped"])
        if messages != 32 or attempts != messages + retries:
            raise SystemExit(f"attempt accounting failed for {row['scenario']}")
        if scheduled + final_failed != messages or failed_attempts > attempts:
            raise SystemExit(f"delivery accounting failed for {row['scenario']}")
        if processed > scheduled or processed > messages:
            raise SystemExit(f"handler at-most-once bound failed for {row['scenario']}")
        if duplicates > int(row["duplicate_deliveries_scheduled"]):
            raise SystemExit(f"duplicate accounting failed for {row['scenario']}")
        if row["at_most_once"].lower() != "true" or row["reproducible"].lower() != "true":
            raise SystemExit(f"invariant/reproducibility flag failed for {row['scenario']}")
        config = json.loads(row["config_json"])
        if not isinstance(config.get("outage_windows"), list):
            raise SystemExit(f"outage configuration missing for {row['scenario']}")

    recovery = next(row for row in rows if row["scenario"] == "correlated_outage_recovery")
    if int(recovery["handlers_processed"]) != 32 or int(recovery["failed_attempts"]) != 64:
        raise SystemExit("correlated outage recovery did not match the inclusive 2-day failure window")
    sustained = next(row for row in rows if row["scenario"] == "sustained_outage_exhaustion")
    if int(sustained["final_failed_messages"]) != 32 or int(sustained["handlers_processed"]) != 0:
        raise SystemExit("sustained outage did not exhaust all configured retries")
    duplicate = next(row for row in rows if row["scenario"] == "latency_and_duplicates")
    duplicate_count = int(duplicate["duplicate_deliveries_scheduled"])
    if duplicate_count <= 0 or int(duplicate["duplicates_dropped"]) != duplicate_count:
        raise SystemExit("duplicate scenario did not drop every scheduled duplicate delivery")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("stage") != "v0.7.0" or summary.get("scenario_count") != len(REQUIRED):
        raise SystemExit("summary metadata is inconsistent")
    if not summary.get("all_scenarios_reproducible") or not summary.get("all_scenarios_at_most_once"):
        raise SystemExit("summary reports an invariant or reproducibility failure")
    print(f"v0.7 adversarial matrix validation passed ({len(rows)} scenarios)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
