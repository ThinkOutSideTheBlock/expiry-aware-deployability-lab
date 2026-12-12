from __future__ import annotations

import pytest

from expiry_lab.event_engine import (
    EventEnvelope,
    EventLoop,
    EventQueue,
    SimTime,
    TimePhase,
)


def make_event(
    event_id: str,
    *,
    day: int = 1,
    phase: int = int(TimePhase.DAYTIME),
    priority: int = 0,
    event_type: str = "test.event",
    source: str = "source",
    target: str = "ledger",
    idempotency_key: str | None = None,
    occurred_day: int | None = None,
) -> EventEnvelope:
    delivery_time = SimTime(day, phase)
    occurred_time = SimTime(day if occurred_day is None else occurred_day)
    return EventEnvelope(
        event_id=event_id,
        event_type=event_type,
        claim_id="claim-1",
        occurred_at=occurred_time,
        scheduled_at=delivery_time,
        source_system=source,
        target_system=target,
        correlation_id="corr-1",
        idempotency_key=idempotency_key,
        priority=priority,
        payload={"amount_units": 1.25},
    )


def test_sim_time_orders_by_day_then_phase() -> None:
    assert SimTime(2) < SimTime(2, int(TimePhase.END_OF_DAY))
    assert SimTime(2, int(TimePhase.END_OF_DAY)) < SimTime(3)


def test_sim_time_rejects_invalid_values() -> None:
    with pytest.raises(ValueError):
        SimTime(-1)
    with pytest.raises(TypeError):
        SimTime(True)  # type: ignore[arg-type]


def test_expiry_end_of_day_follows_payment_on_expiry_day() -> None:
    queue = EventQueue()
    payment = make_event("payment", day=30, phase=int(TimePhase.DAYTIME))
    expiry = make_event("expiry", day=30, phase=int(TimePhase.END_OF_DAY))
    queue.schedule(expiry)
    queue.schedule(payment)
    assert queue.pop_next().event_id == "payment"
    assert queue.pop_next().event_id == "expiry"


def test_queue_orders_events_chronologically() -> None:
    queue = EventQueue()
    queue.schedule(make_event("day-4", day=4))
    queue.schedule(make_event("day-2", day=2))
    queue.schedule(make_event("day-3", day=3))
    assert [queue.pop_next().event_id for _ in range(3)] == [
        "day-2",
        "day-3",
        "day-4",
    ]


def test_queue_uses_priority_then_fifo_for_equal_times() -> None:
    queue = EventQueue()
    queue.schedule(make_event("fifo-first", priority=0))
    queue.schedule(make_event("low-priority-number", priority=-1))
    queue.schedule(make_event("fifo-second", priority=0))
    assert [queue.pop_next().event_id for _ in range(3)] == [
        "low-priority-number",
        "fifo-first",
        "fifo-second",
    ]


def test_queue_peek_does_not_remove_event() -> None:
    queue = EventQueue()
    queue.schedule(make_event("one"))
    assert queue.peek_next().event_id == "one"  # type: ignore[union-attr]
    assert len(queue) == 1
    assert queue.pop_next().event_id == "one"


def test_queue_pop_empty_raises() -> None:
    with pytest.raises(IndexError):
        EventQueue().pop_next()


def test_event_rejects_delivery_before_occurrence() -> None:
    with pytest.raises(ValueError, match="cannot precede"):
        make_event("invalid", day=2, occurred_day=3)


def test_event_payload_is_read_only_and_json_compatible() -> None:
    event = make_event("one")
    with pytest.raises(TypeError):
        event.payload["new"] = "value"  # type: ignore[index]

    with pytest.raises(ValueError, match="JSON-serialisable"):
        EventEnvelope(
            event_id="bad-payload",
            event_type="test.event",
            claim_id="claim-1",
            occurred_at=SimTime(1),
            scheduled_at=SimTime(1),
            source_system="source",
            target_system="ledger",
            correlation_id="corr-1",
            payload={"not_serialisable": object()},
        )


def test_event_loop_dispatches_to_target_system_handler() -> None:
    loop = EventLoop()
    observed: list[str] = []
    loop.register_handler("ledger", "test.event", lambda event, _loop: observed.append(event.event_id))
    loop.schedule(make_event("one"))
    result = loop.run()
    assert observed == ["one"]
    assert result.events_processed == 1
    assert result.pending_events == 0
    assert result.current_time == SimTime(1)


def test_event_loop_drops_exact_duplicate_event_id() -> None:
    loop = EventLoop()
    observed: list[str] = []
    loop.register_handler("ledger", "test.event", lambda event, _loop: observed.append(event.event_id))
    duplicated = make_event("same-id")
    loop.schedule(duplicated)
    loop.schedule(duplicated)
    result = loop.run()
    assert observed == ["same-id"]
    assert result.events_processed == 1
    assert result.duplicates_dropped == 1
    assert len(loop.duplicate_drops) == 1
    assert loop.duplicate_drops[0].event_id == "same-id"
    assert loop.duplicate_drops[0].reason == "event_id"


def test_event_loop_exposes_pending_envelopes_with_delivery_times() -> None:
    loop = EventLoop()
    pending = make_event("pending", day=4, occurred_day=1)
    loop.schedule(pending)

    assert loop.pending_events == (pending,)
    assert loop.pending_events[0].scheduled_at > loop.pending_events[0].occurred_at


def test_idempotency_key_is_scoped_to_target_system() -> None:
    loop = EventLoop()
    observed: list[tuple[str, str]] = []
    for system in ("ledger", "archive"):
        loop.register_handler(
            system,
            "test.event",
            lambda event, _loop: observed.append((event.target_system, event.event_id)),
        )
    loop.schedule(make_event("ledger-1", target="ledger", idempotency_key="op-1"))
    loop.schedule(make_event("ledger-2", target="ledger", idempotency_key="op-1"))
    loop.schedule(make_event("archive-1", target="archive", idempotency_key="op-1"))
    result = loop.run()
    assert observed == [("ledger", "ledger-1"), ("archive", "archive-1")]
    assert result.duplicates_dropped == 1
    assert len(loop.duplicate_drops) == 1
    assert loop.duplicate_drops[0].event_id == "ledger-2"
    assert loop.duplicate_drops[0].reason == "idempotency_key"


def test_handler_can_schedule_follow_up_event() -> None:
    loop = EventLoop()
    observed: list[str] = []

    def on_created(event: EventEnvelope, engine: EventLoop) -> None:
        observed.append(event.event_id)
        engine.schedule(
            EventEnvelope(
                event_id="follow-up",
                event_type="test.completed",
                claim_id=event.claim_id,
                occurred_at=engine.current_time,
                scheduled_at=engine.current_time.next_day(),
                source_system="ledger",
                target_system="servicer",
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
            )
        )

    loop.register_handler("ledger", "test.event", on_created)
    loop.register_handler(
        "servicer",
        "test.completed",
        lambda event, _loop: observed.append(event.event_id),
    )
    loop.schedule(make_event("created", target="ledger"))
    result = loop.run()
    assert observed == ["created", "follow-up"]
    assert result.events_processed == 2
    assert result.current_time == SimTime(2)


def test_event_loop_can_pause_and_resume_at_time_boundary() -> None:
    loop = EventLoop()
    observed: list[str] = []
    loop.register_handler("ledger", "test.event", lambda event, _loop: observed.append(event.event_id))
    loop.schedule(make_event("day-1", day=1))
    loop.schedule(make_event("day-3", day=3))

    first = loop.run(until=SimTime(2))
    second = loop.run()

    assert observed == ["day-1", "day-3"]
    assert first.events_processed == 1
    assert first.pending_events == 1
    assert first.current_time == SimTime(1)
    assert second.events_processed == 1
    assert second.current_time == SimTime(3)


def test_loop_rejects_scheduling_in_the_past() -> None:
    loop = EventLoop()
    loop.register_handler("ledger", "test.event", lambda _event, _loop: None)
    loop.schedule(make_event("day-2", day=2))
    loop.run(max_events=1)
    with pytest.raises(ValueError, match="before the event loop"):
        loop.schedule(make_event("day-1", day=1))


def test_event_loop_requires_handler_for_target_and_type() -> None:
    loop = EventLoop()
    loop.schedule(make_event("unhandled"))
    with pytest.raises(KeyError, match="no handler registered"):
        loop.run()


def test_event_loop_rejects_duplicate_handler_registration() -> None:
    loop = EventLoop()
    def handler(_event: EventEnvelope, _loop: EventLoop) -> None:
        return None

    loop.register_handler("ledger", "test.event", handler)
    with pytest.raises(ValueError, match="already registered"):
        loop.register_handler("ledger", "test.event", handler)
