"""Command-line interface."""

from __future__ import annotations

import argparse
import platform
from dataclasses import asdict
from pathlib import Path

import matplotlib
import numpy
import pandas

from . import __version__
from .config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, LAYERS, POLICIES, ModelConfig
from .experiment import paired_contrasts, run_experiment, summarise_experiment
from .reporting import write_outputs
from .sensitivity import (
    DEFAULT_RETENTION_GRID,
    run_retention_sensitivity,
    summarise_retention_sensitivity,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="expiry-lab",
        description="Run the expiry-aware tokenized receivables deployability experiment.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument("--claims", type=int, default=5_000, help="Claims per replication")
    parser.add_argument("--seeds", type=int, default=10, help="Number of paired replications")
    parser.add_argument(
        "--scenarios",
        nargs="+",
        choices=sorted(DEFAULT_SCENARIOS),
        default=sorted(DEFAULT_SCENARIOS),
        help="Scenario stress cases to run",
    )
    parser.add_argument("--seed-start", type=int, default=20261119)
    parser.add_argument("--output", type=Path, default=Path("outputs"))
    parser.add_argument(
        "--skip-retention-sensitivity",
        action="store_true",
        help="Skip the one-factor Archive Stress evidence-retention sweep",
    )
    parser.add_argument(
        "--retention-days",
        nargs="+",
        type=int,
        default=list(DEFAULT_RETENTION_GRID),
        help="Evidence-retention horizons for the P3 Archive Stress sensitivity sweep",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.claims <= 0 or args.seeds <= 0:
        raise SystemExit("--claims and --seeds must be positive")

    config = ModelConfig(n_claims=args.claims)
    seeds = range(args.seed_start, args.seed_start + args.seeds)
    seed_values = list(seeds)
    replications = run_experiment(
        config=config,
        seeds=seed_values,
        scenario_names=args.scenarios,
    )
    summary = summarise_experiment(replications)
    contrasts = paired_contrasts(replications)
    retention_replications = None
    retention_summary = None
    if not args.skip_retention_sensitivity:
        retention_replications = run_retention_sensitivity(
            config=config,
            seeds=seed_values,
            retention_days=args.retention_days,
        )
        retention_summary = summarise_retention_sensitivity(retention_replications)
    manifest = {
        "project": "Expiry-Aware Deployability Lab for Tokenized Receivables",
        "version": __version__,
        "python_version": platform.python_version(),
        "library_versions": {
            "numpy": numpy.__version__,
            "pandas": pandas.__version__,
            "matplotlib": matplotlib.__version__,
        },
        "run": {
            "n_claims_per_replication": args.claims,
            "seed_values": seed_values,
            "scenario_names": args.scenarios,
            "policies": list(POLICIES),
            "layers": list(LAYERS),
            "retention_sensitivity": {
                "enabled": not args.skip_retention_sensitivity,
                "policy": "contestable_recovery",
                "scenario": "archive_stress",
                "retention_days": (
                    []
                    if args.skip_retention_sensitivity
                    else sorted(set(args.retention_days))
                ),
            },
        },
        "model_configuration": asdict(config),
        "scenario_assumptions": {
            name: asdict(DEFAULT_SCENARIOS[name]) for name in args.scenarios
        },
        "enforcement_layer_assumptions": {
            name: asdict(DEFAULT_LAYERS[name]) for name in LAYERS
        },
        "interpretation": "All default assumptions are illustrative; see docs/ASSUMPTIONS.md.",
    }
    write_outputs(
        replications,
        summary,
        args.output,
        contrasts,
        manifest,
        retention_replications,
        retention_summary,
    )

    print(f"Completed {len(replications):,} policy/layer replications.")
    if retention_replications is not None:
        print(f"Completed {len(retention_replications):,} retention-sensitivity replications.")
    print(f"Outputs written to: {args.output.resolve()}")
    cols = [
        "scenario",
        "policy",
        "layer",
        "recovery_path_rate_unpaid_at_original_expiry",
        "late_settlement_success_rate",
        "resource_cost_per_claim_units",
    ]
    baseline = summary[summary["scenario"] == "baseline"]
    if not baseline.empty:
        print("\nBaseline summary (means across replications):")
        print(baseline[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))


if __name__ == "__main__":
    main()
