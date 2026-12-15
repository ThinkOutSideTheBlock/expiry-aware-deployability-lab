import math

import pandas as pd
import pytest

import expiry_lab.sensitivity_v050 as sensitivity
from expiry_lab.config import DEFAULT_SCENARIOS, ModelConfig
from expiry_lab.experiment_v050 import LEGACY_COST_BURDEN_FIELDS
from expiry_lab.sensitivity_v050 import (
    DEFAULT_SPONSORSHIP_GRID,
    run_v050_sponsorship_sensitivity,
    summarise_v050_sponsorship_sensitivity,
)


def test_one_seed_real_smoke_has_60_rows_and_60_summary_cells():
    replications = run_v050_sponsorship_sensitivity(
        seeds=(20261201,),
    )

    assert len(replications) == 60
    assert set(replications["theta"]) == set(DEFAULT_SPONSORSHIP_GRID)
    assert set(replications["scenario"]) == set(DEFAULT_SCENARIOS)
    assert set(replications["policy"]) == {"contestable_recovery"}
    assert replications.groupby("theta").size().to_dict() == {
        theta: 12 for theta in DEFAULT_SPONSORSHIP_GRID
    }

    summary = summarise_v050_sponsorship_sensitivity(replications)
    assert len(summary) == 60
    assert set(summary["n_replications"]) == {1}
    assert summary["theta"].nunique() == 5
    assert summary["scenario"].nunique() == 3
    assert summary["layer"].nunique() == 4

    # Legacy v0.4 accounting fields must be explicitly labelled in v0.5
    # sensitivity exports, using the same contract as the main experiment.
    for field in LEGACY_COST_BURDEN_FIELDS:
        assert f"legacy_{field}" in replications.columns
        assert field not in replications.columns


def test_common_population_is_reused_for_all_theta_values_and_layers(monkeypatch):
    generated = {}
    uses = []

    class FakePopulation:
        pass

    def fake_generate_population(seed, scenario, config):
        population = FakePopulation()
        generated[(scenario.name, seed)] = population
        return population

    def fake_simulate(
        population,
        policy,
        layer,
        scenario,
        config,
        issuer_sponsorship_share,
        incentive_config=None,
    ):
        uses.append(
            (
                scenario.name,
                id(population),
                issuer_sponsorship_share,
                layer.name,
            )
        )
        return {
            "scenario": scenario.name,
            "policy": policy,
            "layer": layer.name,
            "n_claims": config.n_claims,
            "test_outcome": issuer_sponsorship_share,
        }

    monkeypatch.setattr(
        sensitivity,
        "generate_population",
        fake_generate_population,
    )
    monkeypatch.setattr(
        sensitivity,
        "simulate_v050_sponsorship",
        fake_simulate,
    )

    result = run_v050_sponsorship_sensitivity(
        config=ModelConfig(n_claims=10),
        seeds=(11, 12),
        scenario_names=("baseline",),
    )

    assert len(result) == 40
    assert len(generated) == 2

    for (scenario_name, seed), population in generated.items():
        matching_uses = [
            item for item in uses if item[0] == scenario_name and item[1] == id(population)
        ]
        assert len(matching_uses) == 20
        assert {item[2] for item in matching_uses} == set(DEFAULT_SPONSORSHIP_GRID)
        assert len({item[3] for item in matching_uses}) == 4


def test_full_specification_design_dimensions_with_mocked_simulation(monkeypatch):
    generation_count = 0

    class FakePopulation:
        pass

    def fake_generate_population(seed, scenario, config):
        nonlocal generation_count
        generation_count += 1
        return FakePopulation()

    def fake_simulate(
        population,
        policy,
        layer,
        scenario,
        config,
        issuer_sponsorship_share,
        incentive_config=None,
    ):
        return {
            "scenario": scenario.name,
            "policy": policy,
            "layer": layer.name,
            "n_claims": config.n_claims,
            "v050_issuer_recovery_sponsorship_share": (issuer_sponsorship_share),
            "v050_operating_resource_consumption_units": 10.0,
            "v050_issuer_total_allocated_burden_units": (5.0 + issuer_sponsorship_share),
            "v050_holder_total_allocated_burden_including_delay_units": (
                5.0 - issuer_sponsorship_share
            ),
        }

    monkeypatch.setattr(
        sensitivity,
        "generate_population",
        fake_generate_population,
    )
    monkeypatch.setattr(
        sensitivity,
        "simulate_v050_sponsorship",
        fake_simulate,
    )

    replications = run_v050_sponsorship_sensitivity(
        config=ModelConfig(n_claims=10),
    )
    summary = summarise_v050_sponsorship_sensitivity(replications)

    assert len(replications) == 1800
    assert len(summary) == 60
    assert generation_count == 90
    assert set(summary["n_replications"]) == {30}


def test_summary_reports_sample_sd_mcse_and_mc_interval():
    rows = []
    for seed, value in ((1, 1.0), (2, 3.0)):
        rows.append(
            {
                "theta": 0.5,
                "scenario": "baseline",
                "policy": "contestable_recovery",
                "layer": "system",
                "seed": seed,
                "test_metric": value,
            }
        )

    summary = summarise_v050_sponsorship_sensitivity(pd.DataFrame(rows))
    row = summary.iloc[0]

    assert row["n_replications"] == 2
    assert row["test_metric_mean"] == pytest.approx(2.0)
    assert row["test_metric_sd"] == pytest.approx(math.sqrt(2.0))
    assert row["test_metric_mcse"] == pytest.approx(1.0)
    assert row["test_metric_mc_interval_95_lower"] == pytest.approx(2.0 - 1.96)
    assert row["test_metric_mc_interval_95_upper"] == pytest.approx(2.0 + 1.96)


@pytest.mark.parametrize(
    "kwargs, error, message",
    [
        ({"seeds": ()}, ValueError, "At least one random seed"),
        ({"seeds": (1, 1)}, ValueError, "must be unique"),
        ({"scenario_names": ()}, ValueError, "At least one scenario"),
        ({"scenario_names": ("missing",)}, ValueError, "Unknown scenarios"),
        ({"theta_values": ()}, ValueError, "At least one sponsorship share"),
        ({"theta_values": (0.0, 0.0)}, ValueError, "must be unique"),
        ({"theta_values": (-0.1,)}, ValueError, r"\[0, 1\]"),
        ({"theta_values": (1.1,)}, ValueError, r"\[0, 1\]"),
        ({"theta_values": (True,)}, TypeError, "must be numeric"),
    ],
)
def test_invalid_sensitivity_design_is_rejected(kwargs, error, message):
    with pytest.raises(error, match=message):
        run_v050_sponsorship_sensitivity(**kwargs)


def test_duplicate_sensitivity_replication_keys_are_rejected():
    row = {
        "theta": 0.5,
        "scenario": "baseline",
        "policy": "contestable_recovery",
        "layer": "system",
        "seed": 1,
        "test_metric": 1.0,
    }
    frame = pd.DataFrame([row, row])

    with pytest.raises(ValueError, match="exactly one replication"):
        summarise_v050_sponsorship_sensitivity(frame)
