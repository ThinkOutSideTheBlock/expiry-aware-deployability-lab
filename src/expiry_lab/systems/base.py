"""Shared wiring helpers for independent simulated system adapters."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

EventHandler = Callable[[EventEnvelope, EventLoop], None]


class SystemAdapter:
    """Base wiring only; domain state remains owned by each concrete system."""

    system_name: str

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        self.event_loop = event_loop
        self.transport = transport

    def _register(self, event_type: str, handler: EventHandler) -> None:
        self.event_loop.register_handler(self.system_name, event_type, handler)

    def _emit(
        self,
        cause: EventEnvelope,
        *,
        event_type: str,
        target_system: str,
        payload: dict[str, object],
    ) -> None:
        """Emit a new target-specific envelope causally linked to ``cause``."""
        now = self.event_loop.current_time
        outbound = EventEnvelope(
            event_id=f"{cause.event_id}::{event_type}::{target_system}",
            event_type=event_type,
            claim_id=cause.claim_id,
            occurred_at=now,
            scheduled_at=now,
            source_system=self.system_name,
            target_system=target_system,
            correlation_id=cause.correlation_id,
            causation_id=cause.event_id,
            idempotency_key=(
                f"{event_type}:{cause.claim_id}:{cause.event_id}:{target_system}"
            ),
            payload=payload,
        )
        self.transport.send(outbound, self.event_loop)


def require_int(payload: Mapping[str, object], key: str, *, minimum: int = 0) -> int:
    """Read an integer field from an event payload with strict bool handling."""
    try:
        value = payload[key]  # type: ignore[index]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"missing required integer payload field: {key}") from exc
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"payload field {key!r} must be an integer")
    if value < minimum:
        raise ValueError(f"payload field {key!r} must be >= {minimum}")
    return value


def require_text(payload: Mapping[str, object], key: str) -> str:
    """Read a non-empty string field from an event payload."""
    try:
        value = payload[key]  # type: ignore[index]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"missing required text payload field: {key}") from exc
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"payload field {key!r} must be a non-empty string")
    return value


def require_amount(payload: Mapping[str, object], key: str = "amount") -> float:
    """Read a finite, positive numeric amount from an event payload."""
    import math

    try:
        value = payload[key]  # type: ignore[index]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"missing required amount payload field: {key}") from exc
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"payload field {key!r} must be numeric")
    amount = float(value)
    if not math.isfinite(amount) or amount <= 0.0:
        raise ValueError(f"payload field {key!r} must be finite and positive")
    return amount
