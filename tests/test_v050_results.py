import pandas as pd

from expiry_lab.results_v050 import (
    build_paired_contrast_diagnostics,
    build_pareto_cell_diagnostics,
    build_theta_monotonicity,
)


def test_zero_pair_contrasts_are_undefined_not_zero_effects():
    frame = pd.DataFrame(
        [
            {
                "contrast": "M2_minus_M1",
                "metric": "rate",
                "scenario": "baseline",
                "policy": "permanent",
                "layer": "system",
                "n_pairs": 0,
                "mean_paired_delta": None,
                "sd_paired_delta": None,
                "mcse_paired_delta": None,
                "mc_interval_95_lower": None,
                "mc_interval_95_upper": None,
            },
            {
                "contrast": "M2_minus_M1",
                "metric": "rate",
                "scenario": "baseline",
                "policy": "contestable_recovery",
                "layer": "system",
                "n_pairs": 30,
                "mean_paired_delta": 0.1,
                "sd_paired_delta": 0.02,
                "mcse_paired_delta": 0.02 / (30**0.5),
                "mc_interval_95_lower": 0.1 - 1.96 * 0.02 / (30**0.5),
                "mc_interval_95_upper": 0.1 + 1.96 * 0.02 / (30**0.5),
            },
        ]
    )

    result = build_paired_contrast_diagnostics(frame).iloc[0]

    assert result["total_cells"] == 2
    assert result["estimable_cells"] == 1
    assert result["zero_pair_cells"] == 1
    assert result["interval_above_zero"] == 1
    assert result["zero_pair_statistics_all_null"]


def test_pareto_diagnostics_do_not_invent_a_dominant_treatment():
    rows = []
    values = {
        "M1": (0.50, 0.10, 100.0, 100.0),
        "M2": (0.60, 0.11, 120.0, 80.0),
        "M3": (0.70, 0.12, 80.0, 140.0),
    }

    for treatment, (recovery, cost, issuer, holder) in values.items():
        rows.append(
            {
                "allocation_treatment": treatment,
                "scenario": "baseline",
                "policy": "contestable_recovery",
                "layer": "system",
                "v050_recovery_path_rate_unpaid_at_original_expiry_mean": recovery,
                "v050_operating_resource_cost_per_claim_units_mean": cost,
                "v050_issuer_total_allocated_burden_units_mean": issuer,
                "v050_holder_total_allocated_burden_including_delay_units_mean": holder,
            }
        )

    result, pairwise = build_pareto_cell_diagnostics(pd.DataFrame(rows))

    assert len(result) == 1
    assert not result.iloc[0]["any_treatment_dominates_both_alternatives"]
    assert set(pairwise.values()) == {0}


def test_theta_monotonicity_is_checked_for_each_metric():
    rows = []
    theta_values = (0.0, 0.25, 0.5, 0.75, 1.0)

    metric_values = {
        "v050_contestation_filing_rate_eligible": [0.2, 0.3, 0.4, 0.5, 0.6],
        "v050_recovery_path_rate_unpaid_at_original_expiry": [0.3, 0.4, 0.5, 0.6, 0.7],
        "v050_operating_resource_cost_per_claim_units": [0.1, 0.2, 0.3, 0.4, 0.5],
        "v050_issuer_total_allocated_burden_units": [100, 110, 120, 130, 140],
        "v050_holder_total_allocated_burden_including_delay_units": [200, 190, 180, 170, 160],
    }

    for index, theta in enumerate(theta_values):
        row = {
            "theta": theta,
            "scenario": "baseline",
            "policy": "contestable_recovery",
            "layer": "system",
        }
        for metric, values in metric_values.items():
            row[f"{metric}_mean"] = values[index]
        rows.append(row)

    result = build_theta_monotonicity(pd.DataFrame(rows))

    assert len(result) == 5
    assert set(result["monotonicity"]) == {
        "monotone_increasing",
        "monotone_decreasing",
    }
