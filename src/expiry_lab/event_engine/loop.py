"""Deterministic event loop with system-scoped handlers and deduplication."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .clock import SimTime
from .event import EventEnvelope
from .queue import EventQueue

EventHandler = Callable[[EventEnvelope, "EventLoop"], None]


@dataclass(frozen=True, slots=True)
class RunResult:
    """Summary for one call to :meth:`EventLoop.run`."""

    events_processed: int
    duplicates_dropped: int
    pending_events: int
    current_time: SimTime


@dataclass(frozen=True, slots=True)
class DuplicateDropRecord:
    """Message-level record for an event rejected by kernel deduplication."""

    event_id: str
    target_system: str
    scheduled_at: SimTime
    dropped_at: SimTime
    reason: str


class EventLoop:
    """Run event handlers in deterministic simulated-time order.

    Exact ``event_id`` replays are dropped globally. Business idempotency keys
    are scoped to ``(target_system, idempotency_key)`` so two independent
    subsystems may legitimately process the same business key.
    """

    def __init__(self, start_time: SimTime | None = None) -> None:
        self.current_time = start_time or SimTime(0)
        self._queue = EventQueue()
        self._handlers: dict[tuple[str, str], EventHandler] = {}
        self._processed_event_ids: set[str] = set()
        self._processed_idempotency_keys: set[tuple[str, str]] = set()
        self._duplicate_drops: list[DuplicateDropRecord] = []

    @property
    def pending_events(self) -> tuple[EventEnvelope, ...]:
        """Pending envelopes in their deterministic next-dispatch order."""
        return self._queue.snapshot()

    @property
    def duplicate_drops(self) -> tuple[DuplicateDropRecord, ...]:
        """Message-level audit of event-ID and business-key duplicate drops."""
        return tuple(self._duplicate_drops)

    def register_handler(
        self,
        target_system: str,
        event_type: str,
        handler: EventHandler,
    ) -> None:
        """Register one handler for a target-system/event-type pair."""
        if (
            not isinstance(target_system, str)
            or not target_system.strip()
            or not isinstance(event_type, str)
            or not event_type.strip()
        ):
            raise ValueError("target_system and event_type must be non-empty strings")
        key = (target_system, event_type)
        if key in self._handlers:
            raise ValueError(f"handler already registered for {key}")
        self._handlers[key] = handler

    def schedule(self, event: EventEnvelope) -> None:
        """Schedule an envelope; events cannot be inserted into the past."""
        if event.scheduled_at < self.current_time:
            raise ValueError(
                "cannot schedule an event before the event loop's current time"
            )
        self._queue.schedule(event)

    def run(
        self,
        until: SimTime | None = None,
        max_events: int | None = None,
    ) -> RunResult:
        """Process queued events up to ``until`` or ``max_events``.

        ``max_events`` counts successfully handled events; duplicate deliveries
        are dropped and do not consume that limit. An event whose handler raises
        is removed from the queue, the exception is propagated, and its ID is
        not marked as processed.
        """
        if max_events is not None and max_events <= 0:
            raise ValueError("max_events must be positive when supplied")
        if until is not None and until < self.current_time:
            raise ValueError("until cannot precede the current time")

        processed = 0
        duplicates = 0
        while self._queue and (max_events is None or processed < max_events):
            next_event = self._queue.peek_next()
            assert next_event is not None
            if until is not None and next_event.scheduled_at > until:
                break

            event = self._queue.pop_next()
            if event.scheduled_at < self.current_time:
                raise RuntimeError("event queue attempted to move simulated time backwards")
            self.current_time = event.scheduled_at

            if event.event_id in self._processed_event_ids:
                self._duplicate_drops.append(
                    DuplicateDropRecord(
                        event_id=event.event_id,
                        target_system=event.target_system,
                        scheduled_at=event.scheduled_at,
                        dropped_at=self.current_time,
                        reason="event_id",
                    )
                )
                duplicates += 1
                continue

            idempotency_scope = None
            if event.idempotency_key is not None:
                idempotency_scope = (event.target_system, event.idempotency_key)
                if idempotency_scope in self._processed_idempotency_keys:
                    self._processed_event_ids.add(event.event_id)
                    self._duplicate_drops.append(
                        DuplicateDropRecord(
                            event_id=event.event_id,
                            target_system=event.target_system,
                            scheduled_at=event.scheduled_at,
                            dropped_at=self.current_time,
                            reason="idempotency_key",
                        )
                    )
                    duplicates += 1
                    continue

            handler_key = (event.target_system, event.event_type)
            handler = self._handlers.get(handler_key)
            if handler is None:
                raise KeyError(f"no handler registered for {handler_key}")

            handler(event, self)
            self._processed_event_ids.add(event.event_id)
            if idempotency_scope is not None:
                self._processed_idempotency_keys.add(idempotency_scope)
            processed += 1

        return RunResult(
            events_processed=processed,
            duplicates_dropped=duplicates,
            pending_events=len(self._queue),
            current_time=self.current_time,
        )

    def __len__(self) -> int:
        return len(self._queue)
