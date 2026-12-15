"""Paired v0.5.0 economic experiment runner.

For each scenario/seed pair, one synthetic population is generated and reused
across the legacy reference, M1, M2, and M3 treatments, all policies, and all
enforcement layers. The historical experiment runner is not modified.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from .accounting import AllocationContract
from .config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, LAYERS, POLICIES, ModelConfig
from .incentives import IncentiveConfig
from .population import generate_population
from .simulation import simulate
from .v050 import simulate_v050

DEFAULT_V050_SEEDS: tuple[int, ...] = tuple(range(20261201, 20261231))
V050_TREATMENTS: tuple[str, ...] = (
    "legacy_v04_reference",
    *(contract.value for contract in AllocationContract),
)




LEGACY_COST_BURDEN_FIELDS: tuple[str, ...] = (
    "protocol_cost_units",
    "renewal_cost_units",
    "holder_contestation_cost_units",
    "archive_storage_cost_units",
    "evidence_retrieval_cost_units",
    "adjudication_cost_units",
    "delay_cost_units",
    "total_resource_cost_units",
    "resource_cost_per_claim_units",
    "issuer_private_cost_proxy_units",
    "holder_private_burden_proxy_units",
    "archive_operator_cost_proxy_units",
)


def _prefix_legacy_cost_burden_fields(
    result: dict[str, object],
) -> dict[str, object]:
    """Label v0.4 accounting fields explicitly in v0.5 exports."""
    for field in LEGACY_COST_BURDEN_FIELDS:
        if field in result:
            result[f"legacy_{field}"] = result.pop(field)
    return result

def run_v050_experiment(
    config: ModelConfig | None = None,
    seeds: Iterable[int] = DEFAULT_V050_SEEDS,
    scenario_names: Iterable[str] | None = None,
    incentive_config: IncentiveConfig | None = None,
) -> pd.DataFrame:
    """Run the v0.5 treatment matrix using common random populations.

    The legacy reference uses the unchanged v0.4 simulate() decision path.
    M1, M2, and M3 use simulate_v050() and the v0.5 allocation/incentive model.

    One Population instance is generated per scenario/seed and reused across
    every treatment, policy, and enforcement layer in that replication.
    """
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

    rows: list[dict[str, object]] = []

    for scenario_name in selected_scenarios:
        scenario = DEFAULT_SCENARIOS[scenario_name]
        scenario.validate()

        for seed in seed_values:
            # One exogenous population is shared by every treatment in this
            # scenario/seed replication. No treatment-specific RNG is created.
            population = generate_population(seed, scenario, selected_config)

            for policy in POLICIES:
                for layer_name in LAYERS:
                    layer = DEFAULT_LAYERS[layer_name]

                    # Historical descriptive bridge. This call does not pass
                    # v0.5 overrides and therefore retains the v0.4 decision path.
                    legacy_result = simulate(
                        population=population,
                        policy=policy,
                        layer=layer,
                        scenario=scenario,
                        config=selected_config,
                    )
                    _prefix_legacy_cost_burden_fields(legacy_result)
                    legacy_result["allocation_treatment"] = "legacy_v04_reference"
                    legacy_result["seed"] = seed
                    rows.append(legacy_result)

                    # Contract treatments reuse the exact same population and
                    # its issuer/holder decision uniforms.
                    for contract in AllocationContract:
                        result = simulate_v050(
                            population=population,
                            policy=policy,
                            layer=layer,
                            scenario=scenario,
                            config=selected_config,
                            contract=contract,
                            incentive_config=incentive_config,
                        )
                        _prefix_legacy_cost_burden_fields(result)
                        result["allocation_treatment"] = contract.value
                        result["seed"] = seed
                        rows.append(result)

    return pd.DataFrame(rows)


__all__ = [
    "DEFAULT_V050_SEEDS",
    "V050_TREATMENTS",
    "run_v050_experiment",
]
