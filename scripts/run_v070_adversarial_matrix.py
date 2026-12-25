#!/usr/bin/env python3
"""Run the deterministic v0.7 adversarial transport matrix."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from expiry_lab.event_engine import (  # noqa: E402
    EventEnvelope,
    EventLoop,
    MessageTransport,
    SimTime,
    TransportConfig,
)


@dataclass(frozen=True, slots=True)
class MatrixScenario:
    name: str
    config: TransportConfig
    send_day: int = 1
    message_count: int = 32


SCENARIOS = (
    MatrixScenario("nominal", TransportConfig(seed=101)),
    MatrixScenario(
        "latency_and_duplicates",
        TransportConfig(
            min_latency_days=0,
            max_latency_days=3,
            duplicate_probability=0.5,
            duplicate_delay_days=1,
            seed=102,
        ),
    ),
    MatrixScenario(
        "independent_failures",
        TransportConfig(
            min_latency_days=1,
            max_latency_days=1,
            failure_probability=0.25,
            retry_delay_days=1,
            max_retries=3,
            seed=103,
        ),
    ),
    MatrixScenario(
        "correlated_outage_recovery",
        TransportConfig(
            min_latency_days=1,
            max_latency_days=1,
            retry_delay_days=1,
            max_retries=2,
            outage_windows=((2, 4),),
            seed=104,
        ),
    ),
    MatrixScenario(
        "sustained_outage_exhaustion",
        TransportConfig(
            min_latency_days=1,
            max_latency_days=1,
            retry_delay_days=1,
            max_retries=3,
            outage_windows=((2, 8),),
            seed=105,
        ),
    ),
    MatrixScenario(
        "combined_stress",
        TransportConfig(
            min_latency_days=0,
            max_latency_days=2,
            duplicate_probability=0.35,
            duplicate_delay_days=1,
            failure_probability=0.2,
            retry_delay_days=1,
            max_retries=3,
            seed=106,
            outage_windows=((2, 3), (7, 8)),
        ),
    ),
)


def run_one(scenario: MatrixScenario) -> dict[str, object]:
    observed: list[str] = []
    loop = EventLoop()
    loop.register_handler(
        "receiver",
        "message.received",
        lambda event, _: observed.append(event.event_id),
    )
    transport = MessageTransport(scenario.config)

    for index in range(scenario.message_count):
        event_id = f"{scenario.name}:message:{index:04d}"
        event = EventEnvelope(
            event_id=event_id,
            event_type="message.received",
            claim_id="adversarial-matrix",
            occurred_at=SimTime(scenario.send_day),
            scheduled_at=SimTime(scenario.send_day),
            source_system="matrix_sender",
            target_system="receiver",
            correlation_id="adversarial-matrix",
            idempotency_key=f"{scenario.name}:{index:04d}",
            payload={"index": index},
        )
        transport.send(event, loop)

    run_result = loop.run()
    history = transport.transmission_history
    attempt_total = sum(len(result.attempts) for result in history)
    failed_attempts = sum(
        attempt.outcome.value == "failed"
        for result in history
        for attempt in result.attempts
    )
    retry_total = sum(result.retry_count for result in history)
    scheduled_count = sum(result.status.value == "scheduled" for result in history)
    final_failed_count = sum(result.status.value == "failed" for result in history)
    duplicate_scheduled = sum(result.duplicate_deliveries for result in history)

    return {
        "scenario": scenario.name,
        "message_count": scenario.message_count,
        "send_day": scenario.send_day,
        "total_attempts": attempt_total,
        "failed_attempts": failed_attempts,
        "transport_retries": retry_total,
        "scheduled_messages": scheduled_count,
        "final_failed_messages": final_failed_count,
        "duplicate_deliveries_scheduled": duplicate_scheduled,
        "handlers_processed": run_result.events_processed,
        "duplicates_dropped": run_result.duplicates_dropped,
        "pending_events": run_result.pending_events,
        "current_time_day": run_result.current_time.day,
        "at_most_once": run_result.events_processed <= scenario.message_count,
        "config_json": json.dumps(asdict(scenario.config), sort_keys=True, separators=(",", ":")),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "v0.7.0",
        help="Output directory (default: outputs/v0.7.0)",
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    rows = []
    for scenario in SCENARIOS:
        first = run_one(scenario)
        second = run_one(scenario)
        first["reproducible"] = first == second
        rows.append(first)

    csv_path = args.output / "adversarial_transport_matrix.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "stage": "v0.7.0",
        "scenario_count": len(rows),
        "messages_per_scenario": [row["message_count"] for row in rows],
        "all_scenarios_reproducible": all(row["reproducible"] for row in rows),
        "all_scenarios_at_most_once": all(row["at_most_once"] for row in rows),
        "total_messages": sum(int(row["message_count"]) for row in rows),
        "total_handlers_processed": sum(int(row["handlers_processed"]) for row in rows),
        "total_transport_failures": sum(int(row["failed_attempts"]) for row in rows),
        "total_duplicate_deliveries_dropped": sum(int(row["duplicates_dropped"]) for row in rows),
        "limitations": [
            "logical-day transport abstraction, not packet-level network simulation",
            "correlated outages are deterministic inclusive windows, not empirical outage estimates",
            "no Byzantine sender, cryptographic authentication, consensus, or production availability claim",
        ],
    }
    summary_path = args.output / "adversarial_transport_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {csv_path}")
    print(f"wrote {summary_path}")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["all_scenarios_reproducible"] and summary["all_scenarios_at_most_once"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
