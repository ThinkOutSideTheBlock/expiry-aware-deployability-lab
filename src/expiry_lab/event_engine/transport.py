"""Deterministic day-level message transport for the v0.3.0 event simulator."""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from enum import Enum

from .clock import SimTime
from .event import EventEnvelope
from .loop import EventLoop


class TransportStatus(Enum):
    """Result of handing a message to the event loop."""

    SCHEDULED = "scheduled"
    FAILED = "failed"


class AttemptOutcome(Enum):
    """Outcome planned for one transport attempt."""

    FAILED = "failed"
    SCHEDULED = "scheduled"


@dataclass(frozen=True, slots=True)
class TransportConfig:
    """Configuration for reproducible message-delivery experiments.

    Latency is an integer number of logical days sampled uniformly from the
    inclusive ``min_latency_days`` / ``max_latency_days`` range. Probabilities
    are per-attempt for failures and per-successful-message for duplicates.
    """

    min_latency_days: int = 0
    max_latency_days: int = 0
    duplicate_probability: float = 0.0
    duplicate_delay_days: int = 1
    failure_probability: float = 0.0
    retry_delay_days: int = 1
    max_retries: int = 0
    seed: int = 0
    outage_windows: tuple[tuple[int, int], ...] = ()

    def __post_init__(self) -> None:
        integer_fields = {
            "min_latency_days": self.min_latency_days,
            "max_latency_days": self.max_latency_days,
            "duplicate_delay_days": self.duplicate_delay_days,
            "retry_delay_days": self.retry_delay_days,
            "max_retries": self.max_retries,
            "seed": self.seed,
        }
        for field_name, value in integer_fields.items():
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{field_name} must be an integer")

        if self.min_latency_days < 0:
            raise ValueError("min_latency_days cannot be negative")
        if self.max_latency_days < self.min_latency_days:
            raise ValueError("max_latency_days cannot be less than min_latency_days")
        if self.duplicate_delay_days < 0:
            raise ValueError("duplicate_delay_days cannot be negative")
        if self.retry_delay_days <= 0:
            raise ValueError("retry_delay_days must be positive")
        if self.max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        if not isinstance(self.outage_windows, tuple):
            raise TypeError("outage_windows must be a tuple of (start_day, end_day) pairs")
        for window in self.outage_windows:
            if not isinstance(window, tuple) or len(window) != 2:
                raise ValueError("each outage window must be a (start_day, end_day) pair")
            start_day, end_day = window
            if (
                isinstance(start_day, bool)
                or not isinstance(start_day, int)
                or isinstance(end_day, bool)
                or not isinstance(end_day, int)
            ):
                raise TypeError("outage window boundaries must be integers")
            if start_day < 0 or end_day < start_day:
                raise ValueError("outage windows must be non-negative and ordered")

        for field_name, probability in (
            ("duplicate_probability", self.duplicate_probability),
            ("failure_probability", self.failure_probability),
        ):
            if isinstance(probability, bool) or not isinstance(probability, (int, float)):
                raise TypeError(f"{field_name} must be a number")
            if not 0.0 <= float(probability) <= 1.0:
                raise ValueError(f"{field_name} must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class DeliveryAttempt:
    """One planned attempt to deliver a message."""

    attempt_number: int
    scheduled_at: SimTime
    outcome: AttemptOutcome


@dataclass(frozen=True, slots=True)
class TransmissionResult:
    """Auditable result returned by :meth:`MessageTransport.send`.

    ``SCHEDULED`` means the successful attempt was inserted into the event
    loop. It does not mean the target handler has run; that happens later when
    the event loop is executed.
    """

    event_id: str
    status: TransportStatus
    attempts: tuple[DeliveryAttempt, ...]
    delivery_time: SimTime | None
    duplicate_deliveries: int

    @property
    def retry_count(self) -> int:
        """Number of attempts made after the initial attempt."""
        return max(0, len(self.attempts) - 1)


class MessageTransport:
    """Schedule delayed, duplicate, reordered, and retryable event delivery.

    The source envelope must be created at send time with
    ``scheduled_at == occurred_at``. This makes the distinction explicit:
    ``occurred_at`` is the source/send timestamp, while this transport assigns
    the receiving-system delivery timestamp.

    Failure outcomes are sampled deterministically when ``send`` is called.
    A failed attempt is considered to have failed at its planned arrival time;
    a retry is sent after ``retry_delay_days``. This is a day-level simulation
    abstraction, not a packet-level network implementation.
    """

    def __init__(self, config: TransportConfig | None = None) -> None:
        self.config = config or TransportConfig()
        self._rng = random.Random(self.config.seed)
        self._transmission_history: list[TransmissionResult] = []

    @property
    def transmission_history(self) -> tuple[TransmissionResult, ...]:
        """All send outcomes, including results from internal system adapters."""
        return tuple(self._transmission_history)

    def _record(self, result: TransmissionResult) -> TransmissionResult:
        self._transmission_history.append(result)
        return result

    def send(self, event: EventEnvelope, event_loop: EventLoop) -> TransmissionResult:
        """Schedule one message, optionally with retry and duplicate delivery.

        The same immutable ``event_id`` is retained across retries and
        duplicate copies. The event loop's existing event-ID deduplication
        therefore ensures at-most-once handler execution for exact replays.
        """
        if not isinstance(event, EventEnvelope):
            raise TypeError("event must be an EventEnvelope")
        if not isinstance(event_loop, EventLoop):
            raise TypeError("event_loop must be an EventLoop")
        if event.scheduled_at != event.occurred_at:
            raise ValueError(
                "source envelope must have scheduled_at equal to occurred_at before transport"
            )

        attempt_start = event.occurred_at
        attempts: list[DeliveryAttempt] = []

        for attempt_number in range(1, self.config.max_retries + 2):
            latency = self._rng.randint(
                self.config.min_latency_days,
                self.config.max_latency_days,
            )
            attempt_arrival = SimTime(
                day=attempt_start.day + latency,
                phase=attempt_start.phase,
            )

            correlated_outage = any(
                start_day <= attempt_arrival.day <= end_day
                for start_day, end_day in self.config.outage_windows
            )
            independent_failure = (
                self._rng.random() < self.config.failure_probability
                if self.config.failure_probability > 0.0
                else False
            )
            failed = correlated_outage or independent_failure
            if failed:
                attempts.append(
                    DeliveryAttempt(
                        attempt_number=attempt_number,
                        scheduled_at=attempt_arrival,
                        outcome=AttemptOutcome.FAILED,
                    )
                )
                if attempt_number <= self.config.max_retries:
                    attempt_start = SimTime(
                        day=attempt_arrival.day + self.config.retry_delay_days,
                        phase=attempt_arrival.phase,
                    )
                    continue

                return self._record(
                    TransmissionResult(
                        event_id=event.event_id,
                        status=TransportStatus.FAILED,
                        attempts=tuple(attempts),
                        delivery_time=None,
                        duplicate_deliveries=0,
                    )
                )

            delivered_event = replace(event, scheduled_at=attempt_arrival)
            event_loop.schedule(delivered_event)
            attempts.append(
                DeliveryAttempt(
                    attempt_number=attempt_number,
                    scheduled_at=attempt_arrival,
                    outcome=AttemptOutcome.SCHEDULED,
                )
            )

            duplicate_count = 0
            if (
                self.config.duplicate_probability > 0.0
                and self._rng.random() < self.config.duplicate_probability
            ):
                duplicate_at = SimTime(
                    day=attempt_arrival.day + self.config.duplicate_delay_days,
                    phase=attempt_arrival.phase,
                )
                event_loop.schedule(replace(event, scheduled_at=duplicate_at))
                duplicate_count = 1

            return self._record(
                TransmissionResult(
                    event_id=event.event_id,
                    status=TransportStatus.SCHEDULED,
                    attempts=tuple(attempts),
                    delivery_time=attempt_arrival,
                    duplicate_deliveries=duplicate_count,
                )
            )

        # The range always includes at least the initial attempt. This guard is
        # defensive and should be unreachable unless the loop above changes.
        raise RuntimeError("transport exhausted without a delivery result")
