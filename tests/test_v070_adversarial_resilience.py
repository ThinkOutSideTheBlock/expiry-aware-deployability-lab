"""v0.7.0 deterministic adversarial transport and recovery tests."""

from __future__ import annotations

import pytest

from expiry_lab.event_engine import (
    AttemptOutcome,
    EventEnvelope,
    EventLoop,
    MessageTransport,
    SimTime,
    TransportConfig,
    TransportStatus,
)


def make_event(event_id: str, *, at_day: int = 1) -> EventEnvelope:
    return EventEnvelope(
        event_id=event_id,
        event_type="message.received",
        claim_id="claim-adversarial",
        occurred_at=SimTime(at_day),
        scheduled_at=SimTime(at_day),
        source_system="sender",
        target_system="receiver",
        correlation_id="claim-adversarial",
        payload={"event_id": event_id},
    )


def make_loop(observed: list[str] | None = None) -> EventLoop:
    target = observed if observed is not None else []
    loop = EventLoop()
    loop.register_handler(
        "receiver",
        "message.received",
        lambda event, _: target.append(event.event_id),
    )
    return loop


def test_outage_windows_validate_shape_and_bounds() -> None:
    with pytest.raises(TypeError, match="outage_windows"):
        TransportConfig(outage_windows=[[2, 4]])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="ordered"):
        TransportConfig(outage_windows=((4, 2),))
    with pytest.raises(ValueError, match="non-negative"):
        TransportConfig(outage_windows=((-1, 2),))
    with pytest.raises(TypeError, match="integers"):
        TransportConfig(outage_windows=((2, True),))


def test_correlated_outage_applies_to_inclusive_arrival_days_then_recovers() -> None:
    observed: list[str] = []
    loop = make_loop(observed)
    transport = MessageTransport(
        TransportConfig(
            min_latency_days=1,
            max_latency_days=1,
            max_retries=2,
            retry_delay_days=1,
            outage_windows=((2, 4),),
            seed=2,
        )
    )

    result = transport.send(make_event("outage-recovery"), loop)
    loop.run()

    assert result.status is TransportStatus.SCHEDULED
    assert [attempt.scheduled_at.day for attempt in result.attempts] == [2, 4, 6]
    assert [attempt.outcome for attempt in result.attempts] == [
        AttemptOutcome.FAILED,
        AttemptOutcome.FAILED,
        AttemptOutcome.SCHEDULED,
    ]
    assert observed == ["outage-recovery"]


def test_sustained_correlated_outage_exhausts_configured_transport_retries() -> None:
    loop = make_loop()
    transport = MessageTransport(
        TransportConfig(
            min_latency_days=1,
            max_latency_days=1,
            max_retries=2,
            retry_delay_days=1,
            outage_windows=((2, 8),),
            seed=3,
        )
    )

    result = transport.send(make_event("outage-exhaustion"), loop)

    assert result.status is TransportStatus.FAILED
    assert [attempt.scheduled_at.day for attempt in result.attempts] == [2, 4, 6]
    assert all(attempt.outcome is AttemptOutcome.FAILED for attempt in result.attempts)
    assert len(loop) == 0


def test_outage_and_independent_failure_results_are_seed_reproducible() -> None:
    config = TransportConfig(
        min_latency_days=0,
        max_latency_days=2,
        duplicate_probability=0.25,
        duplicate_delay_days=1,
        failure_probability=0.3,
        retry_delay_days=1,
        max_retries=3,
        seed=2026,
        outage_windows=((2, 3), (7, 8)),
    )

    def run_once() -> tuple[tuple[str, tuple[tuple[int, str], ...], int], ...]:
        loop = make_loop()
        transport = MessageTransport(config)
        results = []
        for index in range(25):
            result = transport.send(make_event(f"event-{index:02d}"), loop)
            results.append(
                (
                    result.status.value,
                    tuple(
                        (attempt.scheduled_at.day, attempt.outcome.value)
                        for attempt in result.attempts
                    ),
                    result.duplicate_deliveries,
                )
            )
        loop.run()
        return tuple(results)

    assert run_once() == run_once()


def test_duplicate_deliveries_still_execute_the_handler_at_most_once() -> None:
    observed: list[str] = []
    loop = make_loop(observed)
    transport = MessageTransport(
        TransportConfig(
            duplicate_probability=1.0,
            duplicate_delay_days=0,
            outage_windows=((5, 6),),
            seed=10,
        )
    )

    result = transport.send(make_event("duplicate-once"), loop)
    run_result = loop.run()

    assert result.duplicate_deliveries == 1
    assert observed == ["duplicate-once"]
    assert run_result.events_processed == 1
    assert run_result.duplicates_dropped == 1


def test_evidence_verification_survives_delivery_outage_and_duplicate_stress() -> None:
    from expiry_lab.systems import EvidenceRetrievalStatus, MultiSystemRuntime

    runtime = MultiSystemRuntime(EventLoop(), MessageTransport())
    runtime.issue_claim(
        claim_id="claim-v070",
        at=SimTime(0),
        due_day=10,
        operational_expiry_day=12,
        evidence_available_until_day=40,
        amount=500.0,
        evidence_id="evidence-v070",
        evidence_content=b"adversarial evidence fixture",
    )
    runtime.run()
    runtime.transport.config = TransportConfig(
        min_latency_days=1,
        max_latency_days=1,
        duplicate_probability=1.0,
        duplicate_delay_days=0,
        retry_delay_days=1,
        max_retries=1,
        outage_windows=((2, 2),),
        seed=17,
    )
    runtime.file_contestation(
        claim_id="claim-v070",
        at=SimTime(1),
        contestation_id="case-v070",
    )
    runtime.run()

    case = runtime.adjudication.cases["case-v070"]
    assert case.retrieval_status is EvidenceRetrievalStatus.VERIFIED
    assert len(case.retrieval_attempts) == 1
    assert runtime.evidence_archive.records["claim-v070"].retrieval_requests == 1
    assert runtime.event_loop.duplicate_drops
