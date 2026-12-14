#!/usr/bin/env python3
"""Run the pinned Centrifuge v3.3.0 spoke-side reference fixture and export evidence."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_PROTOCOL_COMMIT = "051718ed55e3db59ed713596441e1dc837b8d461"
EXPECTED_PROTOCOL_TAG = "v3.3.0"
FIXTURE_RELATIVE = Path("test/integration/vaults/V040ReferenceAsyncRedeemLifecycle.t.sol")
PROJECT_FIXTURE = (
    PROJECT_ROOT
    / "experiments/centrifuge-v3.3.0-reference-integration/fixtures/V040ReferenceAsyncRedeemLifecycle.t.sol"
)
OUTPUT_DIR = PROJECT_ROOT / "outputs/v0.4.0-reference-integration"
SOURCE_PATHS = (
    "src/vaults/AsyncVault.sol",
    "src/vaults/AsyncRequestManager.sol",
    "src/vaults/BaseVaults.sol",
    "src/core/spoke/Spoke.sol",
    "src/core/spoke/SpokeHandler.sol",
    "src/core/spoke/SpokeRegistry.sol",
    "src/vaults/libraries/RequestCallbackMessageLib.sol",
    "test/integration/vaults/VaultBaseTest.sol",
    "test/integration/vaults/Redeem.t.sol",
    "test/integration/Integration.t.sol",
    "foundry.toml",
)
TEST_NAME = "testReferenceAsyncRedeemLifecycle"

sys.path.insert(0, str(PROJECT_ROOT / "src"))
from expiry_lab.reference_integration.observations import (
    OBSERVATION_MAP,
    REQUIRED_OBSERVATION_KEYS,
    parse_foundry_observations,
    validate_reference_observations,
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_capture(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
    except OSError as exc:
        return subprocess.CompletedProcess(command, 127, stdout=f"{type(exc).__name__}: {exc}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reference-repo",
        default=os.environ.get(
            "CENTRIFUGE_REPO_DIR",
            str(Path.home() / "centrifuge-v3.3.0-admission-gate-audit"),
        ),
        help="path to the existing Centrifuge v3.3.0 Foundry checkout",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace prior v0.4.0 reference fixture outputs",
    )
    args = parser.parse_args()

    reference_repo = Path(args.reference_repo).expanduser().resolve()
    if not reference_repo.is_dir():
        print(f"ERROR: reference checkout not found: {reference_repo}")
        return 2
    if not PROJECT_FIXTURE.is_file():
        print(f"ERROR: project fixture file not found: {PROJECT_FIXTURE}")
        return 2

    head_result = run_capture(["git", "rev-parse", "HEAD"], reference_repo)
    if head_result.returncode != 0:
        print("ERROR: reference path is not a readable Git checkout")
        print(head_result.stdout)
        return 2
    reference_head = head_result.stdout.strip()
    if reference_head != EXPECTED_PROTOCOL_COMMIT:
        print("ERROR: wrong Centrifuge source pin")
        print(f"Expected: {EXPECTED_PROTOCOL_COMMIT}")
        print(f"Found:    {reference_head}")
        print("No checkout, fetch, reset, or source modification was attempted.")
        return 2

    missing = [p for p in SOURCE_PATHS if not (reference_repo / p).is_file()]
    if missing:
        print("ERROR: required pinned reference files are missing:")
        for item in missing:
            print(f"  - {item}")
        return 2

    source_status = run_capture(["git", "status", "--porcelain", "--", *SOURCE_PATHS], reference_repo)
    if source_status.returncode != 0:
        print("ERROR: could not inspect the pinned source working tree")
        print(source_status.stdout)
        return 2
    if source_status.stdout.strip():
        print("ERROR: reference source/config files have local modifications")
        print(source_status.stdout)
        print("Restore or separately review these files; the runner will not reset them.")
        return 2

    forge_version = run_capture(["forge", "--version"], reference_repo)
    if forge_version.returncode != 0:
        print("ERROR: Foundry `forge` is not available")
        print(forge_version.stdout)
        return 2

    output_files = (
        OUTPUT_DIR / "forge_reference_fixture.log",
        OUTPUT_DIR / "reference_observations.json",
        OUTPUT_DIR / "reference_trace.csv",
        OUTPUT_DIR / "run_manifest.json",
    )
    existing = [p for p in output_files if p.exists()]
    if existing and not args.overwrite:
        print("ERROR: refusing to overwrite prior reference fixture outputs:")
        for path in existing:
            print(f"  {path.relative_to(PROJECT_ROOT)}")
        print("Use --overwrite only when you deliberately want a fresh run.")
        return 2
    if existing and args.overwrite:
        print("Explicit --overwrite supplied; removing prior reference outputs first.")
        for path in existing:
            path.unlink()

    target_fixture = reference_repo / FIXTURE_RELATIVE
    if target_fixture.exists():
        print(f"ERROR: temporary fixture already exists; refusing to overwrite: {target_fixture}")
        return 2

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    command = [
        "forge",
        "test",
        "--match-path",
        FIXTURE_RELATIVE.as_posix(),
        "--match-test",
        TEST_NAME,
        "-vv",
    ]
    try:
        shutil.copy2(PROJECT_FIXTURE, target_fixture)
        print(f"Reference checkout: {reference_repo}")
        print(f"Protocol commit:    {reference_head}")
        print(f"Foundry:            {forge_version.stdout.strip()}")
        print("Temporary fixture installed; running deterministic Foundry test...")
        execution = run_capture(command, reference_repo)
    finally:
        target_fixture.unlink(missing_ok=True)

    log_path = output_files[0]
    log_path.write_text(execution.stdout, encoding="utf-8")
    print(execution.stdout)
    if execution.returncode != 0:
        print(f"ERROR: forge test failed with exit code {execution.returncode}")
        print("The temporary test file has been removed. No upstream source file was changed.")
        return execution.returncode or 1

    if TEST_NAME not in execution.stdout or not re.search(r"\b1 passed\b", execution.stdout):
        print("ERROR: Foundry output did not confirm exactly one passing fixture test")
        return 1

    try:
        observations = parse_foundry_observations(execution.stdout)
    except (TypeError, ValueError) as exc:
        print(f"ERROR: could not parse fixture observations: {exc}")
        return 1

    failures = validate_reference_observations(observations)
    if failures:
        print("ERROR: reference fixture invariant validation failed:")
        for failure in failures:
            print(f"  - {failure}")
        return 1

    unknown_map_keys = set(observations) - set(OBSERVATION_MAP)
    missing_map_keys = set(REQUIRED_OBSERVATION_KEYS) - set(OBSERVATION_MAP)
    if unknown_map_keys or missing_map_keys:
        print("ERROR: observation mapping does not cover fixture observations")
        return 1

    normalised_rows = []
    for sequence, key in enumerate(REQUIRED_OBSERVATION_KEYS, start=1):
        mapping = OBSERVATION_MAP[key]
        normalised_rows.append(
            {
                "sequence": sequence,
                "phase": mapping["phase"],
                "observation_key": key,
                "raw_value": observations[key],
                "unit": mapping["unit"],
                "reference_surface": mapping["reference_surface"],
                "project_fact": mapping["project_fact"],
                "project_system": mapping["project_system"],
            }
        )

    observation_path = output_files[1]
    observation_path.write_text(
        json.dumps(
            {
                "protocol_tag": EXPECTED_PROTOCOL_TAG,
                "protocol_commit": EXPECTED_PROTOCOL_COMMIT,
                "fixture_amount_base_units": 100_000_000,
                "observations": observations,
                "normalized_reference_facts": normalised_rows,
                "validation": "PASS",
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    with output_files[2].open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(normalised_rows[0]))
        writer.writeheader()
        writer.writerows(normalised_rows)

    source_hashes = {
        path: sha256_file(reference_repo / path)
        for path in SOURCE_PATHS
    }
    source_hashes["test/integration/vaults/V040ReferenceAsyncRedeemLifecycle.t.sol"] = sha256_file(PROJECT_FIXTURE)
    manifest = {
        "schema_version": "0.1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "experiment": "v0.4.0 Centrifuge v3.3.0 spoke-side async redeem reference fixture",
        "protocol": {
            "repository": "https://github.com/centrifuge/protocol",
            "tag": EXPECTED_PROTOCOL_TAG,
            "commit": EXPECTED_PROTOCOL_COMMIT,
            "local_checkout_path": "intentionally not recorded",
        },
        "environment": {
            "forge_version": forge_version.stdout.strip(),
            "solidity_version_from_foundry_config": "0.8.28",
            "python_version": sys.version.split()[0],
        },
        "execution": {
            "command": command,
            "test_name": TEST_NAME,
            "forge_exit_code": execution.returncode,
            "result": "PASS",
            "fixture_injected_temporarily": True,
            "fixture_removed_after_execution": not target_fixture.exists(),
            "hub_side_execution": "simulated by MockCentrifugeChainDirect; not a real two-chain fork",
            "outbound_transport": "MockAdapter test harness",
        },
        "fixture": {
            "path": "experiments/centrifuge-v3.3.0-reference-integration/fixtures/V040ReferenceAsyncRedeemLifecycle.t.sol",
            "amount_base_units": 100_000_000,
            "observation_keys": list(REQUIRED_OBSERVATION_KEYS),
        },
        "observations": observations,
        "validation": {
            "observation_invariants": "PASS",
            "normalized_mapping_coverage": "PASS",
            "foundry_log_sha256": sha256_file(log_path),
        },
        "source_sha256": source_hashes,
    }
    output_files[3].write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print("===== REFERENCE FIXTURE OBSERVATIONS =====")
    for key in REQUIRED_OBSERVATION_KEYS:
        print(f"PASS {key} = {observations[key]}")
    print("===== EVIDENCE OUTPUTS =====")
    for path in output_files:
        print(path.relative_to(PROJECT_ROOT))
    print("OVERALL RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
