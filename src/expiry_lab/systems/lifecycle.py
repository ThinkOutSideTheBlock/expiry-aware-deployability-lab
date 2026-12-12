"""Lifecycle enums and immutable audit records for v0.3.0 recovery flows."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from expiry_lab.event_engine import SimTime


class TokenOperationStatus(str, Enum):
    NOT_ATTEMPTED = "not_attempted"
    ACCEPTED = "accepted"
    BLOCKED = "blocked"


class RenewalRequestStatus(str, Enum):
    NOT_REQUESTED = "not_requested"
    ACCEPTED_PENDING_APPLICATION = "accepted_pending_application"
    APPLIED = "applied"
    REJECTED = "rejected"


class RecoveryApplicationStatus(str, Enum):
    NOT_APPLICABLE = "not_applicable"
    PENDING = "pending"
    APPLIED = "applied"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class TokenOperationRecord:
    """One operational attempt; an accepted payment fact does not rewrite it."""

    operation_id: str
    event_id: str
    operation_type: str
    requested_at: SimTime
    processed_at: SimTime
    status: TokenOperationStatus
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class LifecycleAuditEntry:
    """A stale or rejected lifecycle message, with source and receipt times."""

    event_id: str
    event_type: str
    reason: str
    occurred_at: SimTime
    received_at: SimTime
