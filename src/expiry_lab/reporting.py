"""CSV and figure output for experiment artefacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import pandas as pd


def write_outputs(
    replications: pd.DataFrame,
    summary: pd.DataFrame,
    output_dir: Path,
    contrasts: pd.DataFrame | None = None,
    manifest: dict[str, Any] | None = None,
    retention_sensitivity_replications: pd.DataFrame | None = None,
    retention_sensitivity_summary: pd.DataFrame | None = None,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    replications.to_csv(output_dir / "replications.csv", index=False)
    summary.to_csv(output_dir / "summary.csv", index=False)
    if contrasts is not None:
        contrasts.to_csv(output_dir / "paired_contrasts.csv", index=False)
    if manifest is not None:
        with (output_dir / "run_manifest.json").open("w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
    if retention_sensitivity_replications is not None:
        retention_sensitivity_replications.to_csv(
            output_dir / "retention_sensitivity_replications.csv", index=False
        )
    if retention_sensitivity_summary is not None:
        retention_sensitivity_summary.to_csv(
            output_dir / "retention_sensitivity_summary.csv", index=False
        )
        _plot_retention_recovery(
            retention_sensitivity_summary,
            output_dir / "retention_sensitivity_recovery.png",
        )
        _plot_retention_evidence(
            retention_sensitivity_summary,
            output_dir / "retention_sensitivity_evidence.png",
        )
        _plot_retention_late_settlement(
            retention_sensitivity_summary,
            output_dir / "retention_sensitivity_late_settlement.png",
        )
    _plot_cost_recovery(summary, output_dir / "cost_recovery_tradeoff.png")
    _plot_layer_bypass(summary, output_dir / "bypass_by_layer.png")


def _plot_cost_recovery(summary: pd.DataFrame, path: Path) -> None:
    available = list(summary["scenario"].drop_duplicates())
    selected = "baseline" if "baseline" in available else available[0]
    baseline = summary[summary["scenario"] == selected].copy()
    grouped = baseline.groupby("policy").agg(
        mean_cost=("resource_cost_per_claim_units", "mean"),
        min_cost=("resource_cost_per_claim_units", "min"),
        max_cost=("resource_cost_per_claim_units", "max"),
        recovery_path_rate=("recovery_path_rate_unpaid_at_original_expiry", "mean"),
    )
    fig, ax = plt.subplots(figsize=(9, 5.8))
    for policy, row in grouped.iterrows():
        ax.errorbar(
            row["mean_cost"],
            row["recovery_path_rate"],
            xerr=[[row["mean_cost"] - row["min_cost"]],
                  [row["max_cost"] - row["mean_cost"]]],
            fmt="o",
            markersize=8,
            capsize=4,
        )
        ax.annotate(
            policy.replace("_", " "),
            (row["mean_cost"], row["recovery_path_rate"]),
            xytext=(7, 6),
            textcoords="offset points",
            fontsize=9,
        )
    ax.set_title(
        f"{selected.replace('_', ' ').title()}: recovery-path availability vs cost "
        "(horizontal bars = layer range)"
    )
    ax.set_xlabel("Mean resource cost per claim across enforcement layers (relative units)")
    ax.set_ylabel("Recovery-path rate among claims unpaid at expiry")
    ax.set_ylim(-0.06, 1.08)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def _plot_layer_bypass(summary: pd.DataFrame, path: Path) -> None:
    available = list(summary["scenario"].drop_duplicates())
    selected = "baseline" if "baseline" in available else available[0]
    baseline = summary[summary["scenario"] == selected].copy()
    policies = list(baseline["policy"].drop_duplicates())
    layers = list(baseline["layer"].drop_duplicates())
    fig, ax = plt.subplots(figsize=(10, 5.5))
    width = 0.8 / max(len(layers), 1)
    positions = list(range(len(policies)))
    for index, layer in enumerate(layers):
        subset = baseline[baseline["layer"] == layer].set_index("policy").reindex(policies)
        x = [p + index * width for p in positions]
        ax.bar(
            x,
            subset["unauthorised_bypass_rate_direct_attempts"],
            width=width,
            label=layer,
        )
    ax.set_title(
        f"{selected.replace('_', ' ').title()}: unauthorised acceptance after direct attempts"
    )
    ax.set_ylabel("Rate among direct attempts")
    ax.set_xticks([p + width * (len(layers) - 1) / 2 for p in positions])
    ax.set_xticklabels(policies, rotation=12, ha="right")
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def _plot_retention_recovery(summary: pd.DataFrame, path: Path) -> None:
    # Enforcement placement does not change P3 eligibility or contestation
    # mechanics. Aggregate over layers to avoid four exactly overlapping lines.
    grouped = summary.groupby("retention_days", as_index=False)[
        "recovery_path_rate_unpaid_at_original_expiry"
    ].mean()
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    ax.plot(
        grouped["retention_days"],
        grouped["recovery_path_rate_unpaid_at_original_expiry"],
        marker="o",
    )
    ax.set_title("Archive stress: recovery-path availability vs evidence retention")
    ax.set_xlabel("Evidence-retention cap after operational expiry (days)")
    ax.set_ylabel("Recovery-path rate among claims unpaid at expiry")
    ax.set_ylim(-0.03, 1.03)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def _plot_retention_evidence(summary: pd.DataFrame, path: Path) -> None:
    grouped = summary.groupby("retention_days", as_index=False)[
        "evidence_retrieval_rate_disputes"
    ].mean()
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    ax.plot(
        grouped["retention_days"],
        grouped["evidence_retrieval_rate_disputes"],
        marker="o",
    )
    ax.set_title("Archive stress: evidence retrieval vs retention horizon")
    ax.set_xlabel("Evidence-retention cap after operational expiry (days)")
    ax.set_ylabel("Evidence retrieval rate among filed disputes")
    ax.set_ylim(-0.03, 1.03)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def _plot_retention_late_settlement(summary: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for layer, group in summary.groupby("layer"):
        ordered = group.sort_values("retention_days")
        ax.plot(
            ordered["retention_days"],
            ordered["late_settlement_success_rate"],
            marker="o",
            label=layer,
        )
    ax.set_title("Archive stress: late-settlement success by enforcement layer")
    ax.set_xlabel("Evidence-retention cap after operational expiry (days)")
    ax.set_ylabel("Late-settlement success rate")
    ax.set_ylim(-0.03, 1.03)
    ax.grid(True, alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)
