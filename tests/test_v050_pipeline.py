import hashlib
import json

import pytest

from expiry_lab.config import ModelConfig
from expiry_lab.pipeline_v050 import run_v050_pipeline


def test_pipeline_writes_smoke_artifacts_and_verified_manifest(tmp_path):
    output_dir = tmp_path / "v050-smoke-output"

    result = run_v050_pipeline(
        config=ModelConfig(n_claims=100),
        seeds=(20261201, 20261202),
        scenario_names=("baseline",),
        output_dir=output_dir,
    )

    assert result["status"] == "PASS"
    assert result["manifest_hashes_verified"] is True
    assert result["dimensions"] == {
        "main_replications": 128,
        "main_summary": 64,
        "paired_contrasts": 256,
        "sensitivity_replications": 40,
        "sensitivity_summary": 20,
    }

    expected_files = {
        "main_replications.csv",
        "main_summary.csv",
        "main_paired_contrasts.csv",
        "sponsorship_sensitivity_replications.csv",
        "sponsorship_sensitivity_summary.csv",
        "validation_summary.json",
        "paired_contrast_diagnostics.csv",
        "pareto_cell_diagnostics.csv",
        "sponsorship_theta_monotonicity.csv",
        "treatment_metric_ranges.csv",
        "results_interpretation.json",
        "report.md",
        "run_manifest.json",
    }
    actual_files = {
        path.relative_to(output_dir).as_posix() for path in output_dir.rglob("*") if path.is_file()
    }

    assert expected_files.issubset(actual_files)
    assert len(list((output_dir / "figures").glob("*.png"))) == 4

    manifest_path = output_dir / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    hashes = manifest["outputs"]["sha256"]

    assert "run_manifest.json" not in hashes
    assert set(hashes) == actual_files.difference({"run_manifest.json"})

    for relative_path, expected_hash in hashes.items():
        actual_hash = hashlib.sha256((output_dir / relative_path).read_bytes()).hexdigest()
        assert actual_hash == expected_hash

    validation = json.loads((output_dir / "validation_summary.json").read_text(encoding="utf-8"))
    assert validation["status"] == "PASS"
    assert validation["actual_counts"] == result["dimensions"]

    report = (output_dir / "report.md").read_text(encoding="utf-8")
    assert "not real-world confidence intervals" in report
    assert "No weighted cross-policy score or single aggregate winner" in report
    assert "## Results interpretation" in report
    assert "zero-pair cells remain undefined" in report
    assert "Descriptive Pareto check" in report


def test_pipeline_refuses_to_overwrite_an_existing_output_directory(tmp_path):
    output_dir = tmp_path / "existing-output"
    output_dir.mkdir()
    marker = output_dir / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        run_v050_pipeline(
            config=ModelConfig(n_claims=10),
            seeds=(1,),
            scenario_names=("baseline",),
            output_dir=output_dir,
        )

    assert marker.read_text(encoding="utf-8") == "preserve"
