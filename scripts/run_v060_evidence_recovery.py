#!/usr/bin/env python3
"""Run the deterministic v0.6 evidence retrieval and integrity scenarios."""

from __future__ import annotations

import argparse
import csv
from dataclasses import replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from expiry_lab.event_engine import EventLoop, MessageTransport, SimTime, TransportConfig  # noqa: E402
from expiry_lab.systems import (  # noqa: E402
    EvidenceRetrievalPolicy,
    MultiSystemRuntime,
)


SCENARIOS = (
    "verified",
    "transient_retry",
    "expired",
    "missing",
    "corrupted",
    "identity_mismatch",
    "transport_exhausted",
    "delayed_response",
)


def make_runtime(
    transport: TransportConfig | None = None,
    policy: EvidenceRetrievalPolicy | None = None,
) -> MultiSystemRuntime:
    return MultiSystemRuntime(EventLoop(), MessageTransport(transport), policy)


def issue(runtime: MultiSystemRuntime, *, retention_day: int = 40, transient_failures: int = 0) -> None:
    runtime.issue_claim(
        claim_id="claim-v060-benchmark",
        at=SimTime(0),
        due_day=10,
        operational_expiry_day=12,
        evidence_available_until_day=retention_day,
        amount=1000.0,
        evidence_id="evidence-v060-benchmark",
        evidence_version=1,
        evidence_content=b"v0.6 benchmark evidence fixture\x00\n",
        evidence_transient_failures=transient_failures,
    )
    runtime.run()


def begin(runtime: MultiSystemRuntime, *, case_id: str) -> None:
    runtime.file_contestation(
        claim_id="claim-v060-benchmark",
        at=runtime.event_loop.current_time.next_day(),
        contestation_id=case_id,
    )


def run_scenario(name: str) -> dict[str, object]:
    if name == "delayed_response":
        runtime = make_runtime(
            TransportConfig(min_latency_days=3, max_latency_days=3, seed=21),
            EvidenceRetrievalPolicy(max_attempts=3, timeout_days=2, backoff_days=(1, 2)),
        )
    else:
        runtime = make_runtime()

    issue(runtime, retention_day=0 if name == "expired" else 40, transient_failures=1 if name == "transient_retry" else 0)

    if name == "missing":
        runtime.evidence_archive.records.pop("claim-v060-benchmark")
    elif name == "corrupted":
        record = runtime.evidence_archive.records["claim-v060-benchmark"]
        runtime.evidence_archive.records["claim-v060-benchmark"] = replace(
            record, evidence_content=b"modified after issuance"
        )
    elif name == "identity_mismatch":
        record = runtime.evidence_archive.records["claim-v060-benchmark"]
        runtime.evidence_archive.records["claim-v060-benchmark"] = replace(
            record, evidence_version=record.evidence_version + 1
        )

    case_id = f"case-{name}"
    begin(runtime, case_id=case_id)
    if name == "transport_exhausted":
        runtime.run(max_events=1)
        runtime.transport.config = TransportConfig(
            failure_probability=1.0,
            max_retries=0,
            seed=9,
        )
    runtime.run()

    case = runtime.adjudication.cases[case_id]
    archive = runtime.evidence_archive.records.get("claim-v060-benchmark")
    request_sends = [
        item
        for item in runtime.transport.transmission_history
        if item.event_id.endswith("::evidence.requested::evidence_archive")
    ]
    expected_status = {
        "verified": "verified",
        "transient_retry": "verified",
        "expired": "expired",
        "missing": "missing",
        "corrupted": "corrupted",
        "identity_mismatch": "identity_mismatch",
        "transport_exhausted": "retry_exhausted",
        "delayed_response": "verified",
    }[name]
    return {
        "scenario": name,
        "expected_status": expected_status,
        "retrieval_status": case.retrieval_status.value,
        "evidence_status": case.evidence_status.value,
        "application_attempts": len(case.retrieval_attempts),
        "failed_request_transmissions": sum(
            item.request_transport_status.value == "failed"
            for item in case.retrieval_attempts
        ),
        "request_transport_sends": len(request_sends),
        "archive_retrieval_requests": 0 if archive is None else archive.retrieval_requests,
        "verified": case.verified_sha256 is not None,
        "decision_status": case.decision_status.value,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "v0.6.0",
        help="Output directory (default: outputs/v0.6.0)",
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    rows = [run_scenario(name) for name in SCENARIOS]
    fields = list(rows[0])
    csv_path = args.output / "evidence_recovery_scenarios.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "stage": "v0.6.0",
        "scenario_count": len(rows),
        "scenario_names": [row["scenario"] for row in rows],
        "status_counts": {
            status: sum(row["retrieval_status"] == status for row in rows)
            for status in sorted({str(row["retrieval_status"]) for row in rows})
        },
        "expected_status_match": all(
            row["retrieval_status"] == row["expected_status"] for row in rows
        ),
        "all_verified_flags_match_status": all(
            row["verified"] == (row["retrieval_status"] == "verified") for row in rows
        ),
        "application_retry_policy": {
            "max_attempts": 3,
            "timeout_days": 2,
            "backoff_days": [1, 2],
        },
        "limitations": [
            "synthetic evidence bytes and deterministic event time",
            "SHA-256 equality is not authenticity or legal admissibility",
            "no production archive, key management, or network claim",
        ],
    }
    summary_path = args.output / "evidence_recovery_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {csv_path}")
    print(f"wrote {summary_path}")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["expected_status_match"] and summary["all_verified_flags_match_status"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
