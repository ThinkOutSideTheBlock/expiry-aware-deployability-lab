"""One-factor sensitivity experiments for evidence-retention horizons."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

import pandas as pd

from .config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, LAYERS, ModelConfig
from .population import generate_population
from .simulation import simulate

RETENTION_METRICS: tuple[str, ...] = (
    "n_disputes_filed",
    "evidence_retrieval_rate_disputes",
    "dispute_upheld_rate_filed",
    "recovery_path_rate_unpaid_at_original_expiry",
    "upheld_contestation_within_sla_rate_filed",
    "late_settlement_success_rate",
    "resource_cost_per_claim_units",
)

DEFAULT_RETENTION_GRID: tuple[int, ...] = (0, 5, 10, 15, 20, 30, 45, 60)


def run_retention_sensitivity(
    config: ModelConfig | None = None,
    seeds: Iterable[int] = range(10),
    retention_days: Iterable[int] = DEFAULT_RETENTION_GRID,
) -> pd.DataFrame:
    """Vary archive-retention cap under Archive Stress for P3 only.

    The synthetic portfolio is generated once per seed and reused at every
    retention level and enforcement layer. This common-random-number design
    isolates the retention parameter from unrelated portfolio variation.
    Agent choices are allowed to respond to the announced retention horizon,
    because expected evidence availability is part of the holder's decision.
    """
    config = config or ModelConfig()
    config.validate()
    scenario_base = DEFAULT_SCENARIOS["archive_stress"]
    retention_values = sorted({int(value) for value in retention_days})
    if not retention_values:
        raise ValueError("retention_days must contain at least one value")
    if any(value < 0 for value in retention_values):
        raise ValueError("retention days cannot be negative")

    rows: list[dict[str, object]] = []
    for seed in [int(value) for value in seeds]:
        population = generate_population(seed, scenario_base, config)
        for horizon in retention_values:
            scenario = replace(
                scenario_base,
                evidence_retention_days=horizon,
            )
            scenario.validate()
            for layer_name in LAYERS:
                result = simulate(
                    population=population,
                    policy="contestable_recovery",
                    layer=DEFAULT_LAYERS[layer_name],
                    scenario=scenario,
                    config=config,
                )
                result["seed"] = seed
                result["retention_days"] = horizon
                rows.append(result)
    return pd.DataFrame(rows)


def summarise_retention_sensitivity(replications: pd.DataFrame) -> pd.DataFrame:
    """Aggregate sensitivity replications and retain Monte Carlo dispersion."""
    required = {"retention_days", "layer", *RETENTION_METRICS}
    missing = required.difference(replications.columns)
    if missing:
        raise ValueError(f"Missing columns for retention sensitivity: {sorted(missing)}")
    if replications.empty:
        raise ValueError("No sensitivity replications to summarise")

    group_columns = ["retention_days", "layer"]
    means = replications.groupby(group_columns, as_index=False)[list(RETENTION_METRICS)].mean()
    stds = (
        replications.groupby(group_columns, as_index=False)[list(RETENTION_METRICS)]
        .std(ddof=1)
        .fillna(0.0)
        .rename(columns={metric: f"{metric}_sd" for metric in RETENTION_METRICS})
    )
    return means.merge(stds, on=group_columns, how="left").sort_values(
        ["retention_days", "layer"]
    )
