"""Reproducibility manifest utilities for the v0.5.0 experiment."""

from __future__ import annotations

import copy
import hashlib
import json
import platform
import subprocess
import sys
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from .accounting import AllocationContract, contract_payer_shares
from .config import (
    DEFAULT_LAYERS,
    DEFAULT_SCENARIOS,
    LAYERS,
    POLICIES,
    ModelConfig,
)
from .experiment_v050 import DEFAULT_V050_SEEDS, V050_TREATMENTS
from .incentives import (
    IncentiveConfig,
    expected_lognormal_adjudication_delay_days,
)
from .sensitivity_v050 import DEFAULT_SPONSORSHIP_GRID

V050_BASE_COMMIT = "73b95e83656fc979c3f4854ced00c9421a8a71a5"

SOURCE_MODULES = (
    "accounting.py",
    "config.py",
    "population.py",
    "simulation.py",
    "incentives.py",
    "v050.py",
    "experiment_v050.py",
    "analysis_v050.py",
    "sensitivity_v050.py",
    "manifest_v050.py",
    "pipeline_v050.py",
    "results_v050.py",
)


def _jsonable(value: Any) -> Any:
    """Convert nested values into JSON-compatible Python primitives."""
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "item") and callable(value.item):
        return _jsonable(value.item())
    raise TypeError(f"Value is not JSON-compatible: {type(value).__name__}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_command(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def _git_metadata(root: Path) -> dict[str, Any]:
    head_result = _git_command(root, "rev-parse", "HEAD")
    branch_result = _git_command(root, "branch", "--show-current")
    status_result = _git_command(root, "status", "--porcelain", "--untracked-files=all")
    base_result = _git_command(root, "rev-parse", "--verify", f"{V050_BASE_COMMIT}^{{commit}}")

    git_available = head_result.returncode == 0
    status_lines = status_result.stdout.splitlines() if status_result.returncode == 0 else []

    return {
        "available": git_available,
        "code_commit": (head_result.stdout.strip() if git_available else None),
        "branch": (branch_result.stdout.strip() if branch_result.returncode == 0 else None),
        "working_tree_dirty": bool(status_lines),
        "dirty_paths": [line[3:] for line in status_lines],
        "specification_base_commit": V050_BASE_COMMIT,
        "base_commit_resolves": base_result.returncode == 0,
    }


def _source_hashes(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    package_dir = root / "src" / "expiry_lab"

    for filename in SOURCE_MODULES:
        path = package_dir / filename
        if path.is_file():
            relative_path = path.relative_to(root).as_posix()
            hashes[relative_path] = _sha256_file(path)

    return hashes


def _installed_versions() -> dict[str, str | None]:
    distributions = (
        "numpy",
        "pandas",
        "matplotlib",
        "pytest",
        "ruff",
    )
    result: dict[str, str | None] = {}

    for distribution in distributions:
        try:
            result[distribution] = version(distribution)
        except PackageNotFoundError:
            result[distribution] = None

    return result


def _allocation_contracts() -> dict[str, Any]:
    result: dict[str, Any] = {}

    for contract in AllocationContract:
        resource_shares, fee_shares = contract_payer_shares(contract)
        result[contract.value] = {
            "resource_payer_shares": _jsonable(resource_shares),
            "fee_payer_shares": _jsonable(fee_shares),
        }

    return result


def build_v050_run_manifest(
    config: ModelConfig | None = None,
    seeds: Iterable[int] = DEFAULT_V050_SEEDS,
    scenario_names: Iterable[str] | None = None,
    incentive_config: IncentiveConfig | None = None,
) -> dict[str, Any]:
    """Build a reproducibility manifest for a v0.5 main-factorial run."""
    selected_config = config or ModelConfig()
    selected_config.validate()

    seed_values = [int(seed) for seed in seeds]
    if not seed_values:
        raise ValueError("At least one random seed is required")
    if len(set(seed_values)) != len(seed_values):
        raise ValueError("Random seeds must be unique")

    selected_scenarios = list(DEFAULT_SCENARIOS if scenario_names is None else scenario_names)
    if not selected_scenarios:
        raise ValueError("At least one scenario is required")
    if len(set(selected_scenarios)) != len(selected_scenarios):
        raise ValueError("Scenario names must be unique")

    unknown = set(selected_scenarios).difference(DEFAULT_SCENARIOS)
    if unknown:
        raise ValueError(f"Unknown scenarios: {sorted(unknown)}")

    selected_incentives = incentive_config or IncentiveConfig()
    selected_incentives.validate()

    for scenario_name in selected_scenarios:
        DEFAULT_SCENARIOS[scenario_name].validate()

    root = Path(__file__).resolve().parents[2]

    scenario_configs = {name: asdict(DEFAULT_SCENARIOS[name]) for name in selected_scenarios}
    layer_configs = {name: asdict(DEFAULT_LAYERS[name]) for name in LAYERS}

    adjudication_delays = {}
    for name in selected_scenarios:
        scenario = DEFAULT_SCENARIOS[name]
        adjudication_delays[name] = {
            "distribution": "lognormal",
            "parameterization": "median and log-space sigma",
            "median_days": scenario.median_arbiter_delay_days,
            "lognormal_sigma": scenario.arbiter_delay_sigma,
            "expected_mean_days": (expected_lognormal_adjudication_delay_days(scenario)),
            "mean_formula": "median_days * exp(lognormal_sigma^2 / 2)",
        }

    rows_per_scenario_seed = len(POLICIES) * len(LAYERS) * len(V050_TREATMENTS)
    expected_replication_rows = len(selected_scenarios) * len(seed_values) * rows_per_scenario_seed
    expected_summary_rows = (
        len(selected_scenarios) * len(POLICIES) * len(LAYERS) * len(V050_TREATMENTS)
    )

    full_replication_rows = (
        len(DEFAULT_SCENARIOS)
        * len(DEFAULT_V050_SEEDS)
        * len(POLICIES)
        * len(LAYERS)
        * len(V050_TREATMENTS)
    )
    full_summary_rows = len(DEFAULT_SCENARIOS) * len(POLICIES) * len(LAYERS) * len(V050_TREATMENTS)

    return {
        "manifest_schema_version": "1.0",
        "experiment_id": "v0.5.0-economic-incentive-evaluation",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "run_profile": (
            "full_main_factorial"
            if (
                seed_values == list(DEFAULT_V050_SEEDS)
                and selected_scenarios == list(DEFAULT_SCENARIOS)
                and selected_config.n_claims == ModelConfig().n_claims
            )
            else "custom_or_smoke"
        ),
        "design": {
            "seeds": seed_values,
            "scenario_names": selected_scenarios,
            "policies": list(POLICIES),
            "layers": list(LAYERS),
            "treatments": list(V050_TREATMENTS),
            "claims_per_replication": selected_config.n_claims,
            "rows_per_scenario_seed": rows_per_scenario_seed,
            "expected_replication_rows": expected_replication_rows,
            "expected_summary_rows": expected_summary_rows,
            "common_random_numbers": {
                "population_generation": ("One population per scenario/seed pair."),
                "reuse": (
                    "The same population is reused across every policy, "
                    "layer, and allocation treatment."
                ),
            },
            "full_specification_target": {
                "replication_rows": full_replication_rows,
                "summary_rows": full_summary_rows,
                "paired_contrast_rows": 768,
                "recovery_sponsorship_sensitivity_replication_rows": 1800,
                "recovery_sponsorship_sensitivity_summary_rows": 60,
            },
        },
        "model_config": asdict(selected_config),
        "scenario_configs": scenario_configs,
        "layer_configs": layer_configs,
        "incentive_config": asdict(selected_incentives),
        "incentive_model": {
            "name": "logistic_decision_proxy",
            "issuer_renewal_probability": (
                "logistic(net_expected_benefit / renewal_decision_temperature)"
            ),
            "holder_contestation_probability": (
                "logistic(net_expected_benefit / dispute_decision_temperature)"
            ),
            "renewal_eligibility": ("unpaid_at_renewal_request AND renewal_enabled"),
            "contestation_eligibility": (
                "unpaid_at_relevant_expiry AND contestation_enabled AND filing_delay_within_window"
            ),
            "zero_denominator_rate": None,
            "wait_disutility_is_ex_post_resource_cost": False,
        },
        "recovery_sponsorship_sensitivity": {
            "policy": "contestable_recovery",
            "issuer_sponsorship_grid": list(DEFAULT_SPONSORSHIP_GRID),
            "scenarios": selected_scenarios,
            "layers": list(LAYERS),
            "seeds": seed_values,
            "protocol_and_storage_payer": "issuer",
            "renewal_fee_payer": "issuer",
            "dispute_fee_issuer_share": "theta",
            "retrieval_resource_issuer_share": "theta",
            "adjudication_resource_issuer_share": "theta",
            "holder_payment_delay_burden_share": 1.0,
            "expected_replication_rows": (
                len(DEFAULT_SPONSORSHIP_GRID)
                * len(selected_scenarios)
                * len(LAYERS)
                * len(seed_values)
            ),
            "expected_summary_rows": (
                len(DEFAULT_SPONSORSHIP_GRID) * len(selected_scenarios) * len(LAYERS)
            ),
        },
        "adjudication_delay": adjudication_delays,
        "accounting": {
            "allocation_contracts": _allocation_contracts(),
            "units": "illustrative relative synthetic units",
            "resource_consumption_and_fee_transfers_are_separate": True,
            "payment_delay_and_value_exposure_are_separate": True,
        },
        "reproducibility": {
            "git": _git_metadata(root),
            "source_files_sha256": _source_hashes(root),
            "python_version": sys.version,
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "package_versions": _installed_versions(),
        },
        "outputs": {
            "hash_algorithm": "sha256",
            "sha256": {},
            "manifest_file_excluded_from_hashes": True,
        },
    }


def write_v050_run_manifest(
    manifest: Mapping[str, Any],
    output_dir: Path,
) -> Path:
    """Hash output artifacts and write run_manifest.json.

    All regular files beneath output_dir are hashed except the manifest itself.
    Call this after writing the CSV, figures, and report.
    """
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    hashes: dict[str, str] = {}
    for path in sorted(destination.rglob("*")):
        if not path.is_file():
            continue

        relative_path = path.relative_to(destination).as_posix()
        if relative_path == "run_manifest.json":
            continue

        hashes[relative_path] = _sha256_file(path)

    payload = copy.deepcopy(dict(manifest))
    outputs = payload.setdefault("outputs", {})
    outputs["hash_algorithm"] = "sha256"
    outputs["sha256"] = hashes
    outputs["manifest_file_excluded_from_hashes"] = True

    manifest_path = destination / "run_manifest.json"
    temporary_path = destination / ".run_manifest.json.tmp"
    temporary_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(manifest_path)

    return manifest_path


__all__ = [
    "V050_BASE_COMMIT",
    "build_v050_run_manifest",
    "write_v050_run_manifest",
]
