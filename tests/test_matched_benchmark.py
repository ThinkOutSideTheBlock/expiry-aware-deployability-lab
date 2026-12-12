"""Tests for the matched-input v0.3.0 benchmark harness."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from expiry_lab.benchmark import (
    run_matched_benchmark,
    summarise_matched_benchmark,
    write_matched_outputs,
)
from expiry_lab.config import ModelConfig


def test_matched_benchmark_replays_shared_p3_inputs_exactly() -> None:
    rows = run_matched_benchmark(
        config=ModelConfig(n_claims=48),
        seeds=(20261119, 20261120),
        scenario_names=("baseline", "archive_stress"),
        claims_per_cell=16,
    )

    assert len(rows) == 64
    assert rows["cash_fact_match"].all()
    assert rows["renewal_effective_match"].all()
    assert rows["recovery_case_expectation_match"].all()
    assert (rows["reconciliation_status"] == "consistent").all()
    assert (rows["event_pending_events"] == 0).all()
    assert rows.loc[
        rows["operation_parity_eligible"], "operation_permission_match"
    ].all()
    assert rows.loc[
        rows["evidence_parity_eligible"], "evidence_retrieval_match"
    ].all()
    assert rows.loc[
        rows["decision_parity_eligible"], "decision_outcome_match"
    ].all()


def test_matched_benchmark_is_reproducible_for_same_inputs() -> None:
    kwargs = {
        "config": ModelConfig(n_claims=32),
        "seeds": (20261119,),
        "scenario_names": ("baseline",),
        "claims_per_cell": 12,
    }
    first = run_matched_benchmark(**kwargs)
    second = run_matched_benchmark(**kwargs)
    pd.testing.assert_frame_equal(first, second)


def test_summary_reports_predeclared_exclusions() -> None:
    rows = run_matched_benchmark(
        config=ModelConfig(n_claims=40),
        seeds=(20261119,),
        scenario_names=("late_settlement",),
        claims_per_cell=20,
    )
    summary = summarise_matched_benchmark(rows)
    overall = summary.loc[summary["scenario"] == "overall"].iloc[0]
    assert overall["n_traces"] == 20
    assert "adjudication_timing_excluded_n" in summary.columns
    assert "operation_permission_eligible_n" in summary.columns


def test_writer_records_provenance_and_refuses_accidental_overwrite(tmp_path) -> None:
    config = ModelConfig(n_claims=32)
    seeds = (20261119,)
    scenarios = ("baseline",)
    rows = run_matched_benchmark(
        config=config,
        seeds=seeds,
        scenario_names=scenarios,
        claims_per_cell=8,
    )
    paths = write_matched_outputs(
        rows,
        str(tmp_path),
        config=config,
        seeds=seeds,
        scenario_names=scenarios,
        claims_per_cell=8,
        source_commit="test-commit",
    )
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_git_commit"] == "test-commit"
    assert manifest["source_worktree_dirty"] in (True, False, None)
    assert manifest["source_branch"]
    assert manifest["source_file_sha256"]
    assert "src/expiry_lab/benchmark/matched.py" in manifest["source_file_sha256"]
    assert all(len(value) == 64 for value in manifest["source_file_sha256"].values())
    assert pd.read_csv(paths["claims"]).shape[0] == 8
    with pytest.raises(FileExistsError):
        write_matched_outputs(
            rows,
            str(tmp_path),
            config=config,
            seeds=seeds,
            scenario_names=scenarios,
            claims_per_cell=8,
            source_commit="test-commit",
        )
