"""Stable priority queue for discrete-event execution."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field

from .clock import SimTime
from .event import EventEnvelope


@dataclass(order=True, slots=True)
class _QueueEntry:
    scheduled_at: SimTime
    priority: int
    sequence: int
    event: EventEnvelope = field(compare=False)


class EventQueue:
    """Order events by time, lower numeric priority, then FIFO insertion.

    Insertion sequence is an explicit final tie-breaker. Python object identity
    and hash iteration order never determine execution order.
    """

    def __init__(self) -> None:
        self._heap: list[_QueueEntry] = []
        self._next_sequence = 0

    def schedule(self, event: EventEnvelope) -> None:
        entry = _QueueEntry(
            scheduled_at=event.scheduled_at,
            priority=event.priority,
            sequence=self._next_sequence,
            event=event,
        )
        self._next_sequence += 1
        heapq.heappush(self._heap, entry)

    def peek_next(self) -> EventEnvelope | None:
        """Return the next event without removing it, or ``None`` if empty."""
        if not self._heap:
            return None
        return self._heap[0].event

    def snapshot(self) -> tuple[EventEnvelope, ...]:
        """Return all pending envelopes in deterministic dispatch order."""
        return tuple(entry.event for entry in sorted(self._heap))

    def pop_next(self) -> EventEnvelope:
        """Remove and return the next event."""
        if not self._heap:
            raise IndexError("pop from an empty EventQueue")
        return heapq.heappop(self._heap).event

    def __len__(self) -> int:
        return len(self._heap)

    def __bool__(self) -> bool:
        return bool(self._heap)
