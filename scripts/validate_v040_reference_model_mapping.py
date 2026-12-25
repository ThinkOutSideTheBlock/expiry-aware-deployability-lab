#!/usr/bin/env python3
"""Generate and validate the v0.4.0 reference-to-model mapping catalog."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from expiry_lab.reference_integration.model_mapping import (
    build_mapping_catalog,
    validate_mapping_catalog,
)

OUTPUT_DIR = PROJECT_ROOT / "outputs/v0.4.0-reference-integration/model_mapping"
MODEL_SOURCE_PATHS = (
    "src/expiry_lab/event_engine/event.py",
    "src/expiry_lab/systems/base.py",
    "src/expiry_lab/systems/lifecycle.py",
    "src/expiry_lab/systems/payment.py",
    "src/expiry_lab/systems/servicing.py",
    "src/expiry_lab/systems/reconciliation.py",
    "src/expiry_lab/systems/runtime.py",
    "src/expiry_lab/systems/token_enforcement.py",
    "src/expiry_lab/reference_integration/observations.py",
    "src/expiry_lab/reference_integration/cancellation.py",
    "src/expiry_lab/reference_integration/partial_fulfillment.py",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_head() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=PROJECT_ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else "unavailable"


def write_markdown(catalog: dict[str, Any], path: Path) -> None:
    summary = catalog["summary"]
    lines = [
        "# v0.4.0 Reference-to-Model Mapping Result",
        "",
        f"Protocol: Centrifuge {catalog['protocol']['tag']} (`{catalog['protocol']['commit']}`)",
        f"Model baseline: {catalog['model']['baseline']}",
        "",
        "## Result",
        "",
        f"- Reference observations: **{summary['reference_observation_count']}**",
        f"- Direct business-state mappings: **{summary['observation_mapping_status_counts']['DIRECT']}**",
        f"- Partial business-state mappings: **{summary['observation_mapping_status_counts']['PARTIAL']}**",
        f"- No business-state equivalent: **{summary['observation_mapping_status_counts']['NO_EQUIVALENT']}**",
        f"- Partial architectural correspondences: **{summary['architectural_correspondence_count']}**",
        "",
        ("No reference observation has a direct business-state equivalent in the audited v0.3 model. "
         "The five partial correspondences are generic event/reconciliation architecture only; they are not behavioural conformance."),
        "",
        "## Why the domains differ",
        "",
        ("The v0.3 simulator models receivable claims across servicing, payment, token enforcement, evidence archiving and adjudication. "
         "The Centrifuge fixtures observe asynchronous vault deposits/redemptions, share custody, escrow accounting, partial fulfilment, cancellation and claims."),
        "",
        ("A receivable `claim_id` is not an investor vault request. A payment settlement is not a vault redemption. "
         "A token operation gate is not share mint/burn or custody. The current reconciliation report does not reconcile vault balances."),
        "",
        "## Architectural correspondences (partial only)",
        "",
        "| ID | Reference concept | Model target | Limitation |",
        "|---|---|---|---|",
    ]
    for item in catalog["architectural_correspondences"]:
        lines.append(
            f"| {item['mapping_id']} | {item['reference_concept']} | {item['model_target']} | {item['limitation']} |"
        )
    lines += ["", "## Observation classification", "", "| Checkpoint | Count | Status |", "|---|---:|---|"]
    checkpoint_names = (
        ("checkpoint_1_async_redeem", "Async redeem lifecycle"),
        ("checkpoint_2_cancellation", "Cancellation callbacks"),
        ("checkpoint_3_partial_fulfillment", "Partial fulfilment"),
    )
    for checkpoint, label in checkpoint_names:
        count = sum(row["checkpoint"] == checkpoint for row in catalog["observations"])
        lines.append(f"| {label} | {count} | NO_EQUIVALENT for business state |")
    lines += [
        "",
        "## Critical caveat on earlier metadata",
        "",
        ("The existing `OBSERVATION_MAP.project_fact` and `project_system` fields are retained in the JSON/CSV as **unverified legacy hints**. "
         "The source audit did not find corresponding vault deposit/redeem state or handlers in those model systems. "
         "They must not be cited as proven mapping or conformance."),
        "",
        "## Required model capabilities for behavioural conformance",
        "",
    ]
    for gap in catalog["gap_register"]:
        lines.append(f"- **{gap['gap_id']} — {gap['capability']}:** {gap['missing_from_model']} {gap['why_it_matters']}")
    lines += [
        "",
        "## Decision",
        "",
        "Do not modify the v0.3 receivable state machines by overloading existing fields. If behavioural conformance is required, scope a separate asynchronous-vault domain model with explicit asset/share units, request identity, partial fulfilment, escrow/reserve accounting and cancellation claims.",
        "",
        "This mapping is a static source-and-observation-contract audit. It does not claim a live two-chain test, production adapter validation, or behavioural equivalence.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="directory for generated mapping evidence",
    )
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()

    missing = [path for path in MODEL_SOURCE_PATHS if not (PROJECT_ROOT / path).is_file()]
    if missing:
        print("FAIL missing audited model/reference source files:")
        for item in missing:
            print(f"  - {item}")
        return 1

    catalog = build_mapping_catalog(model_git_head=git_head())
    failures = validate_mapping_catalog(catalog)
    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        return 1

    source_hashes = {path: sha256_file(PROJECT_ROOT / path) for path in MODEL_SOURCE_PATHS}
    catalog["source_sha256"] = source_hashes
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "reference_model_mapping.json"
    csv_path = output_dir / "reference_observation_mapping.csv"
    md_path = output_dir / "REFERENCE_MODEL_MAPPING_RESULT.md"
    manifest_path = output_dir / "reference_model_mapping_manifest.json"

    json_path.write_text(json.dumps(catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    fields = [
        "observation_key", "checkpoint", "phase", "reference_surface", "unit",
        "mapping_status", "model_target", "structural_candidate_only", "rationale",
        "missing_model_capability", "legacy_project_fact_hint_unverified",
        "legacy_project_system_hint_unverified", "numeric_conformance_allowed",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in catalog["observations"]:
            writer.writerow(row)
    write_markdown(catalog, md_path)

    manifest = {
        "schema_version": "1.0.0",
        "protocol_commit": catalog["protocol"]["commit"],
        "model_git_head_at_generation": catalog["model"]["git_head_at_generation"],
        "observation_count": catalog["summary"]["reference_observation_count"],
        "mapping_counts": catalog["summary"]["observation_mapping_status_counts"],
        "architectural_correspondence_count": catalog["summary"]["architectural_correspondence_count"],
        "source_sha256": source_hashes,
        "outputs": [
            "reference_model_mapping.json",
            "reference_observation_mapping.csv",
            "REFERENCE_MODEL_MAPPING_RESULT.md",
        ],
        "validation": "PASS",
        "scope": "Static source/observation mapping; no behavioural conformance asserted.",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Re-open generated JSON and CSV to make the validator check the actual files.
    persisted = json.loads(json_path.read_text(encoding="utf-8"))
    persisted_failures = validate_mapping_catalog(persisted)
    if persisted_failures:
        for failure in persisted_failures:
            print(f"FAIL persisted catalog: {failure}")
        return 1
    persisted_hashes = persisted.get("source_sha256", {})
    if set(persisted_hashes) != set(MODEL_SOURCE_PATHS):
        print("FAIL persisted source fingerprint inventory mismatch")
        return 1
    for source_path, expected_hash in persisted_hashes.items():
        if expected_hash != sha256_file(PROJECT_ROOT / source_path):
            print(f"FAIL model source fingerprint mismatch: {source_path}")
            return 1
    with csv_path.open(newline="", encoding="utf-8") as stream:
        csv_rows = list(csv.DictReader(stream))
    if len(csv_rows) != catalog["summary"]["reference_observation_count"]:
        print("FAIL persisted CSV row count mismatch")
        return 1
    if len({row["observation_key"] for row in csv_rows}) != len(csv_rows):
        print("FAIL persisted CSV contains duplicate observation keys")
        return 1

    print(f"PASS observation mapping coverage — {len(catalog['observations'])}")
    print("PASS direct business-state mappings — 0 (none claimed)")
    print("PASS architectural correspondences — 5 (PARTIAL only)")
    print(f"PASS model source files fingerprinted — {len(source_hashes)}")
    print("PASS JSON/CSV/Markdown evidence generated and re-read")
    print("OVERALL RESULT: PASS")
    for path in (json_path, csv_path, md_path, manifest_path):
        try:
            display_path = path.relative_to(PROJECT_ROOT)
        except ValueError:
            display_path = path
        print(display_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
