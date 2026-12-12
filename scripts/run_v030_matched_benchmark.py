#!/usr/bin/env python3
"""Run the v0.3.0 matched-input benchmark and write reproducible artefacts."""

from __future__ import annotations

import argparse
from pathlib import Path

from expiry_lab.benchmark import run_matched_benchmark, write_matched_outputs
from expiry_lab.config import DEFAULT_SCENARIOS, ModelConfig

DEFAULT_SEEDS = list(range(20261119, 20261129))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims-per-cell", type=int, default=128)
    parser.add_argument("--n-claims", type=int, default=5000)
    parser.add_argument("--seeds", type=int, nargs="+", default=DEFAULT_SEEDS)
    parser.add_argument(
        "--scenarios",
        nargs="+",
        choices=sorted(DEFAULT_SCENARIOS),
        default=sorted(DEFAULT_SCENARIOS),
    )
    parser.add_argument(
        "--output-dir",
        default="outputs/v0.3.0-matched-benchmark",
        help="New output directory; existing named files are protected by default.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Explicitly overwrite the three benchmark output files.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = ModelConfig(n_claims=args.n_claims)
    config.validate()
    print("===== v0.3.0 MATCHED BASELINE REPLAY =====")
    print(f"Population claims per scenario/seed: {config.n_claims}")
    print(f"Sampled claims per scenario/seed:   {args.claims_per_cell}")
    print(f"Scenarios: {', '.join(args.scenarios)}")
    print(f"Seeds: {', '.join(str(seed) for seed in args.seeds)}")
    print("Baseline: P3 contestable_recovery; system reference with bypass disabled")
    print("Event transport: zero latency, zero failures, zero duplicates")
    print("No Git operation will be performed.")

    rows = run_matched_benchmark(
        config=config,
        seeds=args.seeds,
        scenario_names=args.scenarios,
        claims_per_cell=args.claims_per_cell,
    )
    paths = write_matched_outputs(
        rows,
        args.output_dir,
        config=config,
        seeds=args.seeds,
        scenario_names=args.scenarios,
        claims_per_cell=args.claims_per_cell,
        overwrite=args.overwrite,
    )
    print(f"Generated matched claim rows: {len(rows)}")
    for name, path in paths.items():
        print(f"{name}: {Path(path)}")
    print("===== SUMMARY =====")
    summary = rows.groupby("scenario").agg(
        traces=("claim_id", "count"),
        cash_fact_parity=("cash_fact_match", "mean"),
        renewal_parity=("renewal_effective_match", "mean"),
        recovery_case_expectation_match=("recovery_case_expectation_match", "mean"),
        reconciliation_consistency=("reconciliation_status", lambda x: (x == "consistent").mean()),
    )
    print(summary.to_string())
    print("\nRun scripts/validate_v030_matched_benchmark.py to validate the artefacts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
