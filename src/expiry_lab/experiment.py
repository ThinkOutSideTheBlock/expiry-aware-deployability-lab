"""Paired multi-scenario Monte Carlo experiment runner."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from .config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, LAYERS, POLICIES, ModelConfig
from .population import generate_population
from .simulation import simulate


def run_experiment(
    config: ModelConfig | None = None,
    seeds: Iterable[int] = range(10),
    scenario_names: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Run all policy/layer combinations using common random populations."""
    config = config or ModelConfig()
    config.validate()
    selected_scenarios = list(scenario_names or DEFAULT_SCENARIOS.keys())
    seed_values = [int(seed) for seed in seeds]
    rows: list[dict[str, object]] = []

    for scenario_name in selected_scenarios:
        if scenario_name not in DEFAULT_SCENARIOS:
            raise ValueError(f"Unknown scenario: {scenario_name}")
        scenario = DEFAULT_SCENARIOS[scenario_name]
        scenario.validate()

        for seed in seed_values:
            # Common random numbers: one exogenous portfolio is held constant
            # across every policy and enforcement layer in this replication.
            population = generate_population(int(seed), scenario, config)
            for policy in POLICIES:
                for layer_name in LAYERS:
                    result = simulate(
                        population=population,
                        policy=policy,
                        layer=DEFAULT_LAYERS[layer_name],
                        scenario=scenario,
                        config=config,
                    )
                    result["seed"] = int(seed)
                    rows.append(result)

    return pd.DataFrame(rows)


def summarise_experiment(replications: pd.DataFrame) -> pd.DataFrame:
    """Aggregate replications and report Monte Carlo standard deviations."""
    if replications.empty:
        raise ValueError("No replications to summarise")
    numeric_columns = [
        c for c in replications.select_dtypes(include="number").columns.tolist()
        if c != "seed"
    ]
    group_columns = ["scenario", "policy", "layer"]
    means = replications.groupby(group_columns, as_index=False)[numeric_columns].mean()
    stds = (
        replications.groupby(group_columns, as_index=False)[numeric_columns]
        .std(ddof=1)
        .fillna(0.0)
    )
    metric_columns = [c for c in numeric_columns if c != "n_claims"]
    stds = stds[group_columns + metric_columns]
    stds = stds.rename(columns={c: f"{c}_sd" for c in metric_columns})
    return means.merge(stds, on=group_columns, how="left")


PAIRED_CONTRASTS: dict[str, tuple[str, str]] = {
    "contestable_vs_renewable": ("contestable_recovery", "renewable"),
    "contestable_vs_hard_expiry": ("contestable_recovery", "hard_expiry"),
    "renewable_vs_hard_expiry": ("renewable", "hard_expiry"),
    "permanent_vs_contestable": ("permanent", "contestable_recovery"),
}

CONTRAST_METRICS: tuple[str, ...] = (
    "recovery_path_rate_unpaid_at_original_expiry",
    "late_settlement_success_rate",
    "late_settlement_block_rate",
    "resource_cost_per_claim_units",
    "combined_value_exposure_share_of_portfolio",
    "upheld_contestation_within_sla_rate_filed",
)


def paired_contrasts(replications: pd.DataFrame) -> pd.DataFrame:
    """Calculate within-seed, within-layer differences for pre-specified contrasts.

    The first policy in each contrast is subtracted from the second as
    `metric(first) - metric(second)`. Positive values therefore favour the
    first policy only for metrics where higher is preferable; cost and
    exposure metrics must be interpreted with the sign reversed.
    """
    required = {"scenario", "layer", "policy", "seed", *CONTRAST_METRICS}
    missing = required.difference(replications.columns)
    if missing:
        raise ValueError(f"Missing columns for paired contrasts: {sorted(missing)}")

    rows: list[dict[str, object]] = []
    for (scenario, layer), group in replications.groupby(["scenario", "layer"]):
        for contrast_name, (first_policy, second_policy) in PAIRED_CONTRASTS.items():
            first = group[group["policy"] == first_policy].set_index("seed")
            second = group[group["policy"] == second_policy].set_index("seed")
            paired_seeds = first.index.intersection(second.index)
            if len(paired_seeds) == 0:
                continue
            for metric in CONTRAST_METRICS:
                delta = (
                    first.loc[paired_seeds, metric].astype(float)
                    - second.loc[paired_seeds, metric].astype(float)
                )
                rows.append(
                    {
                        "scenario": scenario,
                        "layer": layer,
                        "contrast": contrast_name,
                        "first_policy": first_policy,
                        "second_policy": second_policy,
                        "metric": metric,
                        "n_pairs": int(delta.size),
                        "mean_paired_delta": float(delta.mean()),
                        "sd_paired_delta": float(delta.std(ddof=1)) if delta.size > 1 else 0.0,
                        "min_paired_delta": float(delta.min()),
                        "max_paired_delta": float(delta.max()),
                    }
                )
    return pd.DataFrame(rows)
