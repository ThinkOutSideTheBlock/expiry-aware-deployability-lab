from __future__ import annotations

import pytest

from expiry_lab.event_engine import (
    AttemptOutcome,
    EventEnvelope,
    EventLoop,
    MessageTransport,
    SimTime,
    TransmissionResult,
    TransportConfig,
    TransportStatus,
)


def make_message(event_id: str, day: int = 1) -> EventEnvelope:
    sent_at = SimTime(day)
    return EventEnvelope(
        event_id=event_id,
        event_type="message.received",
        claim_id="claim-1",
        occurred_at=sent_at,
        scheduled_at=sent_at,
        source_system="servicing",
        target_system="payment",
        correlation_id="workflow-1",
        idempotency_key=f"{event_id}-operation",
        payload={"amount_units": 100},
    )


def test_transport_config_rejects_invalid_latency_range() -> None:
    with pytest.raises(ValueError, match="max_latency_days"):
        TransportConfig(min_latency_days=3, max_latency_days=2)


def test_transport_config_rejects_invalid_probability() -> None:
    with pytest.raises(ValueError, match="between 0 and 1"):
        TransportConfig(duplicate_probability=1.1)


def test_transport_config_rejects_boolean_as_integer() -> None:
    with pytest.raises(TypeError, match="min_latency_days"):
        TransportConfig(min_latency_days=True)  # type: ignore[arg-type]


def test_send_schedules_message_using_configured_latency() -> None:
    loop = EventLoop()
    transport = MessageTransport(
        TransportConfig(min_latency_days=2, max_latency_days=2, seed=7)
    )

    result = transport.send(make_message("payment-1"), loop)

    assert result.status is TransportStatus.SCHEDULED
    assert result.delivery_time == SimTime(3)
    assert result.attempts[0].outcome is AttemptOutcome.SCHEDULED
    assert len(loop) == 1
    assert transport.transmission_history == (result,)


def test_same_seed_and_configuration_reproduce_delivery_times() -> None:
    config = TransportConfig(min_latency_days=0, max_latency_days=4, seed=91)
    events = [make_message("message-1", 1), make_message("message-2", 2)]

    first_loop = EventLoop()
    second_loop = EventLoop()
    first_transport = MessageTransport(config)
    second_transport = MessageTransport(config)

    first_results = [first_transport.send(event, first_loop) for event in events]
    second_results = [second_transport.send(event, second_loop) for event in events]

    assert [item.delivery_time for item in first_results] == [
        item.delivery_time for item in second_results
    ]
    assert [item.attempts for item in first_results] == [
        item.attempts for item in second_results
    ]


def test_latency_jitter_can_produce_out_of_order_arrival() -> None:
    loop = EventLoop()
    observed: list[str] = []
    loop.register_handler(
        "payment",
        "message.received",
        lambda event, _loop: observed.append(event.event_id),
    )
    transport = MessageTransport(
        TransportConfig(min_latency_days=0, max_latency_days=3, seed=23)
    )

    older = transport.send(make_message("older", day=1), loop)
    newer = transport.send(make_message("newer", day=2), loop)

    assert older.delivery_time == SimTime(3)
    assert newer.delivery_time == SimTime(2)
    result = loop.run()
    assert observed == ["newer", "older"]
    assert result.events_processed == 2


def test_duplicate_delivery_is_dropped_by_event_loop() -> None:
    loop = EventLoop()
    observed: list[str] = []
    loop.register_handler(
        "payment",
        "message.received",
        lambda event, _loop: observed.append(event.event_id),
    )
    transport = MessageTransport(
        TransportConfig(
            duplicate_probability=1.0,
            duplicate_delay_days=1,
            seed=4,
        )
    )

    result = transport.send(make_message("duplicated"), loop)
    run_result = loop.run()

    assert result.duplicate_deliveries == 1
    assert observed == ["duplicated"]
    assert run_result.events_processed == 1
    assert run_result.duplicates_dropped == 1
    assert run_result.current_time == SimTime(2)


def test_permanent_failure_exhausts_initial_attempt_and_retries() -> None:
    loop = EventLoop()
    transport = MessageTransport(
        TransportConfig(
            failure_probability=1.0,
            max_retries=2,
            retry_delay_days=2,
            seed=3,
        )
    )

    result = transport.send(make_message("never-delivered"), loop)

    assert result.status is TransportStatus.FAILED
    assert result.delivery_time is None
    assert len(result.attempts) == 3
    assert transport.transmission_history == (result,)
    assert result.retry_count == 2
    assert all(item.outcome is AttemptOutcome.FAILED for item in result.attempts)
    assert [item.scheduled_at for item in result.attempts] == [
        SimTime(1),
        SimTime(3),
        SimTime(5),
    ]
    assert len(loop) == 0


def test_transient_failure_retries_then_schedules_successful_delivery() -> None:
    loop = EventLoop()
    observed: list[str] = []
    loop.register_handler(
        "payment",
        "message.received",
        lambda event, _loop: observed.append(event.event_id),
    )
    transport = MessageTransport(
        TransportConfig(
            failure_probability=0.5,
            max_retries=1,
            retry_delay_days=2,
            seed=2,
        )
    )

    result: TransmissionResult = transport.send(make_message("retry-success"), loop)
    run_result = loop.run()

    assert result.status is TransportStatus.SCHEDULED
    assert result.retry_count == 1
    assert [item.outcome for item in result.attempts] == [
        AttemptOutcome.FAILED,
        AttemptOutcome.SCHEDULED,
    ]
    assert [item.scheduled_at for item in result.attempts] == [SimTime(1), SimTime(3)]
    assert result.delivery_time == SimTime(3)
    assert observed == ["retry-success"]
    assert run_result.events_processed == 1


def test_transport_rejects_envelope_already_scheduled_for_delivery() -> None:
    loop = EventLoop()
    event = make_message("pre-scheduled")
    pre_scheduled = EventEnvelope(
        event_id=event.event_id,
        event_type=event.event_type,
        claim_id=event.claim_id,
        occurred_at=event.occurred_at,
        scheduled_at=SimTime(2),
        source_system=event.source_system,
        target_system=event.target_system,
        correlation_id=event.correlation_id,
        payload=dict(event.payload),
    )

    with pytest.raises(ValueError, match="scheduled_at equal to occurred_at"):
        MessageTransport().send(pre_scheduled, loop)


def test_transport_cannot_schedule_arrival_before_loop_clock() -> None:
    loop = EventLoop(start_time=SimTime(2))
    transport = MessageTransport()

    with pytest.raises(ValueError, match="before the event loop"):
        transport.send(make_message("too-late-to-send", day=1), loop)
