#!/usr/bin/env python3
"""Run pinned Centrifuge v3.3.0 deposit/redeem cancellation and callback fixtures."""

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
FIXTURE_RELATIVE = Path("test/integration/vaults/V040ReferenceCancellationCallbacks.t.sol")
PROJECT_FIXTURE = (
    PROJECT_ROOT
    / "experiments/centrifuge-v3.3.0-reference-integration/fixtures/"
    "V040ReferenceCancellationCallbacks.t.sol"
)
OUTPUT_DIR = PROJECT_ROOT / "outputs/v0.4.0-reference-integration/cancellation"
SOURCE_PATHS = (
    "src/vaults/AsyncVault.sol",
    "src/vaults/BaseVaults.sol",
    "src/vaults/AsyncRequestManager.sol",
    "src/vaults/interfaces/IVaultManagers.sol",
    "src/vaults/libraries/RequestMessageLib.sol",
    "src/vaults/libraries/RequestCallbackMessageLib.sol",
    "src/core/spoke/Spoke.sol",
    "src/core/spoke/SpokeHandler.sol",
    "src/core/spoke/SpokeRegistry.sol",
    "test/integration/vaults/VaultBaseTest.sol",
    "test/integration/vaults/Deposit.t.sol",
    "test/integration/vaults/Redeem.t.sol",
    "test/integration/Integration.t.sol",
    "foundry.toml",
)
TEST_NAMES = (
    "testReferenceDepositCancellationLifecycle",
    "testReferenceRedeemCancellationLifecycle",
)

sys.path.insert(0, str(PROJECT_ROOT / "src"))
from expiry_lab.reference_integration.cancellation import (
    CANCELLATION_OBSERVATION_MAP,
    REQUIRED_CANCELLATION_OBSERVATION_KEYS,
    parse_cancellation_observations,
    validate_cancellation_observations,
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
        help="existing Centrifuge v3.3.0 Foundry checkout",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace previous cancellation fixture artifacts",
    )
    args = parser.parse_args()

    reference_repo = Path(args.reference_repo).expanduser().resolve()
    if not reference_repo.is_dir():
        print(f"ERROR: reference checkout not found: {reference_repo}")
        return 2
    if not PROJECT_FIXTURE.is_file():
        print(f"ERROR: project fixture not found: {PROJECT_FIXTURE}")
        return 2

    head = run_capture(["git", "rev-parse", "HEAD"], reference_repo)
    if head.returncode != 0 or head.stdout.strip() != EXPECTED_PROTOCOL_COMMIT:
        print("ERROR: reference checkout is not at the pinned Centrifuge v3.3.0 commit")
        print(f"Expected: {EXPECTED_PROTOCOL_COMMIT}")
        print(f"Found:    {head.stdout.strip()}")
        return 2

    missing = [path for path in SOURCE_PATHS if not (reference_repo / path).is_file()]
    if missing:
        print("ERROR: required pinned source files are missing:")
        for path in missing:
            print(f"  - {path}")
        return 2

    source_status = run_capture(
        ["git", "status", "--porcelain", "--", *SOURCE_PATHS], reference_repo
    )
    if source_status.returncode != 0 or source_status.stdout.strip():
        print("ERROR: pinned reference source/config files have local modifications")
        print(source_status.stdout)
        return 2

    forge_version = run_capture(["forge", "--version"], reference_repo)
    if forge_version.returncode != 0:
        print("ERROR: Foundry forge is unavailable")
        print(forge_version.stdout)
        return 2

    output_files = (
        OUTPUT_DIR / "forge_cancellation_callbacks.log",
        OUTPUT_DIR / "cancellation_observations.json",
        OUTPUT_DIR / "cancellation_trace.csv",
        OUTPUT_DIR / "cancellation_run_manifest.json",
    )
    existing = [path for path in output_files if path.exists()]
    if existing and not args.overwrite:
        print("ERROR: refusing to overwrite previous cancellation artifacts:")
        for path in existing:
            print(f"  {path.relative_to(PROJECT_ROOT)}")
        print("Use --overwrite only when you deliberately want a fresh run.")
        return 2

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
        "testReference",
        "-vv",
    ]
    try:
        shutil.copy2(PROJECT_FIXTURE, target_fixture)
        print(f"Reference checkout: {reference_repo}")
        print(f"Protocol commit: {EXPECTED_PROTOCOL_COMMIT}")
        print(f"Foundry: {forge_version.stdout.strip()}")
        print("Temporary cancellation fixture installed; running two Foundry tests...")
        execution = run_capture(command, reference_repo)
    finally:
        target_fixture.unlink(missing_ok=True)

    log_path = output_files[0]
    log_path.write_text(execution.stdout, encoding="utf-8")
    print(execution.stdout)
    if execution.returncode != 0:
        print(f"ERROR: forge test returned {execution.returncode}")
        return execution.returncode or 1
    if not re.search(r"\b2 passed\b", execution.stdout):
        print("ERROR: Foundry output did not confirm exactly two passing tests")
        return 1

    try:
        observations = parse_cancellation_observations(execution.stdout)
    except (TypeError, ValueError) as exc:
        print(f"ERROR: could not parse cancellation observations: {exc}")
        return 1
    failures = validate_cancellation_observations(observations)
    if failures:
        print("ERROR: cancellation observation validation failed:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    if set(observations) != set(REQUIRED_CANCELLATION_OBSERVATION_KEYS):
        print("ERROR: cancellation observation key set mismatch")
        return 1

    rows = []
    for sequence, key in enumerate(REQUIRED_CANCELLATION_OBSERVATION_KEYS, start=1):
        row = {
            "sequence": sequence,
            "phase": CANCELLATION_OBSERVATION_MAP[key]["phase"],
            "observation_key": key,
            "raw_value": observations[key],
            "unit": CANCELLATION_OBSERVATION_MAP[key]["unit"],
            "reference_surface": CANCELLATION_OBSERVATION_MAP[key]["reference_surface"],
        }
        rows.append(row)

    output_files[1].write_text(
        json.dumps(
            {
                "protocol_tag": EXPECTED_PROTOCOL_TAG,
                "protocol_commit": EXPECTED_PROTOCOL_COMMIT,
                "fixture_amount_base_units": 100_000_000,
                "observations": observations,
                "normalized_reference_facts": rows,
                "validation": "PASS",
            },
            indent=2,
            sort_keys=True,
        ) + "\n",
        encoding="utf-8",
    )
    with output_files[2].open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    source_hashes = {path: sha256_file(reference_repo / path) for path in SOURCE_PATHS}
    source_hashes[FIXTURE_RELATIVE.as_posix()] = sha256_file(PROJECT_FIXTURE)
    manifest = {
        "schema_version": "0.1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "experiment": "Centrifuge v3.3.0 deposit/redeem cancellation callback reference fixture",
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
            "test_names": list(TEST_NAMES),
            "forge_exit_code": execution.returncode,
            "result": "PASS",
            "fixture_injected_temporarily": True,
            "fixture_removed_after_execution": not target_fixture.exists(),
            "hub_callback_delivery": (
                "MockCentrifugeChainDirect invokes the real "
                "SpokeHandler.requestCallback path"
            ),
            "outbound_transport": "MockAdapter test harness",
            "not_claimed": [
                "live adapters",
                "two-chain fork",
                "production security",
                "legal receivable assignment",
            ],
        },
        "fixture": {
            "project_path": (
                "experiments/centrifuge-v3.3.0-reference-integration/fixtures/"
                "V040ReferenceCancellationCallbacks.t.sol"
            ),
            "amount_base_units": 100_000_000,
            "observation_keys": list(REQUIRED_CANCELLATION_OBSERVATION_KEYS),
        },
        "observations": observations,
        "validation": {
            "observation_invariants": "PASS",
            "foundry_log_sha256": sha256_file(log_path),
        },
        "source_sha256": source_hashes,
    }
    output_files[3].write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    print("===== CANCELLATION OBSERVATIONS =====")
    for key in REQUIRED_CANCELLATION_OBSERVATION_KEYS:
        print(f"PASS {key} = {observations[key]}")
    print("===== EVIDENCE OUTPUTS =====")
    for path in output_files:
        print(path.relative_to(PROJECT_ROOT))
    print("OVERALL RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
