"""Evidence identity, retrieval policy, and auditable attempt records."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from expiry_lab.event_engine import SimTime, TransportStatus


class ArchiveResponseStatus(str, Enum):
    """Archive-side outcome before requester-side integrity verification."""

    AVAILABLE = "available"
    EXPIRED = "expired"
    MISSING = "missing"
    TRANSIENT_UNAVAILABLE = "transient_unavailable"


class EvidenceRetrievalStatus(str, Enum):
    """Requester-side state; AVAILABLE is deliberately not a verification state."""

    PENDING = "pending"
    RETRY_WAIT = "retry_wait"
    VERIFIED = "verified"
    EXPIRED = "expired"
    MISSING = "missing"
    TRANSIENT_UNAVAILABLE = "transient_unavailable"
    CORRUPTED = "corrupted"
    IDENTITY_MISMATCH = "identity_mismatch"
    RETRY_EXHAUSTED = "retry_exhausted"


@dataclass(frozen=True, slots=True)
class EvidenceRetrievalPolicy:
    """Deterministic application-level retry policy in logical days."""

    max_attempts: int = 3
    timeout_days: int = 2
    backoff_days: tuple[int, ...] = (1, 2)

    def __post_init__(self) -> None:
        if isinstance(self.max_attempts, bool) or not isinstance(self.max_attempts, int):
            raise TypeError("max_attempts must be an integer")
        if isinstance(self.timeout_days, bool) or not isinstance(self.timeout_days, int):
            raise TypeError("timeout_days must be an integer")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        if self.timeout_days < 1:
            raise ValueError("timeout_days must be positive")
        if not isinstance(self.backoff_days, tuple):
            raise TypeError("backoff_days must be a tuple of positive integers")
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 1
            for value in self.backoff_days
        ):
            raise ValueError("backoff_days must contain only positive integers")
        if self.max_attempts > 1 and not self.backoff_days:
            raise ValueError("backoff_days cannot be empty when retries are enabled")

    def delay_after(self, completed_attempt_number: int) -> int:
        """Return the delay before the next attempt, repeating the last value."""
        if completed_attempt_number < 1:
            raise ValueError("completed_attempt_number must be positive")
        if not self.backoff_days:
            raise ValueError("no retry delay is configured")
        index = min(completed_attempt_number - 1, len(self.backoff_days) - 1)
        return self.backoff_days[index]


@dataclass(frozen=True, slots=True)
class EvidenceRetrievalAttempt:
    """Immutable record of one application-level retrieval attempt."""

    attempt_id: str
    attempt_number: int
    requested_at: SimTime
    request_transport_status: TransportStatus
    response_status: str | None = None
    responded_at: SimTime | None = None
    timed_out_at: SimTime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.attempt_id, str) or not self.attempt_id.strip():
            raise ValueError("attempt_id must be a non-empty string")
        if (
            isinstance(self.attempt_number, bool)
            or not isinstance(self.attempt_number, int)
            or self.attempt_number < 1
        ):
            raise ValueError("attempt_number must be a positive integer")
        if not isinstance(self.requested_at, SimTime):
            raise TypeError("requested_at must be a SimTime value")
        if not isinstance(self.request_transport_status, TransportStatus):
            raise TypeError("request_transport_status must be a TransportStatus value")
