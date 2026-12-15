"""Tests for the v0.5.0 paired economic experiment runner."""

from __future__ import annotations

from collections import Counter

import pytest

from expiry_lab.accounting import AllocationContract
from expiry_lab.config import LAYERS, POLICIES, ModelConfig
from expiry_lab.experiment_v050 import (
    DEFAULT_V050_SEEDS,
    V050_TREATMENTS,
    run_v050_experiment,
)


def test_default_seed_range_and_treatment_matrix_are_fixed():
    assert DEFAULT_V050_SEEDS == tuple(range(20261201, 20261231))
    assert V050_TREATMENTS == (
        "legacy_v04_reference",
        "M1",
        "M2",
        "M3",
    )
    assert len(DEFAULT_V050_SEEDS) == 30
    assert len(POLICIES) == 4
    assert len(LAYERS) == 4


def test_smoke_run_generates_complete_four_treatment_matrix():
    result = run_v050_experiment(
        config=ModelConfig(n_claims=120),
        seeds=[20261201],
        scenario_names=["baseline"],
    )

    expected_rows = 1 * 1 * len(POLICIES) * len(LAYERS) * 4
    assert len(result) == expected_rows == 64

    counts = Counter(result["allocation_treatment"])
    assert counts == {
        "legacy_v04_reference": 16,
        "M1": 16,
        "M2": 16,
        "M3": 16,
    }

    cell_counts = result.groupby(["scenario", "policy", "layer", "seed"])[
        "allocation_treatment"
    ].nunique()
    assert (cell_counts == 4).all()


def test_each_scenario_seed_generates_one_population_reused_everywhere(
    monkeypatch,
):
    import expiry_lab.experiment_v050 as runner

    original_generate_population = runner.generate_population
    generated_populations: list[tuple[int, int]] = []
    simulation_population_ids: list[tuple[int, int]] = []

    def tracked_generate_population(seed, scenario, config):
        population = original_generate_population(seed, scenario, config)
        generated_populations.append((int(seed), id(population)))
        return population

    def fake_simulate(population, policy, layer, scenario, config):
        simulation_population_ids.append((id(population), 1))
        return {
            "scenario": scenario.name,
            "policy": policy,
            "layer": layer.name,
        }

    def fake_simulate_v050(
        population,
        policy,
        layer,
        scenario,
        config,
        contract,
        incentive_config=None,
    ):
        simulation_population_ids.append((id(population), 1))
        return {
            "scenario": scenario.name,
            "policy": policy,
            "layer": layer.name,
            "v050_allocation_contract": contract.value,
        }

    monkeypatch.setattr(runner, "generate_population", tracked_generate_population)
    monkeypatch.setattr(runner, "simulate", fake_simulate)
    monkeypatch.setattr(runner, "simulate_v050", fake_simulate_v050)

    result = runner.run_v050_experiment(
        config=ModelConfig(n_claims=20),
        seeds=[101, 102],
        scenario_names=["baseline"],
    )

    # Exactly one population per seed, not one population per contract.
    assert len(generated_populations) == 2
    assert {seed for seed, _ in generated_populations} == {101, 102}

    # Each seed's same object is passed to 4 treatments x 4 policies x 4 layers.
    expected_calls_per_seed = 4 * len(POLICIES) * len(LAYERS)
    assert len(simulation_population_ids) == 2 * expected_calls_per_seed

    generated_ids = {population_id for _, population_id in generated_populations}
    assert {population_id for population_id, _ in simulation_population_ids} == (generated_ids)

    assert len(result) == 2 * expected_calls_per_seed


def test_runner_rejects_empty_seed_list():
    with pytest.raises(ValueError, match="At least one random seed"):
        run_v050_experiment(
            config=ModelConfig(n_claims=10),
            seeds=[],
            scenario_names=["baseline"],
        )


def test_runner_rejects_duplicate_seeds():
    with pytest.raises(ValueError, match="unique"):
        run_v050_experiment(
            config=ModelConfig(n_claims=10),
            seeds=[1, 1],
            scenario_names=["baseline"],
        )


def test_runner_rejects_unknown_scenario():
    with pytest.raises(ValueError, match="Unknown scenarios"):
        run_v050_experiment(
            config=ModelConfig(n_claims=10),
            seeds=[1],
            scenario_names=["unknown"],
        )


def test_runner_rejects_empty_scenario_list():
    with pytest.raises(ValueError, match="At least one scenario"):
        run_v050_experiment(
            config=ModelConfig(n_claims=10),
            seeds=[1],
            scenario_names=[],
        )


def test_runner_rejects_duplicate_scenarios():
    with pytest.raises(ValueError, match="unique"):
        run_v050_experiment(
            config=ModelConfig(n_claims=10),
            seeds=[1],
            scenario_names=["baseline", "baseline"],
        )


def test_runner_uses_all_three_contracts():
    assert {contract.value for contract in AllocationContract} == {
        "M1",
        "M2",
        "M3",
    }
