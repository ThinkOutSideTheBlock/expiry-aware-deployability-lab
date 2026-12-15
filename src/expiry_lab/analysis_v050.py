"""Summary statistics and paired contract contrasts for v0.5.0."""

from __future__ import annotations

from math import sqrt
from typing import Any

import pandas as pd

SUMMARY_GROUP_COLUMNS: tuple[str, ...] = (
    "allocation_treatment",
    "scenario",
    "policy",
    "layer",
)

PAIR_KEY_COLUMNS: tuple[str, ...] = (
    "scenario",
    "policy",
    "layer",
    "seed",
)

PRIMARY_CONTRAST_METRICS: tuple[str, ...] = (
    "v050_renewal_request_rate_eligible",
    "v050_contestation_filing_rate_eligible",
    "v050_evidence_retrieval_rate_filed",
    "v050_dispute_upheld_rate_filed",
    "v050_recovery_path_rate_unpaid_at_original_expiry",
    "v050_operating_resource_cost_per_claim_units",
    "v050_issuer_total_allocated_burden_units",
    "v050_holder_total_allocated_burden_including_delay_units",
)

PRIMARY_CONTRASTS: tuple[tuple[str, str, str], ...] = (
    ("issuer_sponsored_minus_activity_attributed", "M2", "M1"),
    ("equal_shared_minus_activity_attributed", "M3", "M1"),
)

MONTE_CARLO_Z_95 = 1.96


def _validate_replications(
    replications: pd.DataFrame,
    required_columns: set[str],
) -> None:
    if replications.empty:
        raise ValueError("No v0.5 replications to analyse")

    missing = required_columns.difference(replications.columns)
    if missing:
        raise ValueError(f"Missing v0.5 analysis columns: {sorted(missing)}")

    unique_columns = [
        "allocation_treatment",
        *PAIR_KEY_COLUMNS,
    ]
    if replications.duplicated(unique_columns).any():
        raise ValueError(
            "Each treatment/scenario/policy/layer/seed combination "
            "must have exactly one replication"
        )


def summarise_v050_experiment(
    replications: pd.DataFrame,
) -> pd.DataFrame:
    """Summarise every numeric replication field by treatment and design cell.

    For each metric the output includes its mean, sample SD, MCSE, and number
    of non-null observations. A one-replication smoke run has null SD/MCSE;
    it is never assigned a fabricated zero dispersion.
    """
    required = {
        *SUMMARY_GROUP_COLUMNS,
        "seed",
    }
    _validate_replications(replications, required)

    numeric_columns = [
        column
        for column in replications.select_dtypes(include="number").columns
        if column != "seed"
    ]
    rows: list[dict[str, Any]] = []

    for group_key, group in replications.groupby(
        list(SUMMARY_GROUP_COLUMNS),
        sort=True,
        dropna=False,
    ):
        row: dict[str, Any] = dict(zip(SUMMARY_GROUP_COLUMNS, group_key))
        row["n_replications"] = len(group)

        for metric in numeric_columns:
            values = pd.to_numeric(group[metric], errors="coerce").dropna()
            n_valid = int(values.size)

            row[f"{metric}_n_valid"] = n_valid
            row[f"{metric}_mean"] = float(values.mean()) if n_valid else None

            if n_valid > 1:
                sd = float(values.std(ddof=1))
                mcse = sd / sqrt(n_valid)
                mean = float(values.mean())

                row[f"{metric}_sd"] = sd
                row[f"{metric}_mcse"] = mcse
                row[f"{metric}_mc_interval_95_lower"] = mean - MONTE_CARLO_Z_95 * mcse
                row[f"{metric}_mc_interval_95_upper"] = mean + MONTE_CARLO_Z_95 * mcse
            else:
                row[f"{metric}_sd"] = None
                row[f"{metric}_mcse"] = None
                row[f"{metric}_mc_interval_95_lower"] = None
                row[f"{metric}_mc_interval_95_upper"] = None

        rows.append(row)

    return pd.DataFrame(rows).sort_values(list(SUMMARY_GROUP_COLUMNS)).reset_index(drop=True)


def build_v050_paired_contrasts(
    replications: pd.DataFrame,
) -> pd.DataFrame:
    """Build the two pre-specified, seed-paired allocation contrasts.

    Deltas are target treatment minus M1 (activity-attributed). The 95%
    Monte Carlo interval is a normal approximation: mean delta ± 1.96 MCSE.
    It describes Monte Carlo uncertainty conditional on the specified
    synthetic scenarios, not real-world sampling uncertainty.
    """
    required = {
        "allocation_treatment",
        *PAIR_KEY_COLUMNS,
        *PRIMARY_CONTRAST_METRICS,
    }
    _validate_replications(replications, required)

    available = set(replications["allocation_treatment"].dropna().unique())
    if not {"M1", "M2", "M3"}.issubset(available):
        raise ValueError("Paired contract contrasts require M1, M2, and M3")

    rows: list[dict[str, Any]] = []

    for contrast_name, target_name, reference_name in PRIMARY_CONTRASTS:
        target = replications[replications["allocation_treatment"] == target_name][
            [*PAIR_KEY_COLUMNS, *PRIMARY_CONTRAST_METRICS]
        ]

        reference = replications[replications["allocation_treatment"] == reference_name][
            [*PAIR_KEY_COLUMNS, *PRIMARY_CONTRAST_METRICS]
        ]

        target = target.rename(
            columns={metric: f"{metric}__target" for metric in PRIMARY_CONTRAST_METRICS}
        )
        reference = reference.rename(
            columns={metric: f"{metric}__reference" for metric in PRIMARY_CONTRAST_METRICS}
        )

        paired = target.merge(
            reference,
            on=list(PAIR_KEY_COLUMNS),
            how="inner",
            validate="one_to_one",
        )

        if paired.empty:
            raise ValueError(f"No matched seeds for contrast {contrast_name}")

        for group_key, group in paired.groupby(
            ["scenario", "policy", "layer"],
            sort=True,
            dropna=False,
        ):
            scenario, policy, layer = group_key

            for metric in PRIMARY_CONTRAST_METRICS:
                target_values = pd.to_numeric(
                    group[f"{metric}__target"],
                    errors="coerce",
                )
                reference_values = pd.to_numeric(
                    group[f"{metric}__reference"],
                    errors="coerce",
                )
                delta = (target_values - reference_values).dropna()
                n_pairs = int(delta.size)

                mean_delta = float(delta.mean()) if n_pairs else None
                if n_pairs > 1:
                    sd_delta = float(delta.std(ddof=1))
                    mcse_delta = sd_delta / sqrt(n_pairs)
                    ci_lower = mean_delta - MONTE_CARLO_Z_95 * mcse_delta
                    ci_upper = mean_delta + MONTE_CARLO_Z_95 * mcse_delta
                else:
                    sd_delta = None
                    mcse_delta = None
                    ci_lower = None
                    ci_upper = None

                rows.append(
                    {
                        "scenario": scenario,
                        "policy": policy,
                        "layer": layer,
                        "contrast": contrast_name,
                        "target_treatment": target_name,
                        "reference_treatment": reference_name,
                        "metric": metric,
                        "n_pairs": n_pairs,
                        "mean_paired_delta": mean_delta,
                        "sd_paired_delta": sd_delta,
                        "mcse_paired_delta": mcse_delta,
                        "mc_interval_95_lower": ci_lower,
                        "mc_interval_95_upper": ci_upper,
                        "interval_method": "normal_approximation_1.96_mcse",
                    }
                )

    return (
        pd.DataFrame(rows)
        .sort_values(["contrast", "scenario", "policy", "layer", "metric"])
        .reset_index(drop=True)
    )


__all__ = [
    "MONTE_CARLO_Z_95",
    "PAIR_KEY_COLUMNS",
    "PRIMARY_CONTRASTS",
    "PRIMARY_CONTRAST_METRICS",
    "SUMMARY_GROUP_COLUMNS",
    "build_v050_paired_contrasts",
    "summarise_v050_experiment",
]
