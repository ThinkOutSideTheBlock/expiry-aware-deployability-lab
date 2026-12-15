"""P3 recovery-sponsorship sensitivity experiment for v0.5.0."""

from __future__ import annotations

from collections.abc import Iterable
from math import sqrt
from numbers import Integral
from typing import Any

import pandas as pd

from .accounting import recovery_sponsorship_payer_shares
from .config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, LAYERS, ModelConfig
from .experiment_v050 import (
    DEFAULT_V050_SEEDS,
    _prefix_legacy_cost_burden_fields,
)
from .incentives import IncentiveConfig
from .population import generate_population
from .v050 import simulate_v050_sponsorship

DEFAULT_SPONSORSHIP_GRID: tuple[float, ...] = (
    0.0,
    0.25,
    0.50,
    0.75,
    1.0,
)

SENSITIVITY_GROUP_COLUMNS: tuple[str, ...] = (
    "theta",
    "scenario",
    "policy",
    "layer",
)

MONTE_CARLO_Z_95 = 1.96


def _validated_seeds(seeds: Iterable[int]) -> list[int]:
    values: list[int] = []
    for seed in seeds:
        if isinstance(seed, bool) or not isinstance(seed, Integral):
            raise TypeError("Random seeds must be integers")
        values.append(int(seed))

    if not values:
        raise ValueError("At least one random seed is required")
    if len(set(values)) != len(values):
        raise ValueError("Random seeds must be unique")
    return values


def _validated_scenarios(
    scenario_names: Iterable[str] | None,
) -> list[str]:
    values = list(DEFAULT_SCENARIOS if scenario_names is None else scenario_names)
    if not values:
        raise ValueError("At least one scenario is required")
    if len(set(values)) != len(values):
        raise ValueError("Scenario names must be unique")

    unknown = set(values).difference(DEFAULT_SCENARIOS)
    if unknown:
        raise ValueError(f"Unknown scenarios: {sorted(unknown)}")

    return values


def _validated_theta_values(
    theta_values: Iterable[float],
) -> list[float]:
    values: list[float] = []

    for value in theta_values:
        # The public allocation helper performs strict numeric/range checks.
        recovery_sponsorship_payer_shares(value)
        values.append(float(value))

    if not values:
        raise ValueError("At least one sponsorship share is required")
    if len(set(values)) != len(values):
        raise ValueError("Sponsorship shares must be unique")

    return values


def run_v050_sponsorship_sensitivity(
    config: ModelConfig | None = None,
    seeds: Iterable[int] = DEFAULT_V050_SEEDS,
    scenario_names: Iterable[str] | None = None,
    theta_values: Iterable[float] = DEFAULT_SPONSORSHIP_GRID,
    incentive_config: IncentiveConfig | None = None,
) -> pd.DataFrame:
    """Run the P3-only sponsorship sweep with common random populations.

    One Population instance is generated per scenario/seed pair and reused
    across all theta values and four enforcement layers. The policy is fixed
    at ``contestable_recovery``.
    """
    selected_config = config or ModelConfig()
    selected_config.validate()

    seed_values = _validated_seeds(seeds)
    selected_scenarios = _validated_scenarios(scenario_names)
    selected_theta_values = _validated_theta_values(theta_values)
    selected_incentives = incentive_config or IncentiveConfig()
    selected_incentives.validate()

    rows: list[dict[str, Any]] = []

    for scenario_name in selected_scenarios:
        scenario = DEFAULT_SCENARIOS[scenario_name]
        scenario.validate()

        for seed in seed_values:
            # One exogenous population is shared across every theta and layer.
            population = generate_population(
                seed,
                scenario,
                selected_config,
            )

            for theta in selected_theta_values:
                for layer_name in LAYERS:
                    layer = DEFAULT_LAYERS[layer_name]
                    result = simulate_v050_sponsorship(
                        population=population,
                        policy="contestable_recovery",
                        layer=layer,
                        scenario=scenario,
                        config=selected_config,
                        issuer_sponsorship_share=theta,
                        incentive_config=selected_incentives,
                    )
                    _prefix_legacy_cost_burden_fields(result)
                    result["theta"] = theta
                    result["seed"] = seed
                    result["allocation_treatment"] = "recovery_sponsorship_sensitivity"
                    rows.append(result)

    return pd.DataFrame(rows)


def summarise_v050_sponsorship_sensitivity(
    replications: pd.DataFrame,
) -> pd.DataFrame:
    """Summarise sensitivity cells with SD, MCSE, and 95% MC intervals.

    Intervals describe Monte Carlo uncertainty conditional on the specified
    synthetic scenarios. They are not real-world confidence intervals.
    """
    if replications.empty:
        raise ValueError("No sponsorship sensitivity replications to summarise")

    required = {
        *SENSITIVITY_GROUP_COLUMNS,
        "seed",
    }
    missing = required.difference(replications.columns)
    if missing:
        raise ValueError(f"Missing sponsorship sensitivity columns: {sorted(missing)}")

    unique_columns = ["theta", "scenario", "policy", "layer", "seed"]
    if replications.duplicated(unique_columns).any():
        raise ValueError(
            "Each theta/scenario/policy/layer/seed combination must have exactly one replication"
        )

    numeric_columns = [
        column
        for column in replications.select_dtypes(include="number").columns
        if column not in {"seed", "theta"}
    ]

    rows: list[dict[str, Any]] = []

    for group_key, group in replications.groupby(
        list(SENSITIVITY_GROUP_COLUMNS),
        sort=True,
        dropna=False,
    ):
        row: dict[str, Any] = dict(zip(SENSITIVITY_GROUP_COLUMNS, group_key))
        row["n_replications"] = len(group)

        for metric in numeric_columns:
            values = pd.to_numeric(
                group[metric],
                errors="coerce",
            ).dropna()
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

    return pd.DataFrame(rows).sort_values(list(SENSITIVITY_GROUP_COLUMNS)).reset_index(drop=True)


__all__ = [
    "DEFAULT_SPONSORSHIP_GRID",
    "MONTE_CARLO_Z_95",
    "SENSITIVITY_GROUP_COLUMNS",
    "run_v050_sponsorship_sensitivity",
    "summarise_v050_sponsorship_sensitivity",
]
