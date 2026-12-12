#!/usr/bin/env python3
"""Validate the frozen v0.2.0 benchmark artefacts using only the standard library."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

EXPECTED_SCENARIOS = {"baseline", "late_settlement", "archive_stress"}
EXPECTED_POLICIES = {
    "permanent",
    "hard_expiry",
    "renewable",
    "contestable_recovery",
}
EXPECTED_LAYERS = {"system", "contract", "wallet", "service"}
EXPECTED_SEEDS = list(range(20261119, 20261129))
EXPECTED_RETENTION_DAYS = [0, 5, 10, 15, 20, 30, 45, 60]
EXPECTED_CONTRASTS = {
    "contestable_vs_renewable",
    "contestable_vs_hard_expiry",
    "renewable_vs_hard_expiry",
    "permanent_vs_contestable",
}
EXPECTED_CONTRAST_METRICS = {
    "recovery_path_rate_unpaid_at_original_expiry",
    "late_settlement_success_rate",
    "late_settlement_block_rate",
    "resource_cost_per_claim_units",
    "combined_value_exposure_share_of_portfolio",
    "upheld_contestation_within_sla_rate_filed",
}


class ValidationError(Exception):
    """Raised when an artefact does not conform to the frozen benchmark."""


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValidationError(f"Missing JSON file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Cannot read JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValidationError(f"Expected JSON object in {path}")
    return value


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise ValidationError(f"Missing CSV file: {path}")
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except OSError as exc:
        raise ValidationError(f"Cannot read CSV file {path}: {exc}") from exc


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def validate_default_manifest(root: Path) -> None:
    manifest = read_json(root / "outputs/default/run_manifest.json")
    run = manifest.get("run", {})
    require(
        run.get("n_claims_per_replication") == 5000,
        "default claims per replication must be 5000",
    )
    require(
        run.get("seed_values") == EXPECTED_SEEDS,
        "default seed list does not match frozen profile",
    )
    require(
        set(run.get("scenario_names", [])) == EXPECTED_SCENARIOS,
        "default scenario set mismatch",
    )
    require(set(run.get("policies", [])) == EXPECTED_POLICIES, "default policy set mismatch")
    require(set(run.get("layers", [])) == EXPECTED_LAYERS, "default enforcement-layer set mismatch")
    retention = run.get("retention_sensitivity", {})
    require(retention.get("enabled") is True, "default retention sensitivity must be enabled")
    require(retention.get("policy") == "contestable_recovery", "retention sensitivity must use P3")
    require(
        retention.get("scenario") == "archive_stress",
        "retention sensitivity must use archive_stress",
    )
    require(retention.get("retention_days") == EXPECTED_RETENTION_DAYS, "retention grid mismatch")

    # Import the source configuration (stdlib-only) and compare it with the
    # assumptions recorded in the manifest, so a stale manifest cannot pass.
    source_path = str(root / "src")
    if source_path not in sys.path:
        sys.path.insert(0, source_path)
    from expiry_lab.config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, LAYERS, POLICIES, ModelConfig

    require(manifest.get("model_configuration") == asdict(ModelConfig(n_claims=5000)),
            "run manifest model configuration differs from src/expiry_lab/config.py")
    expected_scenarios = {
        name: asdict(DEFAULT_SCENARIOS[name]) for name in sorted(EXPECTED_SCENARIOS)
    }
    require(manifest.get("scenario_assumptions") == expected_scenarios,
            "run manifest scenario assumptions differ from src/expiry_lab/config.py")
    expected_layers = {name: asdict(DEFAULT_LAYERS[name]) for name in LAYERS}
    require(manifest.get("enforcement_layer_assumptions") == expected_layers,
            "run manifest enforcement assumptions differ from src/expiry_lab/config.py")
    require(set(POLICIES) == EXPECTED_POLICIES and set(LAYERS) == EXPECTED_LAYERS,
            "source policy/layer identifiers differ from the frozen benchmark")
    print("PASS default run manifest and source configuration")


def validate_main_outputs(root: Path) -> None:
    replications = read_csv(root / "outputs/default/replications.csv")
    summary = read_csv(root / "outputs/default/summary.csv")
    contrasts = read_csv(root / "outputs/default/paired_contrasts.csv")

    require(len(replications) == 480, f"expected 480 main replications, found {len(replications)}")
    main_keys = {
        (r["scenario"], r["policy"], r["layer"], int(r["seed"]))
        for r in replications
    }
    expected_main_keys = {
        (scenario, policy, layer, seed)
        for scenario in EXPECTED_SCENARIOS
        for policy in EXPECTED_POLICIES
        for layer in EXPECTED_LAYERS
        for seed in EXPECTED_SEEDS
    }
    require(
        main_keys == expected_main_keys,
        "main replication matrix is incomplete, duplicated, or has unexpected cells",
    )
    require(len(summary) == 48, f"expected 48 main summary rows, found {len(summary)}")
    summary_keys = {(r["scenario"], r["policy"], r["layer"]) for r in summary}
    expected_summary_keys = {
        (scenario, policy, layer)
        for scenario in EXPECTED_SCENARIOS
        for policy in EXPECTED_POLICIES
        for layer in EXPECTED_LAYERS
    }
    require(summary_keys == expected_summary_keys, "main summary matrix mismatch")
    require(len(contrasts) == 288, f"expected 288 paired-contrast rows, found {len(contrasts)}")
    contrast_keys = {
        (r["scenario"], r["layer"], r["contrast"], r["metric"])
        for r in contrasts
    }
    expected_contrast_keys = {
        (scenario, layer, contrast, metric)
        for scenario in EXPECTED_SCENARIOS
        for layer in EXPECTED_LAYERS
        for contrast in EXPECTED_CONTRASTS
        for metric in EXPECTED_CONTRAST_METRICS
    }
    require(contrast_keys == expected_contrast_keys, "paired-contrast matrix mismatch")
    require(
        all(int(r["n_pairs"]) == 10 for r in contrasts),
        "each paired contrast must contain 10 seed pairs",
    )

    # Late success and actual block rates partition late-payment claims.
    for row in replications:
        success = float(row["late_settlement_success_rate"])
        blocked = float(row["late_settlement_block_rate"])
        require(abs((success + blocked) - 1.0) <= 1e-9,
                "late success + block rates must equal 1 for every non-empty late-payment group")

    print("PASS main replication matrix (480 rows)")
    print("PASS main summary matrix (48 rows)")
    print("PASS paired contrasts (288 rows; 10 pairs each)")
    print("PASS late-settlement success/block partition")


def validate_retention_outputs(root: Path) -> None:
    replications = read_csv(root / "outputs/default/retention_sensitivity_replications.csv")
    summary = read_csv(root / "outputs/default/retention_sensitivity_summary.csv")
    require(
        len(replications) == 320,
        f"expected 320 retention replications, found {len(replications)}",
    )
    keys = {
        (int(r["retention_days"]), r["layer"], int(r["seed"]))
        for r in replications
    }
    expected = {
        (horizon, layer, seed)
        for horizon in EXPECTED_RETENTION_DAYS
        for layer in EXPECTED_LAYERS
        for seed in EXPECTED_SEEDS
    }
    require(
        keys == expected,
        "retention sensitivity matrix is incomplete or contains unexpected cells",
    )
    require(
        all(r["scenario"] == "archive_stress" for r in replications),
        "retention rows must be archive_stress",
    )
    require(
        all(r["policy"] == "contestable_recovery" for r in replications),
        "retention rows must use P3",
    )
    require(len(summary) == 32, f"expected 32 retention summary rows, found {len(summary)}")
    print("PASS retention sensitivity matrix (320 rows)")
    print("PASS retention sensitivity summaries (32 rows)")


def validate_smoke_outputs(root: Path) -> None:
    manifest = read_json(root / "outputs/smoke/run_manifest.json")
    run = manifest.get("run", {})
    require(run.get("n_claims_per_replication") == 1000, "smoke profile must use 1000 claims")
    require(run.get("seed_values") == [20261119, 20261120], "smoke seed list mismatch")
    require(run.get("scenario_names") == ["baseline"], "smoke profile must use baseline only")
    require(
        run.get("retention_sensitivity", {}).get("enabled") is False,
        "smoke retention sweep must be disabled",
    )
    replications = read_csv(root / "outputs/smoke/replications.csv")
    summary = read_csv(root / "outputs/smoke/summary.csv")
    require(len(replications) == 32, f"expected 32 smoke replications, found {len(replications)}")
    require(len(summary) == 16, f"expected 16 smoke summary rows, found {len(summary)}")
    print("PASS smoke profile (32 replications; 16 summaries)")


def validate_markdown_links(root: Path) -> None:
    markdown_files = [root / "README.md", *sorted((root / "docs").glob("*.md"))]
    link_pattern = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    missing: list[str] = []
    for markdown_file in markdown_files:
        content = markdown_file.read_text(encoding="utf-8")
        for raw_target in link_pattern.findall(content):
            target = raw_target.strip().split("#", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            resolved = (markdown_file.parent / target).resolve()
            if not resolved.exists():
                missing.append(f"{markdown_file.relative_to(root)} -> {raw_target}")
    require(not missing, "broken local Markdown links:\n  " + "\n  ".join(missing))
    print(f"PASS local Markdown links ({len(markdown_files)} files scanned)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Repository root (defaults to the parent of scripts/)",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        print(f"FAIL repository root does not exist: {root}", file=sys.stderr)
        return 2

    checks = (
        validate_default_manifest,
        validate_main_outputs,
        validate_retention_outputs,
        validate_smoke_outputs,
        validate_markdown_links,
    )
    try:
        for check in checks:
            check(root)
    except (ValidationError, KeyError, ValueError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    print("\nAll v0.2.0 specification checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
