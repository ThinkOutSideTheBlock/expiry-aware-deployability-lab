"""Adjudication intake, evidence status, and bounded recovery decisions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_int, require_text
from .lifecycle import LifecycleAuditEntry, RecoveryApplicationStatus


class EvidenceStatus(str, Enum):
    PENDING = "pending"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class DecisionStatus(str, Enum):
    NOT_DECIDED = "not_decided"
    UPHELD = "upheld"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class AdjudicationClaimState:
    claim_id: str
    evidence_id: str


@dataclass(frozen=True, slots=True)
class AdjudicationCaseState:
    contestation_id: str
    claim_id: str
    opened_at_day: int
    evidence_status: EvidenceStatus = EvidenceStatus.PENDING
    decision_status: DecisionStatus = DecisionStatus.NOT_DECIDED
    model_merit_outcome: bool | None = None
    extension_days: int | None = None
    expected_expiry_day: int | None = None
    decision_day: int | None = None
    recovery_application_status: RecoveryApplicationStatus = (
        RecoveryApplicationStatus.NOT_APPLICABLE
    )


class AdjudicationSystem(SystemAdapter):
    """Owns case intake and modelled evidence/decision outcomes, not legal merits."""

    system_name = "adjudication"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.claims: dict[str, AdjudicationClaimState] = {}
        self.cases: dict[str, AdjudicationCaseState] = {}
        self.ignored_recovery_events: list[LifecycleAuditEntry] = []
        self._register("claim.issued", self._on_claim_issued)
        self._register("contestation.filed", self._on_contestation_filed)
        self._register("recovery.contestation_filed", self._on_recovery_contestation_filed)
        self._register("evidence.retrieved", self._on_evidence_retrieved)
        self._register("evidence.unavailable", self._on_evidence_unavailable)
        self._register("operational.recovery_applied", self._on_recovery_applied)
        self._register("operational.recovery_rejected", self._on_recovery_rejected)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        self.claims[event.claim_id] = AdjudicationClaimState(
            claim_id=event.claim_id,
            evidence_id=require_text(event.payload, "evidence_id"),
        )

    def _on_contestation_filed(self, event: EventEnvelope, loop: EventLoop) -> None:
        contestation_id = require_text(event.payload, "contestation_id")
        if contestation_id in self.cases:
            return
        claim = self.claims.get(event.claim_id)
        if claim is None:
            raise KeyError(f"adjudication system has no claim {event.claim_id!r}")
        self.cases[contestation_id] = AdjudicationCaseState(
            contestation_id=contestation_id,
            claim_id=event.claim_id,
            opened_at_day=loop.current_time.day,
        )
        self._request_evidence(event, claim.evidence_id, contestation_id)

    def _on_recovery_contestation_filed(
        self, event: EventEnvelope, loop: EventLoop
    ) -> None:
        contestation_id = require_text(event.payload, "contestation_id")
        if contestation_id in self.cases:
            return
        claim = self.claims.get(event.claim_id)
        if claim is None:
            raise KeyError(f"adjudication system has no claim {event.claim_id!r}")

        expected_expiry_day = require_int(event.payload, "expected_expiry_day")
        extension_days = require_int(event.payload, "extension_days", minimum=1)
        contestation_window_days = require_int(
            event.payload, "contestation_window_days", minimum=1
        )
        merits_outcome = event.payload.get("model_merit_outcome")
        if not isinstance(merits_outcome, bool):
            raise TypeError("payload field 'model_merit_outcome' must be a boolean")

        elapsed = loop.current_time.day - expected_expiry_day
        if elapsed < 1 or elapsed > contestation_window_days:
            self.ignored_recovery_events.append(
                LifecycleAuditEntry(
                    event_id=event.event_id,
                    event_type=event.event_type,
                    reason="recovery filing arrived outside the configured post-expiry window",
                    occurred_at=event.occurred_at,
                    received_at=loop.current_time,
                )
            )
            return

        self.cases[contestation_id] = AdjudicationCaseState(
            contestation_id=contestation_id,
            claim_id=event.claim_id,
            opened_at_day=loop.current_time.day,
            model_merit_outcome=merits_outcome,
            extension_days=extension_days,
            expected_expiry_day=expected_expiry_day,
            recovery_application_status=RecoveryApplicationStatus.PENDING,
        )
        self._request_evidence(event, claim.evidence_id, contestation_id)

    def _request_evidence(
        self, event: EventEnvelope, evidence_id: str, request_id: str
    ) -> None:
        self._emit(
            event,
            event_type="evidence.requested",
            target_system="evidence_archive",
            payload={"evidence_id": evidence_id, "request_id": request_id},
        )

    def _update_evidence_status(
        self,
        event: EventEnvelope,
        status: EvidenceStatus,
        loop: EventLoop,
    ) -> None:
        contestation_id = require_text(event.payload, "request_id")
        current = self.cases.get(contestation_id)
        if current is None:
            raise KeyError(f"adjudication case {contestation_id!r} is not open")
        updated = replace(current, evidence_status=status)

        if (
            current.recovery_application_status is RecoveryApplicationStatus.PENDING
            and status is EvidenceStatus.AVAILABLE
        ):
                assert current.model_merit_outcome is not None
                if current.model_merit_outcome:
                    updated = replace(
                        updated,
                        decision_status=DecisionStatus.UPHELD,
                        decision_day=loop.current_time.day,
                    )
                    self.cases[contestation_id] = updated
                    assert current.extension_days is not None
                    assert current.expected_expiry_day is not None
                    self._emit(
                        event,
                        event_type="recovery.upheld",
                        target_system="token_enforcement",
                        payload={
                            "contestation_id": contestation_id,
                            "expected_expiry_day": current.expected_expiry_day,
                            "extension_days": current.extension_days,
                        },
                    )
                    return
                updated = replace(
                    updated,
                    decision_status=DecisionStatus.REJECTED,
                    decision_day=loop.current_time.day,
                    recovery_application_status=RecoveryApplicationStatus.REJECTED,
                )
        # Unavailable evidence does not start adjudication; decision remains
        # NOT_DECIDED, matching the v0.2 baseline's failed-retrieval boundary.
        if (
            status is EvidenceStatus.UNAVAILABLE
            and current.recovery_application_status is RecoveryApplicationStatus.PENDING
        ):
            updated = replace(
                updated,
                recovery_application_status=RecoveryApplicationStatus.NOT_APPLICABLE,
            )
        self.cases[contestation_id] = updated

    def _on_evidence_retrieved(self, event: EventEnvelope, loop: EventLoop) -> None:
        self._update_evidence_status(event, EvidenceStatus.AVAILABLE, loop)

    def _on_evidence_unavailable(self, event: EventEnvelope, loop: EventLoop) -> None:
        self._update_evidence_status(event, EvidenceStatus.UNAVAILABLE, loop)

    def _on_recovery_applied(self, event: EventEnvelope, _: EventLoop) -> None:
        contestation_id = require_text(event.payload, "contestation_id")
        current = self.cases.get(contestation_id)
        if current is None:
            raise KeyError(f"adjudication case {contestation_id!r} is not open")
        self.cases[contestation_id] = replace(
            current,
            recovery_application_status=RecoveryApplicationStatus.APPLIED,
        )

    def _on_recovery_rejected(self, event: EventEnvelope, _: EventLoop) -> None:
        contestation_id = require_text(event.payload, "contestation_id")
        current = self.cases.get(contestation_id)
        if current is None:
            return
        self.cases[contestation_id] = replace(
            current,
            recovery_application_status=RecoveryApplicationStatus.REJECTED,
        )
