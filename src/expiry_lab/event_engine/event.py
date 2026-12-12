"""Immutable message/event envelope used by the event simulator."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from .clock import SimTime


@dataclass(frozen=True, slots=True)
class EventEnvelope:
    """An event scheduled for delivery to one simulated subsystem.

    ``occurred_at`` is when the source says the underlying fact occurred.
    ``scheduled_at`` is when this envelope is delivered to the target system.
    Keeping both timestamps explicit permits delayed and out-of-order delivery
    without rewriting the source event's time.
    """

    event_id: str
    event_type: str
    claim_id: str
    occurred_at: SimTime
    scheduled_at: SimTime
    source_system: str
    target_system: str
    correlation_id: str
    causation_id: str | None = None
    idempotency_key: str | None = None
    priority: int = 0
    payload: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        required = {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "claim_id": self.claim_id,
            "source_system": self.source_system,
            "target_system": self.target_system,
            "correlation_id": self.correlation_id,
        }
        for field_name, value in required.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")

        if self.causation_id is not None and (
            not isinstance(self.causation_id, str) or not self.causation_id.strip()
        ):
            raise ValueError("causation_id must be a non-empty string when supplied")
        if self.idempotency_key is not None and (
            not isinstance(self.idempotency_key, str) or not self.idempotency_key.strip()
        ):
            raise ValueError("idempotency_key must be a non-empty string when supplied")
        if not isinstance(self.occurred_at, SimTime) or not isinstance(
            self.scheduled_at, SimTime
        ):
            raise TypeError("occurred_at and scheduled_at must be SimTime values")
        if self.scheduled_at < self.occurred_at:
            raise ValueError("scheduled_at cannot precede occurred_at")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise TypeError("priority must be an integer")

        payload_copy = dict(self.payload)
        # The event log is intended to be serialisable and reproducible. Reject
        # NaN/Infinity and custom Python objects at the boundary, not at export.
        try:
            json.dumps(payload_copy, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain JSON-serialisable values") from exc
        object.__setattr__(self, "payload", MappingProxyType(payload_copy))
