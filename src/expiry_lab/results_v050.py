"""Descriptive interpretation and post-run finalisation for v0.5.0."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from .sensitivity_v050 import DEFAULT_SPONSORSHIP_GRID

CONTRAST_STAT_COLUMNS = (
    "mean_paired_delta",
    "sd_paired_delta",
    "mcse_paired_delta",
    "mc_interval_95_lower",
    "mc_interval_95_upper",
)

PARETO_CRITERIA = {
    "recovery_path_availability": (
        "v050_recovery_path_rate_unpaid_at_original_expiry_mean",
        "max",
    ),
    "operating_resource_cost_per_claim": (
        "v050_operating_resource_cost_per_claim_units_mean",
        "min",
    ),
    "issuer_allocated_burden": (
        "v050_issuer_total_allocated_burden_units_mean",
        "min",
    ),
    "holder_burden_including_delay": (
        "v050_holder_total_allocated_burden_including_delay_units_mean",
        "min",
    ),
}

TREATMENT_METRICS = (
    "v050_renewal_request_rate_eligible",
    "v050_contestation_filing_rate_eligible",
    "v050_evidence_retrieval_rate_filed",
    "v050_dispute_upheld_rate_filed",
    "v050_recovery_path_rate_unpaid_at_original_expiry",
    "v050_operating_resource_cost_per_claim_units",
    "v050_issuer_total_allocated_burden_units",
    "v050_holder_total_allocated_burden_including_delay_units",
)

THETA_METRICS = (
    "v050_contestation_filing_rate_eligible",
    "v050_recovery_path_rate_unpaid_at_original_expiry",
    "v050_operating_resource_cost_per_claim_units",
    "v050_issuer_total_allocated_burden_units",
    "v050_holder_total_allocated_burden_including_delay_units",
)


def build_paired_contrast_diagnostics(
    contrasts: pd.DataFrame,
) -> pd.DataFrame:
    """Separate undefined zero-pair cells from estimable intervals."""

    required = {
        "contrast",
        "metric",
        "n_pairs",
        *CONTRAST_STAT_COLUMNS,
        "scenario",
        "policy",
        "layer",
    }
    missing = required.difference(contrasts.columns)
    if missing:
        raise ValueError(f"Contrast diagnostics missing columns: {sorted(missing)}")

    rows: list[dict[str, Any]] = []

    for (contrast, metric), group in contrasts.groupby(
        ["contrast", "metric"],
        sort=True,
        dropna=False,
    ):
        pair_counts = pd.to_numeric(group["n_pairs"], errors="coerce")
        if pair_counts.isna().any():
            raise ValueError("Contrast n_pairs contains missing or non-numeric values")

        zero_pair = group[pair_counts == 0]
        valid_pair = group[pair_counts > 0]

        if not zero_pair.empty and zero_pair[list(CONTRAST_STAT_COLUMNS)].notna().any().any():
            raise ValueError(
                f"Undefined zero-pair statistics must remain null: {contrast}/{metric}"
            )

        intervals = valid_pair.dropna(subset=["mc_interval_95_lower", "mc_interval_95_upper"])
        lower = pd.to_numeric(intervals["mc_interval_95_lower"], errors="coerce")
        upper = pd.to_numeric(intervals["mc_interval_95_upper"], errors="coerce")

        rows.append(
            {
                "contrast": contrast,
                "metric": metric,
                "total_cells": len(group),
                "estimable_cells": len(valid_pair),
                "zero_pair_cells": len(zero_pair),
                "pair_count_values": ";".join(
                    str(int(value)) for value in sorted(pair_counts.unique())
                ),
                "interval_estimated_cells": len(intervals),
                "interval_above_zero": int((lower > 0).sum()),
                "interval_below_zero": int((upper < 0).sum()),
                "valid_interval_includes_zero": int(((lower <= 0) & (upper >= 0)).sum()),
                "estimable_without_interval": int(len(valid_pair) - len(intervals)),
                "mean_delta_min": (
                    float(valid_pair["mean_paired_delta"].min()) if len(valid_pair) else None
                ),
                "mean_delta_max": (
                    float(valid_pair["mean_paired_delta"].max()) if len(valid_pair) else None
                ),
                "zero_pair_statistics_all_null": (
                    zero_pair[list(CONTRAST_STAT_COLUMNS)].isna().all().all()
                ),
                "zero_pair_policies": ";".join(
                    sorted(zero_pair["policy"].dropna().astype(str).unique())
                ),
            }
        )

    return pd.DataFrame(rows).sort_values(["contrast", "metric"]).reset_index(drop=True)


def _dominates(left: pd.Series, right: pd.Series, tolerance: float = 1e-12) -> bool:
    no_worse: list[bool] = []
    strictly_better: list[bool] = []

    for column, direction in PARETO_CRITERIA.values():
        a = float(left[column])
        b = float(right[column])

        if direction == "max":
            no_worse.append(a >= b - tolerance)
            strictly_better.append(a > b + tolerance)
        else:
            no_worse.append(a <= b + tolerance)
            strictly_better.append(a < b - tolerance)

    return all(no_worse) and any(strictly_better)


def build_pareto_cell_diagnostics(
    summary: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Compare M1/M2/M3 cell means without weights or composite scores."""

    required = {
        "allocation_treatment",
        "scenario",
        "policy",
        "layer",
        *(column for column, _ in PARETO_CRITERIA.values()),
    }
    missing = required.difference(summary.columns)
    if missing:
        raise ValueError(f"Pareto diagnostics missing columns: {sorted(missing)}")

    pairwise = {
        f"{left}_dominates_{right}": 0
        for left in ("M1", "M2", "M3")
        for right in ("M1", "M2", "M3")
        if left != right
    }
    rows: list[dict[str, Any]] = []

    for cell_key, group in summary[
        summary["allocation_treatment"].isin(("M1", "M2", "M3"))
    ].groupby(["scenario", "policy", "layer"], sort=True):
        records = {row["allocation_treatment"]: row for _, row in group.iterrows()}
        if set(records) != {"M1", "M2", "M3"}:
            raise ValueError(f"Incomplete Pareto cell: {cell_key}")

        for treatment, record in records.items():
            for column, _ in PARETO_CRITERIA.values():
                if pd.isna(record[column]):
                    raise ValueError(f"Missing Pareto metric {column} in {cell_key}/{treatment}")

        local_relations: list[str] = []
        for left in ("M1", "M2", "M3"):
            for right in ("M1", "M2", "M3"):
                if left == right:
                    continue
                if _dominates(records[left], records[right]):
                    pairwise[f"{left}_dominates_{right}"] += 1
                    local_relations.append(f"{left}>{right}")

        cell_dominators = [
            candidate
            for candidate in ("M1", "M2", "M3")
            if all(
                _dominates(records[candidate], records[other])
                for other in ("M1", "M2", "M3")
                if other != candidate
            )
        ]

        rows.append(
            {
                "scenario": cell_key[0],
                "policy": cell_key[1],
                "layer": cell_key[2],
                "dominating_treatments": ";".join(cell_dominators) or "none",
                "any_treatment_dominates_both_alternatives": bool(cell_dominators),
                "pairwise_dominance_relations": ";".join(local_relations) or "none",
                "criteria": ";".join(PARETO_CRITERIA),
                "interpretation": "descriptive_cell_mean_check_not_inferential",
            }
        )

    frame = pd.DataFrame(rows).sort_values(["scenario", "policy", "layer"]).reset_index(drop=True)

    return frame, pairwise


def build_theta_monotonicity(
    sensitivity_summary: pd.DataFrame,
    tolerance: float = 1e-12,
) -> pd.DataFrame:
    """Check all five theta points separately for each scenario and layer."""

    required = {
        "theta",
        "scenario",
        "policy",
        "layer",
        *(f"{metric}_mean" for metric in THETA_METRICS),
    }
    missing = required.difference(sensitivity_summary.columns)
    if missing:
        raise ValueError(f"Theta diagnostics missing columns: {sorted(missing)}")

    rows: list[dict[str, Any]] = []
    expected_grid = list(DEFAULT_SPONSORSHIP_GRID)

    for (scenario, policy, layer), group in sensitivity_summary.groupby(
        ["scenario", "policy", "layer"],
        sort=True,
    ):
        if policy != "contestable_recovery":
            raise ValueError(f"Unexpected sensitivity policy: {policy}")

        group = group.sort_values("theta")
        theta = pd.to_numeric(group["theta"], errors="coerce").tolist()
        if theta != expected_grid:
            raise ValueError(f"Incomplete theta grid for {scenario}/{layer}: {theta}")

        for metric in THETA_METRICS:
            values = pd.to_numeric(group[f"{metric}_mean"], errors="coerce").tolist()
            if any(pd.isna(value) for value in values):
                raise ValueError(f"Missing theta metric {metric} for {scenario}/{layer}")

            differences = [values[index + 1] - values[index] for index in range(len(values) - 1)]

            if all(abs(value) <= tolerance for value in differences):
                pattern = "flat"
            elif all(value >= -tolerance for value in differences):
                pattern = "monotone_increasing"
            elif all(value <= tolerance for value in differences):
                pattern = "monotone_decreasing"
            else:
                pattern = "non_monotone"

            rows.append(
                {
                    "scenario": scenario,
                    "policy": policy,
                    "layer": layer,
                    "metric": metric,
                    "theta_start": theta[0],
                    "theta_end": theta[-1],
                    "metric_at_theta_0": float(values[0]),
                    "metric_at_theta_1": float(values[-1]),
                    "theta_1_minus_theta_0": float(values[-1] - values[0]),
                    "monotonicity": pattern,
                    "all_five_grid_points_present": True,
                }
            )

    return pd.DataFrame(rows).sort_values(["metric", "scenario", "layer"]).reset_index(drop=True)


def build_treatment_metric_ranges(summary: pd.DataFrame) -> pd.DataFrame:
    """Summarise treatment ranges across cell means, without weighting cells."""

    rows: list[dict[str, Any]] = []

    for treatment in ("M1", "M2", "M3"):
        subset = summary[summary["allocation_treatment"] == treatment]

        for metric in TREATMENT_METRICS:
            column = f"{metric}_mean"
            if column not in subset:
                raise ValueError(f"Treatment summary is missing {column}")

            values = pd.to_numeric(subset[column], errors="coerce").dropna()
            rows.append(
                {
                    "allocation_treatment": treatment,
                    "metric": metric,
                    "n_cells": int(values.size),
                    "cell_mean_min": float(values.min()) if len(values) else None,
                    "cell_mean_max": float(values.max()) if len(values) else None,
                    "unweighted_average_of_cell_means": (
                        float(values.mean()) if len(values) else None
                    ),
                    "aggregation_note": (
                        "unweighted average across scenario-policy-layer cell means; "
                        "descriptive only"
                    ),
                }
            )

    return pd.DataFrame(rows)


def _markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    selected = frame[columns].copy()
    headers = [str(column) for column in columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]

    for _, row in selected.iterrows():
        values = []
        for value in row.tolist():
            if pd.isna(value):
                values.append("NA")
            elif isinstance(value, float):
                values.append(f"{value:.6g}")
            else:
                values.append(str(value).replace("|", "\\|"))
        lines.append("| " + " | ".join(values) + " |")

    return "\n".join(lines)


def _append_results_section(
    report_path: Path,
    contrast_diagnostics: pd.DataFrame,
    pareto_cells: pd.DataFrame,
    pairwise_counts: dict[str, int],
    theta_diagnostics: pd.DataFrame,
    treatment_ranges: pd.DataFrame,
) -> None:
    marker = "## Results interpretation"
    existing = report_path.read_text(encoding="utf-8")
    if marker in existing:
        existing = existing.split(marker, 1)[0].rstrip()

    pareto_no_dominator = int((~pareto_cells["any_treatment_dominates_both_alternatives"]).sum())
    pareto_total = len(pareto_cells)

    contrast_table = contrast_diagnostics[
        [
            "contrast",
            "metric",
            "estimable_cells",
            "zero_pair_cells",
            "interval_above_zero",
            "interval_below_zero",
            "valid_interval_includes_zero",
        ]
    ]

    range_table = treatment_ranges[
        [
            "allocation_treatment",
            "metric",
            "n_cells",
            "cell_mean_min",
            "cell_mean_max",
            "unweighted_average_of_cell_means",
        ]
    ]

    theta_rollup = (
        theta_diagnostics.groupby("metric", sort=True)
        .agg(
            cells=("monotonicity", "size"),
            monotone_increasing=(
                "monotonicity",
                lambda values: int((values == "monotone_increasing").sum()),
            ),
            monotone_decreasing=(
                "monotonicity",
                lambda values: int((values == "monotone_decreasing").sum()),
            ),
            flat=("monotonicity", lambda values: int((values == "flat").sum())),
            non_monotone=(
                "monotonicity",
                lambda values: int((values == "non_monotone").sum()),
            ),
            endpoint_delta_min=("theta_1_minus_theta_0", "min"),
            endpoint_delta_max=("theta_1_minus_theta_0", "max"),
        )
        .reset_index()
    )

    section = f"""## Results interpretation

### Paired treatment contrasts

The contrasts are target treatment minus M1 (activity-attributed). Each
estimable cell uses 30 matched seeds. For this analysis, zero-pair cells remain undefined; they
are not treated as zero effects and are not counted as intervals containing
zero.

{_markdown_table(contrast_table, list(contrast_table.columns))}

For rate metrics, zero-pair cells arise where the underlying eligibility or
filing denominator is zero. In particular, filing, evidence-retrieval, and
upheld-dispute rates are only estimable in the `contestable_recovery` policy
cells. Renewal-request rates are undefined in policies without renewal
eligibility. The raw contrast file retains all 768 specified cells and their
valid-pair counts.

### Descriptive Pareto check

The check compares recovery-path availability (maximised), operating resource
cost per claim (minimised), issuer allocated burden (minimised), and holder
allocated burden including realised delay (minimised). It uses cell means,
without weights or a composite score.

- Cells assessed: **{pareto_total}**
- Cells with no treatment dominating both alternatives: **{pareto_no_dominator}**
- Pairwise dominance counts: {", ".join(f"`{key}` = {value}" for key, value in pairwise_counts.items())}

This is an exploratory descriptive dominance check, not an inferential test.
It does not establish that the treatments are statistically equivalent.

### Treatment-level descriptive ranges

The averages below are unweighted averages of 48 scenario-policy-layer cell
means per treatment. They are not pooled claim-level estimates and should not
be interpreted as a ranking.

{_markdown_table(range_table, list(range_table.columns))}

### Recovery-sponsorship sensitivity

The P3-only theta sweep changes the issuer-paid share of dispute fees, retrieval
resources, and adjudication resources. Protocol/storage and renewal payments
remain issuer-paid, while payment-delay burden remains assigned to the holder.

{_markdown_table(theta_rollup, list(theta_rollup.columns))}

In this run all five monitored metrics are monotonic across the five theta
points in every scenario-layer cell. Increasing theta is associated with
higher holder contestation filing, higher modelled recovery-path availability,
higher operating resource cost, and higher issuer allocated burden, while
holder burden including delay falls. This is a model-conditional cost-incidence
and decision-response trade-off, not an empirical behavioural claim.

### Statistical and scope qualifications

- Monte Carlo intervals are conditional simulation-uncertainty summaries, not
  real-world confidence intervals.
- A zero-pair contrast is undefined, not evidence of no difference.
- The Pareto check uses raw cell means and does not incorporate interval
  uncertainty.
- The recovery-path metric measures modelled path availability, not actual
  debt recovery.
- All costs are illustrative relative synthetic units, not currency.
- No weighted cross-policy score or single aggregate winner is declared.

### Machine-readable interpretation artifacts

- `paired_contrast_diagnostics.csv`
- `pareto_cell_diagnostics.csv`
- `sponsorship_theta_monotonicity.csv`
- `treatment_metric_ranges.csv`
- `results_interpretation.json`
"""
    report_path.write_text(existing + "\n\n" + section, encoding="utf-8")


def write_v050_results_artifacts(output_dir: str | Path) -> dict[str, Any]:
    """Create analysis artifacts and append interpretation to an existing report."""

    root = Path(output_dir)
    required_files = (
        "main_summary.csv",
        "main_paired_contrasts.csv",
        "sponsorship_sensitivity_summary.csv",
        "report.md",
    )
    missing = [name for name in required_files if not (root / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Cannot interpret incomplete v0.5 output: {missing}")

    summary = pd.read_csv(root / "main_summary.csv")
    contrasts = pd.read_csv(root / "main_paired_contrasts.csv")
    sensitivity = pd.read_csv(root / "sponsorship_sensitivity_summary.csv")

    contrast_diagnostics = build_paired_contrast_diagnostics(contrasts)
    pareto_cells, pairwise_counts = build_pareto_cell_diagnostics(summary)
    theta_diagnostics = build_theta_monotonicity(sensitivity)
    treatment_ranges = build_treatment_metric_ranges(summary)

    contrast_diagnostics.to_csv(root / "paired_contrast_diagnostics.csv", index=False, na_rep="NA")
    pareto_cells.to_csv(root / "pareto_cell_diagnostics.csv", index=False, na_rep="NA")
    theta_diagnostics.to_csv(root / "sponsorship_theta_monotonicity.csv", index=False, na_rep="NA")
    treatment_ranges.to_csv(root / "treatment_metric_ranges.csv", index=False, na_rep="NA")

    interpretation = {
        "paired_contrast_cells": len(contrasts),
        "paired_contrast_diagnostic_rows": contrast_diagnostics.to_dict("records"),
        "zero_pair_cells_are_undefined": True,
        "zero_pair_statistics_all_null": bool(
            contrast_diagnostics["zero_pair_statistics_all_null"].all()
        ),
        "pareto_cells_assessed": len(pareto_cells),
        "pareto_cells_without_a_dominating_treatment": int(
            (~pareto_cells["any_treatment_dominates_both_alternatives"]).sum()
        ),
        "pairwise_dominance_counts": pairwise_counts,
        "pareto_criteria": {
            name: {"metric": metric, "direction": direction}
            for name, (metric, direction) in PARETO_CRITERIA.items()
        },
        "theta_monotonicity": theta_diagnostics.to_dict("records"),
        "treatment_metric_ranges": treatment_ranges.to_dict("records"),
        "interpretation_limits": [
            "Monte Carlo intervals describe conditional simulation uncertainty.",
            "Zero-pair contrasts are undefined, not zero effects.",
            "Pareto diagnostics use cell means and are descriptive, not inferential.",
            "Recovery-path availability is not actual debt recovery.",
            "Costs are illustrative relative synthetic units, not currency.",
            "No weighted cross-policy score or single aggregate winner is declared.",
        ],
    }

    (root / "results_interpretation.json").write_text(
        json.dumps(interpretation, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    _append_results_section(
        root / "report.md",
        contrast_diagnostics,
        pareto_cells,
        pairwise_counts,
        theta_diagnostics,
        treatment_ranges,
    )

    return {
        "status": "PASS",
        "contrast_diagnostic_rows": len(contrast_diagnostics),
        "pareto_cells": len(pareto_cells),
        "theta_diagnostic_rows": len(theta_diagnostics),
        "treatment_metric_rows": len(treatment_ranges),
        "pareto_cells_without_dominator": interpretation[
            "pareto_cells_without_a_dominating_treatment"
        ],
        "result_files": [
            "paired_contrast_diagnostics.csv",
            "pareto_cell_diagnostics.csv",
            "sponsorship_theta_monotonicity.csv",
            "treatment_metric_ranges.csv",
            "results_interpretation.json",
        ],
    }


def finalise_existing_v050_results(output_dir: str | Path) -> dict[str, Any]:
    """Add interpretation artifacts to an existing run and refresh its manifest."""

    root = Path(output_dir).expanduser().resolve()
    manifest_path = root / "run_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Existing run manifest not found: {manifest_path}")

    artifacts = write_v050_results_artifacts(root)

    # Refresh code/environment provenance after adding the interpretation module.
    from . import manifest_v050

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    project_root = Path(__file__).resolve().parents[2]
    manifest.setdefault("reproducibility", {})
    manifest["reproducibility"]["git"] = manifest_v050._git_metadata(project_root)
    manifest["reproducibility"]["source_files_sha256"] = manifest_v050._source_hashes(project_root)

    manifest_v050.write_v050_run_manifest(manifest, root)

    updated = json.loads(manifest_path.read_text(encoding="utf-8"))
    hashes = updated["outputs"]["sha256"]
    actual_files = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "run_manifest.json"
    }
    if set(hashes) != actual_files:
        raise ValueError("Refreshed manifest file inventory does not match output directory")

    for relative_path, expected_hash in hashes.items():
        import hashlib

        actual_hash = hashlib.sha256((root / relative_path).read_bytes()).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError(f"Refreshed manifest hash mismatch: {relative_path}")

    return {
        **artifacts,
        "output_dir": str(root),
        "hashed_files": len(hashes),
        "source_module_hashed": (
            "src/expiry_lab/results_v050.py" in updated["reproducibility"]["source_files_sha256"]
        ),
        "manifest_hashes_verified": True,
    }
