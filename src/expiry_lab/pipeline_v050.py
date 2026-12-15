"""Validated, reproducible output pipeline for the v0.5.0 benchmark."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from .analysis_v050 import (
    PRIMARY_CONTRAST_METRICS,
    PRIMARY_CONTRASTS,
    build_v050_paired_contrasts,
    summarise_v050_experiment,
)
from .config import DEFAULT_SCENARIOS, LAYERS, POLICIES, ModelConfig
from .experiment_v050 import (
    DEFAULT_V050_SEEDS,
    LEGACY_COST_BURDEN_FIELDS,
    V050_TREATMENTS,
    run_v050_experiment,
)
from .incentives import IncentiveConfig
from .manifest_v050 import build_v050_run_manifest, write_v050_run_manifest
from .results_v050 import (
    finalise_existing_v050_results,
    write_v050_results_artifacts,
)
from .sensitivity_v050 import (
    DEFAULT_SPONSORSHIP_GRID,
    run_v050_sponsorship_sensitivity,
    summarise_v050_sponsorship_sensitivity,
)

DEFAULT_OUTPUT_DIR = Path("outputs/v0.5.0-economic-incentive-evaluation")
SMOKE_OUTPUT_DIR = Path("outputs/v0.5.0-economic-incentive-evaluation-smoke")

MAIN_GROUP_COLUMNS = ("allocation_treatment", "scenario", "policy", "layer")
SENSITIVITY_GROUP_COLUMNS = ("theta", "scenario", "policy", "layer")

ZERO_DENOMINATOR_RATE_PAIRS = (
    ("v050_renewal_request_rate_eligible", "v050_renewal_request_denominator"),
    ("v050_contestation_filing_rate_eligible", "v050_contestation_filing_denominator"),
    ("v050_evidence_retrieval_rate_filed", "v050_evidence_retrieval_denominator"),
    ("v050_dispute_upheld_rate_filed", "v050_dispute_upheld_denominator"),
    (
        "v050_recovery_path_rate_unpaid_at_original_expiry",
        "v050_recovery_path_denominator",
    ),
)

BALANCE_COLUMNS = (
    "v050_resource_allocation_balance_error_units",
    "v050_fee_transfer_balance_error_units",
)

PRIMARY_METRIC_LABELS = {
    "v050_renewal_request_rate_eligible": "Renewal request rate among eligible claims",
    "v050_contestation_filing_rate_eligible": "Contestation filing rate among eligible claims",
    "v050_evidence_retrieval_rate_filed": "Evidence retrieval rate among filed disputes",
    "v050_dispute_upheld_rate_filed": "Disputes upheld among filed disputes",
    "v050_recovery_path_rate_unpaid_at_original_expiry": (
        "Recovery-path availability among claims unpaid at original expiry"
    ),
    "v050_operating_resource_cost_per_claim_units": "Operating resource cost per claim",
    "v050_issuer_total_allocated_burden_units": "Issuer allocated burden",
    "v050_holder_total_allocated_burden_including_delay_units": (
        "Holder allocated burden including realised payment delay"
    ),
}


def _assert_unique(frame: pd.DataFrame, columns: Iterable[str], label: str) -> None:
    selected = list(columns)
    missing = set(selected).difference(frame.columns)
    if missing:
        raise ValueError(f"{label} is missing key columns: {sorted(missing)}")
    if frame.duplicated(selected).any():
        raise ValueError(f"{label} contains duplicate keys: {selected}")


def _key_set(frame: pd.DataFrame, columns: Iterable[str]) -> set[tuple[Any, ...]]:
    selected = list(columns)
    return set(frame[selected].itertuples(index=False, name=None))


def _assert_cell_coverage(
    frame: pd.DataFrame,
    columns: Iterable[str],
    expected: set[tuple[Any, ...]],
    label: str,
) -> None:
    actual = _key_set(frame, columns)
    missing = expected.difference(actual)
    unexpected = actual.difference(expected)
    if missing or unexpected:
        raise ValueError(
            f"{label} cell coverage mismatch: {len(missing)} missing, {len(unexpected)} unexpected"
        )


def _assert_claim_count(frame: pd.DataFrame, expected_claims: int, label: str) -> None:
    if "n_claims" not in frame:
        raise ValueError(f"{label} is missing n_claims")
    values = pd.to_numeric(frame["n_claims"], errors="coerce")
    if values.isna().any() or not (values == expected_claims).all():
        raise ValueError(f"{label} contains an unexpected claim count")


def _assert_legacy_prefixes(frame: pd.DataFrame, label: str) -> None:
    for field in LEGACY_COST_BURDEN_FIELDS:
        prefixed = f"legacy_{field}"
        if prefixed not in frame.columns:
            raise ValueError(f"{label} is missing legacy field {prefixed}")
        if field in frame.columns:
            raise ValueError(f"{label} contains unprefixed legacy field {field}")


def _assert_zero_denominator_rates(frame: pd.DataFrame, label: str) -> int:
    checked_rows = 0
    for rate_column, denominator_column in ZERO_DENOMINATOR_RATE_PAIRS:
        if rate_column not in frame or denominator_column not in frame:
            raise ValueError(f"{label} is missing {rate_column} or {denominator_column}")

        denominator = pd.to_numeric(frame[denominator_column], errors="coerce")
        rate = pd.to_numeric(frame[rate_column], errors="coerce")

        if denominator.isna().any():
            raise ValueError(f"{label} has missing values in {denominator_column}")

        zero_denominator = denominator == 0
        if (zero_denominator & rate.notna()).any():
            raise ValueError(
                f"{label}: {rate_column} must be null when {denominator_column} is zero"
            )
        checked_rows += int(zero_denominator.sum())

    return checked_rows


def _assert_path_cost_denominator(frame: pd.DataFrame, label: str) -> int:
    count_column = "v050_n_recovery_paths_opened"
    cost_column = "v050_operating_resource_cost_per_opened_recovery_path_units"

    if count_column not in frame or cost_column not in frame:
        raise ValueError(f"{label} is missing recovery-path count or cost")

    opened = pd.to_numeric(frame[count_column], errors="coerce")
    cost = pd.to_numeric(frame[cost_column], errors="coerce")

    if opened.isna().any():
        raise ValueError(f"{label} has missing recovery-path counts")

    zero = opened == 0
    if (zero & cost.notna()).any():
        raise ValueError(
            f"{label}: cost per opened recovery path must be null when no path is opened"
        )

    return int(zero.sum())


def _assert_accounting_balances(frame: pd.DataFrame, label: str) -> dict[str, float]:
    result: dict[str, float] = {}

    for column in BALANCE_COLUMNS:
        if column not in frame:
            raise ValueError(f"{label} is missing accounting balance field {column}")

        values = pd.to_numeric(frame[column], errors="coerce")
        if values.isna().any():
            raise ValueError(f"{label} has missing values in {column}")

        finite_values = [float(value) for value in values]
        if not all(math.isfinite(value) for value in finite_values):
            raise ValueError(f"{label} has non-finite values in {column}")

        maximum_error = max((abs(value) for value in finite_values), default=0.0)
        if maximum_error > 1e-8:
            raise ValueError(f"{label} failed {column} balance: max absolute error {maximum_error}")
        result[column] = maximum_error

    return result


def _validate_frames(
    replications: pd.DataFrame,
    summary: pd.DataFrame,
    contrasts: pd.DataFrame,
    sensitivity_replications: pd.DataFrame,
    sensitivity_summary: pd.DataFrame,
    config: ModelConfig,
    seeds: tuple[int, ...],
    scenarios: tuple[str, ...],
) -> dict[str, Any]:
    """Validate design dimensions, key coverage, and accounting invariants."""

    treatments = tuple(V050_TREATMENTS)
    policies = tuple(POLICIES)
    layers = tuple(LAYERS)
    theta_values = tuple(DEFAULT_SPONSORSHIP_GRID)

    expected_main_rows = len(seeds) * len(scenarios) * len(policies) * len(layers) * len(treatments)
    expected_main_summary = len(scenarios) * len(policies) * len(layers) * len(treatments)
    expected_contrasts = (
        len(scenarios)
        * len(policies)
        * len(layers)
        * len(PRIMARY_CONTRASTS)
        * len(PRIMARY_CONTRAST_METRICS)
    )
    expected_sensitivity_rows = len(theta_values) * len(scenarios) * len(layers) * len(seeds)
    expected_sensitivity_summary = len(theta_values) * len(scenarios) * len(layers)

    expected_counts = {
        "main_replications": expected_main_rows,
        "main_summary": expected_main_summary,
        "paired_contrasts": expected_contrasts,
        "sensitivity_replications": expected_sensitivity_rows,
        "sensitivity_summary": expected_sensitivity_summary,
    }
    actual_counts = {
        "main_replications": len(replications),
        "main_summary": len(summary),
        "paired_contrasts": len(contrasts),
        "sensitivity_replications": len(sensitivity_replications),
        "sensitivity_summary": len(sensitivity_summary),
    }

    if actual_counts != expected_counts:
        raise ValueError(
            f"Output dimensions differ from design: expected {expected_counts}, "
            f"received {actual_counts}"
        )

    _assert_unique(
        replications,
        (*MAIN_GROUP_COLUMNS, "seed"),
        "Main replications",
    )
    _assert_unique(summary, MAIN_GROUP_COLUMNS, "Main summary")
    _assert_unique(
        contrasts,
        ("scenario", "policy", "layer", "contrast", "metric"),
        "Paired contrasts",
    )
    _assert_unique(
        sensitivity_replications,
        (*SENSITIVITY_GROUP_COLUMNS, "seed"),
        "Sensitivity replications",
    )
    _assert_unique(
        sensitivity_summary,
        SENSITIVITY_GROUP_COLUMNS,
        "Sensitivity summary",
    )

    expected_main_keys = {
        (treatment, scenario, policy, layer)
        for treatment in treatments
        for scenario in scenarios
        for policy in policies
        for layer in layers
    }
    _assert_cell_coverage(
        summary,
        MAIN_GROUP_COLUMNS,
        expected_main_keys,
        "Main summary",
    )

    expected_contrast_keys = {
        (scenario, policy, layer, contrast[0], metric)
        for scenario in scenarios
        for policy in policies
        for layer in layers
        for contrast in PRIMARY_CONTRASTS
        for metric in PRIMARY_CONTRAST_METRICS
    }
    _assert_cell_coverage(
        contrasts,
        ("scenario", "policy", "layer", "contrast", "metric"),
        expected_contrast_keys,
        "Paired contrasts",
    )

    expected_sensitivity_keys = {
        (theta, scenario, "contestable_recovery", layer)
        for theta in theta_values
        for scenario in scenarios
        for layer in layers
    }
    _assert_cell_coverage(
        sensitivity_summary,
        SENSITIVITY_GROUP_COLUMNS,
        expected_sensitivity_keys,
        "Sensitivity summary",
    )

    _assert_claim_count(replications, config.n_claims, "Main replications")
    _assert_claim_count(
        sensitivity_replications,
        config.n_claims,
        "Sensitivity replications",
    )

    if not (summary["n_replications"] == len(seeds)).all():
        raise ValueError("Main summary has an unexpected replication count")
    if not (sensitivity_summary["n_replications"] == len(seeds)).all():
        raise ValueError("Sensitivity summary has an unexpected replication count")

    for metric in PRIMARY_CONTRAST_METRICS:
        for suffix in (
            "_n_valid",
            "_mean",
            "_sd",
            "_mcse",
            "_mc_interval_95_lower",
            "_mc_interval_95_upper",
        ):
            if f"{metric}{suffix}" not in summary.columns:
                raise ValueError(f"Main summary is missing {metric}{suffix}")

    if set(contrasts["metric"]) != set(PRIMARY_CONTRAST_METRICS):
        raise ValueError("Paired contrasts do not contain the eight specified metrics")
    if set(contrasts["contrast"]) != {item[0] for item in PRIMARY_CONTRASTS}:
        raise ValueError("Paired contrasts do not contain the two specified contrasts")

    _assert_legacy_prefixes(replications, "Main replications")
    _assert_legacy_prefixes(sensitivity_replications, "Sensitivity replications")

    contract_rows = replications[
        replications["allocation_treatment"].isin(("M1", "M2", "M3"))
    ].copy()
    if contract_rows.empty:
        raise ValueError("Main factorial contains no M1/M2/M3 rows")

    main_zero_denominator_rows = _assert_zero_denominator_rates(
        contract_rows,
        "Main v0.5 treatment rows",
    )
    sensitivity_zero_denominator_rows = _assert_zero_denominator_rates(
        sensitivity_replications,
        "Sponsorship sensitivity",
    )

    main_zero_path_rows = _assert_path_cost_denominator(
        contract_rows,
        "Main v0.5 treatment rows",
    )
    sensitivity_zero_path_rows = _assert_path_cost_denominator(
        sensitivity_replications,
        "Sponsorship sensitivity",
    )

    main_balances = _assert_accounting_balances(
        contract_rows,
        "Main v0.5 treatment rows",
    )
    sensitivity_balances = _assert_accounting_balances(
        sensitivity_replications,
        "Sponsorship sensitivity",
    )

    return {
        "status": "PASS",
        "expected_counts": expected_counts,
        "actual_counts": actual_counts,
        "claims_per_replication": config.n_claims,
        "seeds": list(seeds),
        "scenarios": list(scenarios),
        "theta_grid": list(theta_values),
        "main_zero_denominator_rate_rows_checked": main_zero_denominator_rows,
        "sensitivity_zero_denominator_rate_rows_checked": (sensitivity_zero_denominator_rows),
        "main_zero_opened_path_rows_checked": main_zero_path_rows,
        "sensitivity_zero_opened_path_rows_checked": sensitivity_zero_path_rows,
        "main_max_absolute_balance_errors": main_balances,
        "sensitivity_max_absolute_balance_errors": sensitivity_balances,
        "paired_contrast_interval_method": (
            sorted(set(contrasts["interval_method"].dropna().astype(str)))
        ),
        "interpretation": (
            "All confidence-style intervals are Monte Carlo uncertainty summaries, "
            "not real-world statistical inference."
        ),
    }


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    frame.to_csv(
        path,
        index=False,
        na_rep="NA",
        float_format="%.12g",
        encoding="utf-8",
    )


def _as_finite_float(value: Any) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return math.nan
    return result if math.isfinite(result) else math.nan


def _write_plots(
    summary: pd.DataFrame,
    sensitivity_summary: pd.DataFrame,
    scenarios: tuple[str, ...],
    output_dir: Path,
    claims_per_replication: int,
) -> list[str]:
    """Write stratified P3 plots without pooling scenarios or layers."""

    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    layers = tuple(LAYERS)
    treatments = ("M1", "M2", "M3")
    written: list[str] = []

    # Main factorial: P3 payer burdens, separated by scenario and layer.
    p3 = summary[
        (summary["policy"] == "contestable_recovery")
        & summary["allocation_treatment"].isin(treatments)
    ]

    fig, axes = plt.subplots(
        len(scenarios),
        len(layers),
        figsize=(17, max(4.0, 3.5 * len(scenarios))),
        squeeze=False,
    )

    for row_index, scenario in enumerate(scenarios):
        for column_index, layer in enumerate(layers):
            axis = axes[row_index, column_index]
            cell = p3[(p3["scenario"] == scenario) & (p3["layer"] == layer)]

            issuer_values: list[float] = []
            holder_values: list[float] = []

            for treatment in treatments:
                selected = cell[cell["allocation_treatment"] == treatment]
                if len(selected) != 1:
                    raise ValueError(
                        f"Plot requires one P3 summary for {scenario}/{layer}/{treatment}"
                    )
                record = selected.iloc[0]
                issuer_values.append(
                    _as_finite_float(record["v050_issuer_total_allocated_burden_units_mean"])
                    / claims_per_replication
                )
                holder_values.append(
                    _as_finite_float(
                        record["v050_holder_total_allocated_burden_including_delay_units_mean"]
                    )
                    / claims_per_replication
                )

            positions = list(range(len(treatments)))
            width = 0.36
            axis.bar(
                [value - width / 2 for value in positions],
                issuer_values,
                width,
                label="Issuer",
            )
            axis.bar(
                [value + width / 2 for value in positions],
                holder_values,
                width,
                label="Holder, including delay",
            )
            axis.set_xticks(positions, treatments)
            axis.set_title(f"{scenario} / {layer}")
            axis.set_ylabel("Allocated burden (units / claim)")
            axis.grid(axis="y", alpha=0.25)

    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2)
    fig.suptitle("P3 payer-burden incidence by treatment, scenario, and layer")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    main_plot = figure_dir / "main_p3_payer_burdens_by_treatment.png"
    fig.savefig(main_plot, dpi=170, bbox_inches="tight")
    plt.close(fig)
    written.append(main_plot.relative_to(output_dir).as_posix())

    def write_sensitivity_plot(
        filename: str,
        title: str,
        y_label: str,
        series: tuple[tuple[str, str, bool], ...],
    ) -> None:
        fig, axes = plt.subplots(
            len(scenarios),
            len(layers),
            figsize=(17, max(4.0, 3.5 * len(scenarios))),
            squeeze=False,
        )

        for row_index, scenario in enumerate(scenarios):
            for column_index, layer in enumerate(layers):
                axis = axes[row_index, column_index]
                cell = sensitivity_summary[
                    (sensitivity_summary["scenario"] == scenario)
                    & (sensitivity_summary["layer"] == layer)
                ].sort_values("theta")

                for metric, label, per_claim in series:
                    column = f"{metric}_mean"
                    if column not in cell:
                        raise ValueError(f"Sensitivity plot is missing {column}")

                    y_values = [
                        _as_finite_float(value) / claims_per_replication
                        if per_claim
                        else _as_finite_float(value)
                        for value in cell[column]
                    ]
                    axis.plot(
                        cell["theta"].astype(float).tolist(),
                        y_values,
                        marker="o",
                        label=label,
                    )

                axis.set_title(f"{scenario} / {layer}")
                axis.set_xlabel("Issuer sponsorship share (theta)")
                axis.set_ylabel(y_label)
                axis.grid(alpha=0.25)

        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", ncol=max(1, len(series)))
        fig.suptitle(title)
        fig.tight_layout(rect=(0, 0, 1, 0.94))
        destination = figure_dir / filename
        fig.savefig(destination, dpi=170, bbox_inches="tight")
        plt.close(fig)
        written.append(destination.relative_to(output_dir).as_posix())

    write_sensitivity_plot(
        "sensitivity_p3_payer_burdens_by_theta.png",
        "P3 payer burdens across issuer sponsorship shares",
        "Allocated burden (units / claim)",
        (
            ("v050_issuer_total_allocated_burden_units", "Issuer burden", True),
            (
                "v050_holder_total_allocated_burden_including_delay_units",
                "Holder burden, including delay",
                True,
            ),
        ),
    )
    write_sensitivity_plot(
        "sensitivity_p3_contestation_filing_rate_by_theta.png",
        "P3 holder contestation filing response across theta",
        "Filing rate among eligible claims",
        (("v050_contestation_filing_rate_eligible", "Filing rate", False),),
    )
    write_sensitivity_plot(
        "sensitivity_p3_recovery_path_rate_by_theta.png",
        "P3 recovery-path availability across theta",
        "Recovery-path rate among claims unpaid at original expiry",
        (
            (
                "v050_recovery_path_rate_unpaid_at_original_expiry",
                "Recovery-path availability",
                False,
            ),
        ),
    )

    return written


def _format_range(values: pd.Series) -> str:
    clean = pd.to_numeric(values, errors="coerce").dropna()
    if clean.empty:
        return "NA"
    return f"{clean.min():.6g} to {clean.max():.6g}"


def _write_report(
    path: Path,
    replications: pd.DataFrame,
    summary: pd.DataFrame,
    contrasts: pd.DataFrame,
    sensitivity_replications: pd.DataFrame,
    sensitivity_summary: pd.DataFrame,
    validation: dict[str, Any],
    config: ModelConfig,
    seeds: tuple[int, ...],
    scenarios: tuple[str, ...],
    figure_paths: list[str],
) -> None:
    full_profile = (
        list(seeds) == list(DEFAULT_V050_SEEDS)
        and list(scenarios) == list(DEFAULT_SCENARIOS)
        and config.n_claims == ModelConfig().n_claims
    )
    profile = "full_main_factorial" if full_profile else "custom_or_smoke"

    contractual_summary = summary[summary["allocation_treatment"].isin(("M1", "M2", "M3"))]

    metric_rows = []
    for metric in PRIMARY_CONTRAST_METRICS:
        column = f"{metric}_mean"
        metric_rows.append(
            f"| `{metric}` | {PRIMARY_METRIC_LABELS[metric]} | "
            f"{_format_range(contractual_summary[column])} |"
        )

    expected = validation["expected_counts"]
    actual = validation["actual_counts"]

    report = f"""# v0.5.0 — Economic Incentive Evaluation

## Run profile and design

- Run profile: `{profile}`
- Claims per replication: **{config.n_claims:,}**
- Seeds: **{len(seeds)}**
- Scenarios: {", ".join(f"`{item}`" for item in scenarios)}
- Policies: {", ".join(f"`{item}`" for item in POLICIES)}
- Enforcement layers: {", ".join(f"`{item}`" for item in LAYERS)}
- Main treatments: `legacy_v04_reference`, `M1`, `M2`, `M3`
- Sensitivity policy: `contestable_recovery`
- Issuer sponsorship grid: {", ".join(str(item) for item in DEFAULT_SPONSORSHIP_GRID)}

M1 is activity-attributed, M2 is issuer-sponsored, and M3 uses equal sharing under
the specified v0.5 payer matrices. The legacy v0.4 reference is a descriptive bridge;
its historical decision path and historical outputs are not rewritten.

## Output dimensions

| Artifact | Expected rows | Actual rows |
|---|---:|---:|
| Main replications | {expected["main_replications"]} | {actual["main_replications"]} |
| Main summary | {expected["main_summary"]} | {actual["main_summary"]} |
| Paired contrasts | {expected["paired_contrasts"]} | {actual["paired_contrasts"]} |
| Sponsorship sensitivity replications | {expected["sensitivity_replications"]} | {actual["sensitivity_replications"]} |
| Sponsorship sensitivity summary | {expected["sensitivity_summary"]} | {actual["sensitivity_summary"]} |

## Primary metric coverage

The following ranges are the minimum and maximum of **cell-level means** across
the M1/M2/M3 scenario-policy-layer cells. They are descriptive ranges, not pooled
estimates and not a ranking.

| Metric | Interpretation | Cell-mean range |
|---|---|---:|
{chr(10).join(metric_rows)}

The complete stratified values, Monte Carlo standard errors, and intervals are in
`main_summary.csv`. Paired M2−M1 and M3−M1 contrasts for the eight pre-specified
metrics are in `main_paired_contrasts.csv`.

## Sponsorship sensitivity

The P3-only sponsorship sweep varies theta over the specified grid. Theta is the
issuer-paid share of dispute fees, evidence retrieval resources, and adjudication
resources. Protocol and storage resources and the renewal fee remain issuer-paid.
Payment-delay burden remains assigned to the holder. The residual share of the
theta-allocated recovery costs is borne by the holder.

All sensitivity outputs remain stratified by scenario and enforcement layer.
The sensitivity summary includes means, sample SDs, MCSEs, and Monte Carlo
intervals. No scenario or layer is collapsed into a single score.

## Accounting and interpretation

- Operating resource consumption and fee transfers are separate ledgers.
- Issuer and holder allocated burdens are shown separately.
- Realised payment-delay burden is kept separate from operating resources and
  fee transfers.
- Expected adjudication-wait disutility is a decision input; it is not added to
  the ex-post resource-cost ledger.
- Value exposure is reported separately from resource cost and fee transfers.
- `recovery_path_rate_unpaid_at_original_expiry` measures modelled path
  availability, not actual debt recovery.
- `operating_resource_cost_per_opened_recovery_path_units` is null when no path
  is opened; it is not cost per actual recovery.
- Legacy cost and burden fields are prefixed with `legacy_`.
- Cost values are illustrative relative synthetic units, not currency amounts.

## Monte Carlo uncertainty

The reported MCSE is the sample standard deviation across seed replications
divided by the square root of the number of valid replications. The 95% Monte
Carlo intervals use the normal approximation, mean ± 1.96 × MCSE. These describe
simulation uncertainty conditional on the specified synthetic model and
scenarios; they are not real-world confidence intervals.

## Validation

- Validation status: **{validation["status"]}**
- Maximum absolute resource-allocation balance error:
  `{validation["main_max_absolute_balance_errors"]["v050_resource_allocation_balance_error_units"]:.6g}`
  (main) and
  `{validation["sensitivity_max_absolute_balance_errors"]["v050_resource_allocation_balance_error_units"]:.6g}`
  (sensitivity).
- Maximum absolute fee-transfer balance error:
  `{validation["main_max_absolute_balance_errors"]["v050_fee_transfer_balance_error_units"]:.6g}`
  (main) and
  `{validation["sensitivity_max_absolute_balance_errors"]["v050_fee_transfer_balance_error_units"]:.6g}`
  (sensitivity).
- Zero-denominator rate and zero-opened-path checks passed.
- All expected design cells and paired-contrast keys were present.

## Figures

{chr(10).join(f"- `{item}`" for item in figure_paths)}

The main payer-burden plot shows the P3 policy slice for M1/M2/M3. The sensitivity
plots show the P3 theta sweep. The CSV files retain the full factorial across
all policies and layers.

## Limitations

This is a synthetic scenario benchmark using logistic decision proxies. It does
not estimate mechanism adoption, Nash bargaining, equilibrium selection,
incentive compatibility, or causal effects in an observed population. No weighted cross-policy score or single aggregate winner is declared.

## Machine-readable artifacts

- `validation_summary.json`
- `run_manifest.json` — source fingerprints, configuration, environment, Git
  metadata, and SHA-256 hashes for all output artifacts other than the manifest
  itself.
"""
    path.write_text(report, encoding="utf-8")


def _remap_staging_git_paths(
    manifest: dict[str, Any],
    staging_dir: Path,
    target_dir: Path,
) -> None:
    """Keep the manifest's Git dirty paths accurate after atomic directory rename."""

    root = Path(__file__).resolve().parents[2]
    try:
        staging_relative = staging_dir.resolve().relative_to(root).as_posix()
        target_relative = target_dir.resolve().relative_to(root).as_posix()
    except ValueError:
        return

    git_metadata = manifest.get("reproducibility", {}).get("git", {})
    dirty_paths = git_metadata.get("dirty_paths")
    if not isinstance(dirty_paths, list):
        return

    prefix = f"{staging_relative}/"
    remapped = []
    for item in dirty_paths:
        if item == staging_relative:
            remapped.append(target_relative)
        elif isinstance(item, str) and item.startswith(prefix):
            remapped.append(target_relative + item[len(staging_relative) :])
        else:
            remapped.append(item)

    git_metadata["dirty_paths"] = remapped


def _verify_manifest_hashes(output_dir: Path) -> None:
    manifest_path = output_dir / "run_manifest.json"
    if not manifest_path.is_file():
        raise ValueError("run_manifest.json was not written")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_hashes = manifest.get("outputs", {}).get("sha256", {})

    actual_files = {
        item.relative_to(output_dir).as_posix()
        for item in output_dir.rglob("*")
        if item.is_file() and item.name != "run_manifest.json"
    }

    if set(expected_hashes) != actual_files:
        raise ValueError("Manifest file inventory does not match output directory")

    for relative_path, expected_hash in expected_hashes.items():
        file_path = output_dir / relative_path
        actual_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError(f"Manifest SHA-256 mismatch for {relative_path}")


def run_v050_pipeline(
    config: ModelConfig | None = None,
    seeds: Iterable[int] = DEFAULT_V050_SEEDS,
    scenario_names: Iterable[str] | None = None,
    incentive_config: IncentiveConfig | None = None,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    """Run, validate, and publish the v0.5 outputs without overwriting a run."""

    selected_config = config or ModelConfig()
    selected_config.validate()
    seed_values = tuple(seeds)
    scenario_values = tuple(DEFAULT_SCENARIOS if scenario_names is None else scenario_names)

    target_dir = Path(output_dir).expanduser()
    if target_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing v0.5 output directory: {target_dir}")

    target_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_dir = Path(
        tempfile.mkdtemp(
            prefix=f".{target_dir.name}.staging-",
            dir=target_dir.parent,
        )
    )
    staging_dir = staging_dir.resolve()
    target_dir = target_dir.resolve()
    published = False

    try:
        # Main factorial: one common population per scenario/seed across treatments.
        replications = run_v050_experiment(
            config=selected_config,
            seeds=seed_values,
            scenario_names=scenario_values,
            incentive_config=incentive_config,
        )
        summary = summarise_v050_experiment(replications)
        contrasts = build_v050_paired_contrasts(replications)

        # P3-only recovery sponsorship sensitivity.
        sensitivity_replications = run_v050_sponsorship_sensitivity(
            config=selected_config,
            seeds=seed_values,
            scenario_names=scenario_values,
            incentive_config=incentive_config,
        )
        sensitivity_summary = summarise_v050_sponsorship_sensitivity(sensitivity_replications)

        validation = _validate_frames(
            replications=replications,
            summary=summary,
            contrasts=contrasts,
            sensitivity_replications=sensitivity_replications,
            sensitivity_summary=sensitivity_summary,
            config=selected_config,
            seeds=seed_values,
            scenarios=scenario_values,
        )

        # Write data artifacts first.
        _write_csv(replications, staging_dir / "main_replications.csv")
        _write_csv(summary, staging_dir / "main_summary.csv")
        _write_csv(contrasts, staging_dir / "main_paired_contrasts.csv")
        _write_csv(
            sensitivity_replications,
            staging_dir / "sponsorship_sensitivity_replications.csv",
        )
        _write_csv(
            sensitivity_summary,
            staging_dir / "sponsorship_sensitivity_summary.csv",
        )

        (staging_dir / "validation_summary.json").write_text(
            json.dumps(validation, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        figure_paths = _write_plots(
            summary=summary,
            sensitivity_summary=sensitivity_summary,
            scenarios=scenario_values,
            output_dir=staging_dir,
            claims_per_replication=selected_config.n_claims,
        )

        _write_report(
            path=staging_dir / "report.md",
            replications=replications,
            summary=summary,
            contrasts=contrasts,
            sensitivity_replications=sensitivity_replications,
            sensitivity_summary=sensitivity_summary,
            validation=validation,
            config=selected_config,
            seeds=seed_values,
            scenarios=scenario_values,
            figure_paths=figure_paths,
        )

        results_artifacts = write_v050_results_artifacts(staging_dir)

        # Build manifest last so its hashes cover every CSV, JSON, figure, and report.
        manifest = build_v050_run_manifest(
            config=selected_config,
            seeds=seed_values,
            scenario_names=scenario_values,
            incentive_config=incentive_config,
        )
        _remap_staging_git_paths(manifest, staging_dir, target_dir)
        write_v050_run_manifest(manifest, staging_dir)
        _verify_manifest_hashes(staging_dir)

        if target_dir.exists():
            raise FileExistsError(
                f"Output directory appeared during run; refusing to overwrite: {target_dir}"
            )

        staging_dir.replace(target_dir)
        published = True
        _verify_manifest_hashes(target_dir)

        return {
            "status": "PASS",
            "output_dir": str(target_dir),
            "manifest_path": str(target_dir / "run_manifest.json"),
            "dimensions": validation["actual_counts"],
            "claims_per_replication": selected_config.n_claims,
            "seeds": list(seed_values),
            "scenarios": list(scenario_values),
            "figures": figure_paths,
            "results_artifacts": results_artifacts["result_files"],
            "manifest_hashes_verified": True,
        }

    except Exception as exc:
        preserved_path = target_dir if published else staging_dir
        raise RuntimeError(
            f"v0.5 pipeline failed; inspect preserved artifacts at {preserved_path}. Cause: {exc}"
        ) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the validated v0.5.0 economic benchmark pipeline."
    )
    parser.add_argument(
        "--profile",
        choices=("smoke", "full"),
        required=False,
        help="Use a small integration run or the pre-specified full benchmark.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory. Existing run directories are never overwritten.",
    )
    parser.add_argument(
        "--finalize-existing",
        action="store_true",
        help="Add result interpretation artifacts and refresh hashes without rerunning simulations.",
    )
    args = parser.parse_args(argv)

    if args.finalize_existing:
        if args.profile is not None:
            parser.error("--finalize-existing cannot be combined with --profile")
        if args.output_dir is None:
            parser.error("--finalize-existing requires --output-dir")
        try:
            result = finalise_existing_v050_results(args.output_dir)
        except Exception as exc:  # noqa: BLE001 - CLI failure boundary
            parser.exit(status=1, message=f"FINALISATION_FAILED: {exc}\\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    if args.profile is None:
        parser.error("Choose --profile smoke/full or use --finalize-existing")

    if args.profile == "smoke":
        config = ModelConfig(n_claims=250)
        seeds = (20261201, 20261202)
        default_output = SMOKE_OUTPUT_DIR
    else:
        config = ModelConfig()
        seeds = DEFAULT_V050_SEEDS
        default_output = DEFAULT_OUTPUT_DIR

    output_dir = Path(args.output_dir) if args.output_dir else default_output

    try:
        result = run_v050_pipeline(
            config=config,
            seeds=seeds,
            output_dir=output_dir,
        )
    except Exception as exc:  # noqa: BLE001 - CLI failure boundary
        parser.exit(status=1, message=f"PIPELINE_FAILED: {exc}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
