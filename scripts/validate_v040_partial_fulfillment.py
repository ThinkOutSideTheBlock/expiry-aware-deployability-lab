#!/usr/bin/env python3
"""Validate generated v0.4.0 partial-fulfillment fixture artifacts."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from expiry_lab.reference_integration.partial_fulfillment import (
    REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS,
    validate_partial_fulfillment_observations,
)

OUTPUT_DIR = PROJECT_ROOT / "outputs/v0.4.0-reference-integration/partial_fulfillment"
EXPECTED_PROTOCOL_COMMIT = "051718ed55e3db59ed713596441e1dc837b8d461"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    required = (
        OUTPUT_DIR / "forge_partial_fulfillment.log",
        OUTPUT_DIR / "partial_fulfillment_observations.json",
        OUTPUT_DIR / "partial_fulfillment_trace.csv",
        OUTPUT_DIR / "partial_fulfillment_run_manifest.json",
    )
    missing = [path for path in required if not path.is_file() or path.stat().st_size == 0]
    if missing:
        print("FAIL missing/empty partial-fulfillment artifacts:")
        for path in missing:
            print(f"  {path}")
        return 1

    try:
        payload = json.loads(required[1].read_text(encoding="utf-8"))
        manifest = json.loads(required[3].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL invalid JSON artifact: {exc}")
        return 1

    if payload.get("protocol_commit") != EXPECTED_PROTOCOL_COMMIT:
        print("FAIL observation protocol commit mismatch")
        return 1
    if manifest.get("protocol", {}).get("commit") != EXPECTED_PROTOCOL_COMMIT:
        print("FAIL manifest protocol commit mismatch")
        return 1
    if manifest.get("execution", {}).get("result") != "PASS":
        print("FAIL manifest does not record a passing Foundry run")
        return 1
    if manifest.get("execution", {}).get("fixture_removed_after_execution") is not True:
        print("FAIL temporary upstream fixture was not confirmed removed")
        return 1
    if manifest.get("execution", {}).get("test_names") != [
        "testReferencePartialDepositLifecycle",
        "testReferencePartialRedeemLifecycle",
    ]:
        print("FAIL manifest test-name contract mismatch")
        return 1

    observations = payload.get("observations")
    if not isinstance(observations, dict):
        print("FAIL observations must be a JSON object")
        return 1
    failures = validate_partial_fulfillment_observations(observations)
    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        return 1
    print(f"PASS partial-fulfillment observation keys — {len(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS)}")

    with required[2].open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != len(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS):
        print("FAIL normalized trace row count mismatch")
        return 1
    row_keys = [row.get("observation_key") for row in rows]
    if row_keys != list(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS):
        print("FAIL normalized trace observation ordering/key mismatch")
        return 1
    for row in rows:
        key = row["observation_key"]
        if row.get("raw_value") != str(observations[key]):
            print(f"FAIL trace value mismatch for {key}")
            return 1
    print(f"PASS normalized trace rows — {len(rows)}")

    source_hashes = manifest.get("source_sha256")
    if not isinstance(source_hashes, dict) or len(source_hashes) < 10:
        print("FAIL pinned source hash map missing or incomplete")
        return 1
    required_source_keys = {
        "test/integration/vaults/Deposit.t.sol",
        "test/integration/vaults/Redeem.t.sol",
        "src/vaults/AsyncRequestManager.sol",
    }
    if not required_source_keys.issubset(source_hashes):
        print("FAIL required upstream source fingerprints are missing")
        return 1
    print(f"PASS pinned source files fingerprinted — {len(source_hashes)}")

    expected_fixture = (
        PROJECT_ROOT
        / "experiments/centrifuge-v3.3.0-reference-integration/fixtures/"
        / "V040ReferencePartialFulfillment.t.sol"
    )
    fixture_key = "test/integration/vaults/V040ReferencePartialFulfillment.t.sol"
    if source_hashes.get(fixture_key) != sha256_file(expected_fixture):
        print("FAIL fixture fingerprint does not match project fixture")
        return 1
    print("PASS project fixture fingerprint")

    log_hash = manifest.get("validation", {}).get("foundry_log_sha256")
    if log_hash != sha256_file(required[0]):
        print("FAIL Foundry log fingerprint mismatch")
        return 1
    print("PASS Foundry log fingerprint")
    print("OVERALL RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
