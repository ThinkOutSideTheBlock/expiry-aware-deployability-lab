import math

import pandas as pd
import pytest

from expiry_lab.analysis_v050 import (
    PRIMARY_CONTRAST_METRICS,
    build_v050_paired_contrasts,
    summarise_v050_experiment,
)
from expiry_lab.experiment_v050 import run_v050_experiment


def test_main_one_seed_smoke_has_expected_analysis_dimensions():
    replications = run_v050_experiment(seeds=(20261201,))

    assert len(replications) == 192

    summary = summarise_v050_experiment(replications)
    assert len(summary) == 192
    assert set(summary["n_replications"]) == {1}

    contrasts = build_v050_paired_contrasts(replications)
    assert len(contrasts) == 768
    assert set(contrasts["metric"]) == set(PRIMARY_CONTRAST_METRICS)
    assert set(contrasts["contrast"]) == {
        "issuer_sponsored_minus_activity_attributed",
        "equal_shared_minus_activity_attributed",
    }
    assert set(contrasts["n_pairs"]).issubset({0, 1})


def test_primary_contrast_math_is_target_minus_m1():
    rows = []
    for seed in (1, 2):
        for treatment, offset in (("M1", 0.0), ("M2", 0.2), ("M3", 0.5)):
            row = {
                "scenario": "baseline",
                "policy": "permanent",
                "layer": "system",
                "seed": seed,
                "allocation_treatment": treatment,
            }
            for index, metric in enumerate(PRIMARY_CONTRAST_METRICS):
                row[metric] = float(seed + index) + offset
            rows.append(row)

    contrasts = build_v050_paired_contrasts(pd.DataFrame(rows))

    m2 = contrasts[
        (contrasts["contrast"] == "issuer_sponsored_minus_activity_attributed")
        & (contrasts["metric"] == PRIMARY_CONTRAST_METRICS[0])
    ].iloc[0]
    m3 = contrasts[
        (contrasts["contrast"] == "equal_shared_minus_activity_attributed")
        & (contrasts["metric"] == PRIMARY_CONTRAST_METRICS[0])
    ].iloc[0]

    assert m2["n_pairs"] == 2
    assert math.isclose(m2["mean_paired_delta"], 0.2, abs_tol=1e-12)
    assert math.isclose(m3["mean_paired_delta"], 0.5, abs_tol=1e-12)
    assert m2["mc_interval_95_lower"] <= 0.2
    assert m2["mc_interval_95_upper"] >= 0.2


def test_paired_contrasts_reject_duplicate_treatment_seed_rows():
    row = {
        "scenario": "baseline",
        "policy": "permanent",
        "layer": "system",
        "seed": 1,
        "allocation_treatment": "M1",
    }
    row.update({metric: 0.1 for metric in PRIMARY_CONTRAST_METRICS})
    frame = pd.DataFrame([row, row])

    with pytest.raises(ValueError, match="exactly one replication"):
        build_v050_paired_contrasts(frame)


def test_paired_contrasts_reject_missing_primary_metric():
    frame = pd.DataFrame(
        [
            {
                "scenario": "baseline",
                "policy": "permanent",
                "layer": "system",
                "seed": seed,
                "allocation_treatment": treatment,
            }
            for seed in (1, 2)
            for treatment in ("M1", "M2", "M3")
        ]
    )

    with pytest.raises(ValueError, match="Missing v0.5 analysis columns"):
        build_v050_paired_contrasts(frame)


def test_zero_denominator_rates_are_null_and_denominators_are_exported():
    replications = run_v050_experiment(
        seeds=(20261201,),
        scenario_names=("baseline",),
    )
    row = replications[
        (replications["allocation_treatment"] == "M1") & (replications["policy"] == "permanent")
    ].iloc[0]

    assert row["v050_n_time_eligible_for_contestation"] == 0
    assert row["v050_contestation_filing_denominator"] == 0
    assert pd.isna(row["v050_contestation_filing_rate_eligible"])
    assert row["v050_evidence_retrieval_denominator"] == 0
    assert pd.isna(row["v050_evidence_retrieval_rate_filed"])
    assert pd.isna(row["v050_dispute_upheld_rate_filed"])


def test_recovery_path_count_and_cost_per_path_are_denominator_aware():
    replications = run_v050_experiment(
        seeds=(20261201,),
        scenario_names=("baseline",),
    )

    permanent = replications[
        (replications["allocation_treatment"] == "M1") & (replications["policy"] == "permanent")
    ].iloc[0]
    assert permanent["v050_n_recovery_paths_opened"] == permanent["n_unpaid_at_expiry"]
    assert permanent["v050_recovery_path_denominator"] == permanent["n_unpaid_at_expiry"]

    hard_expiry = replications[
        (replications["allocation_treatment"] == "M1") & (replications["policy"] == "hard_expiry")
    ].iloc[0]
    assert hard_expiry["v050_n_recovery_paths_opened"] == 0
    assert pd.isna(hard_expiry["v050_operating_resource_cost_per_opened_recovery_path_units"])


def test_legacy_cost_fields_are_explicitly_prefixed():
    replications = run_v050_experiment(
        seeds=(20261201,),
        scenario_names=("baseline",),
    )

    legacy = replications[replications["allocation_treatment"] == "legacy_v04_reference"]
    contract = replications[replications["allocation_treatment"] == "M1"]

    assert "legacy_total_resource_cost_units" in replications.columns
    assert "legacy_resource_cost_per_claim_units" in replications.columns
    assert "total_resource_cost_units" not in replications.columns
    assert legacy["legacy_total_resource_cost_units"].notna().all()
    assert contract["legacy_total_resource_cost_units"].notna().all()


def test_summary_keeps_nulls_and_does_not_invent_zero_standard_deviation():
    frame = pd.DataFrame(
        [
            {
                "allocation_treatment": "M1",
                "scenario": "baseline",
                "policy": "permanent",
                "layer": "system",
                "seed": 1,
                "value": 2.0,
            },
            {
                "allocation_treatment": "M1",
                "scenario": "baseline",
                "policy": "permanent",
                "layer": "system",
                "seed": 2,
                "value": None,
            },
        ]
    )

    summary = summarise_v050_experiment(frame)
    row = summary.iloc[0]

    assert row["value_n_valid"] == 1
    assert row["value_mean"] == 2.0
    assert pd.isna(row["value_sd"])
    assert pd.isna(row["value_mcse"])
    assert pd.isna(row["value_mc_interval_95_lower"])
    assert pd.isna(row["value_mc_interval_95_upper"])


def test_main_summary_reports_sd_mcse_and_monte_carlo_interval():
    frame = pd.DataFrame(
        [
            {
                "allocation_treatment": "M1",
                "scenario": "baseline",
                "policy": "permanent",
                "layer": "system",
                "seed": seed,
                "value": value,
            }
            for seed, value in ((1, 1.0), (2, 2.0), (3, 3.0))
        ]
    )

    row = summarise_v050_experiment(frame).iloc[0]

    expected_mcse = 1.0 / math.sqrt(3.0)
    assert row["value_n_valid"] == 3
    assert math.isclose(row["value_mean"], 2.0)
    assert math.isclose(row["value_sd"], 1.0)
    assert math.isclose(row["value_mcse"], expected_mcse)
    assert math.isclose(
        row["value_mc_interval_95_lower"],
        2.0 - 1.96 * expected_mcse,
    )
    assert math.isclose(
        row["value_mc_interval_95_upper"],
        2.0 + 1.96 * expected_mcse,
    )
