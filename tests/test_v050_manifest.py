import hashlib
import json
import math

from expiry_lab.accounting import AllocationContract, contract_payer_shares
from expiry_lab.config import DEFAULT_SCENARIOS, ModelConfig
from expiry_lab.incentives import IncentiveConfig
from expiry_lab.manifest_v050 import (
    V050_BASE_COMMIT,
    build_v050_run_manifest,
    write_v050_run_manifest,
)


def test_manifest_records_lognormal_mean_for_each_scenario():
    manifest = build_v050_run_manifest(seeds=(20261201,))

    for name, scenario in DEFAULT_SCENARIOS.items():
        recorded = manifest["adjudication_delay"][name]
        expected = scenario.median_arbiter_delay_days * math.exp(
            scenario.arbiter_delay_sigma**2 / 2.0
        )

        assert recorded["distribution"] == "lognormal"
        assert math.isclose(
            recorded["expected_mean_days"],
            expected,
            rel_tol=1e-12,
        )
        assert recorded["median_days"] == scenario.median_arbiter_delay_days
        assert recorded["lognormal_sigma"] == scenario.arbiter_delay_sigma


def test_manifest_records_actual_run_dimensions():
    manifest = build_v050_run_manifest(seeds=(20261201,))

    design = manifest["design"]
    assert design["seeds"] == [20261201]
    assert design["scenario_names"] == list(DEFAULT_SCENARIOS)
    assert design["claims_per_replication"] == 5000
    assert design["expected_replication_rows"] == 192
    assert design["expected_summary_rows"] == 192
    assert design["treatments"] == [
        "legacy_v04_reference",
        *(contract.value for contract in AllocationContract),
    ]


def test_manifest_records_custom_config_and_incentive_rate():
    config = ModelConfig(n_claims=123)
    incentives = IncentiveConfig(adjudication_wait_disutility_per_value_unit_day=0.002)

    manifest = build_v050_run_manifest(
        config=config,
        seeds=(20261201,),
        scenario_names=("baseline",),
        incentive_config=incentives,
    )

    assert manifest["model_config"]["n_claims"] == 123
    assert manifest["incentive_config"]["adjudication_wait_disutility_per_value_unit_day"] == 0.002
    assert manifest["design"]["expected_replication_rows"] == 64
    assert manifest["design"]["expected_summary_rows"] == 64


def test_manifest_records_allocation_matrices_from_accounting_source():
    manifest = build_v050_run_manifest(
        seeds=(20261201,),
        scenario_names=("baseline",),
    )
    recorded = manifest["accounting"]["allocation_contracts"]

    for contract in AllocationContract:
        resource_shares, fee_shares = contract_payer_shares(contract)
        entry = recorded[contract.value]

        assert entry["resource_payer_shares"] == json.loads(json.dumps(resource_shares))
        assert entry["fee_payer_shares"] == json.loads(json.dumps(fee_shares))


def test_manifest_records_git_and_source_fingerprints():
    manifest = build_v050_run_manifest(
        seeds=(20261201,),
        scenario_names=("baseline",),
    )

    git = manifest["reproducibility"]["git"]
    source_hashes = manifest["reproducibility"]["source_files_sha256"]

    assert git["specification_base_commit"] == V050_BASE_COMMIT
    assert "working_tree_dirty" in git
    assert "accounting.py" in next(iter(source_hashes)) or any(
        name.endswith("/accounting.py") for name in source_hashes
    )
    assert all(len(value) == 64 for value in source_hashes.values())


def test_writer_hashes_artifacts_and_excludes_manifest(tmp_path):
    csv_path = tmp_path / "replications.csv"
    figure_dir = tmp_path / "figures"
    figure_dir.mkdir()
    figure_path = figure_dir / "diagnostic.png"

    csv_path.write_text("scenario,value\nbaseline,1\n", encoding="utf-8")
    figure_path.write_bytes(b"synthetic-image-bytes")

    manifest = build_v050_run_manifest(
        seeds=(20261201,),
        scenario_names=("baseline",),
    )
    original_manifest_outputs = dict(manifest["outputs"])

    manifest_path = write_v050_run_manifest(manifest, tmp_path)

    assert manifest_path.is_file()
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    hashes = payload["outputs"]["sha256"]

    assert hashes == {
        "figures/diagnostic.png": hashlib.sha256(figure_path.read_bytes()).hexdigest(),
        "replications.csv": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
    }
    assert "run_manifest.json" not in hashes
    assert manifest["outputs"] == original_manifest_outputs


def test_manifest_records_recovery_sponsorship_sensitivity_design():
    from expiry_lab.sensitivity_v050 import DEFAULT_SPONSORSHIP_GRID

    manifest = build_v050_run_manifest(seeds=(20261201,))
    sensitivity = manifest["recovery_sponsorship_sensitivity"]

    assert sensitivity["policy"] == "contestable_recovery"
    assert sensitivity["issuer_sponsorship_grid"] == list(DEFAULT_SPONSORSHIP_GRID)
    assert sensitivity["seeds"] == [20261201]
    assert sensitivity["scenarios"] == list(DEFAULT_SCENARIOS)
    assert sensitivity["expected_replication_rows"] == 60
    assert sensitivity["expected_summary_rows"] == 60
    assert sensitivity["protocol_and_storage_payer"] == "issuer"
    assert sensitivity["renewal_fee_payer"] == "issuer"
    assert sensitivity["holder_payment_delay_burden_share"] == 1.0


def test_manifest_marks_reduced_claim_count_as_custom_or_smoke():
    manifest = build_v050_run_manifest(
        config=ModelConfig(n_claims=250),
        seeds=(20261201, 20261202),
    )

    assert manifest["run_profile"] == "custom_or_smoke"
    assert manifest["design"]["claims_per_replication"] == 250
    assert manifest["recovery_sponsorship_sensitivity"]["expected_replication_rows"] == 120
    assert manifest["recovery_sponsorship_sensitivity"]["expected_summary_rows"] == 60
