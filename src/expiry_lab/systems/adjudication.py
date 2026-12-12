"""Adjudication intake and evidence-status tracking (not merits adjudication)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_text


class EvidenceStatus(str, Enum):
    PENDING = "pending"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class DecisionStatus(str, Enum):
    NOT_DECIDED = "not_decided"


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


class AdjudicationSystem(SystemAdapter):
    """Owns case intake and evidence availability, not legal merits or outcomes."""

    system_name = "adjudication"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.claims: dict[str, AdjudicationClaimState] = {}
        self.cases: dict[str, AdjudicationCaseState] = {}
        self._register("claim.issued", self._on_claim_issued)
        self._register("contestation.filed", self._on_contestation_filed)
        self._register("evidence.retrieved", self._on_evidence_retrieved)
        self._register("evidence.unavailable", self._on_evidence_unavailable)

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
        self._emit(
            event,
            event_type="evidence.requested",
            target_system="evidence_archive",
            payload={
                "evidence_id": claim.evidence_id,
                "request_id": contestation_id,
            },
        )

    def _update_evidence_status(
        self, event: EventEnvelope, status: EvidenceStatus
    ) -> None:
        contestation_id = require_text(event.payload, "request_id")
        current = self.cases.get(contestation_id)
        if current is None:
            raise KeyError(f"adjudication case {contestation_id!r} is not open")
        self.cases[contestation_id] = replace(current, evidence_status=status)

    def _on_evidence_retrieved(self, event: EventEnvelope, _: EventLoop) -> None:
        self._update_evidence_status(event, EvidenceStatus.AVAILABLE)

    def _on_evidence_unavailable(self, event: EventEnvelope, _: EventLoop) -> None:
        self._update_evidence_status(event, EvidenceStatus.UNAVAILABLE)
