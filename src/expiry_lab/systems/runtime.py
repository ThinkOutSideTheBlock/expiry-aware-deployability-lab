"""Composition root for the five independent v0.3.0 system adapters."""

from __future__ import annotations

from expiry_lab.event_engine import (
    EventEnvelope,
    EventLoop,
    MessageTransport,
    RunResult,
    SimTime,
)

from .adjudication import AdjudicationSystem
from .evidence_archive import EvidenceArchiveSystem
from .payment import PaymentSystem
from .servicing import ServicingSystem
from .token_enforcement import TokenEnforcementSystem

SYSTEM_NAMES = (
    "servicing",
    "payment",
    "token_enforcement",
    "evidence_archive",
    "adjudication",
)


class MultiSystemRuntime:
    """Wire separate state owners to one deterministic event loop/transport.

    This class coordinates delivery only. It deliberately stores no aggregate
    claim state; each system owns its own local record and applies incoming facts
    through its registered handler.
    """

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        self.event_loop = event_loop
        self.transport = transport
        self.servicing = ServicingSystem(event_loop, transport)
        self.payment = PaymentSystem(event_loop, transport)
        self.token_enforcement = TokenEnforcementSystem(event_loop, transport)
        self.evidence_archive = EvidenceArchiveSystem(event_loop, transport)
        self.adjudication = AdjudicationSystem(event_loop, transport)

    def _send_command(
        self,
        *,
        event_id: str,
        event_type: str,
        claim_id: str,
        target_system: str,
        at: SimTime,
        payload: dict[str, object],
        idempotency_key: str,
    ) -> None:
        if at < self.event_loop.current_time:
            raise ValueError("command time cannot precede the event loop current time")
        event = EventEnvelope(
            event_id=event_id,
            event_type=event_type,
            claim_id=claim_id,
            occurred_at=at,
            scheduled_at=at,
            source_system="workflow_coordinator",
            target_system=target_system,
            correlation_id=claim_id,
            idempotency_key=idempotency_key,
            payload=payload,
        )
        self.transport.send(event, self.event_loop)

    def issue_claim(
        self,
        *,
        claim_id: str,
        at: SimTime,
        due_day: int,
        operational_expiry_day: int,
        evidence_available_until_day: int,
        amount: float,
        evidence_id: str,
    ) -> None:
        """Broadcast claim terms as separate target-specific envelopes."""
        payload: dict[str, object] = {
            "due_day": due_day,
            "operational_expiry_day": operational_expiry_day,
            "evidence_available_until_day": evidence_available_until_day,
            "amount": amount,
            "evidence_id": evidence_id,
        }
        for target in SYSTEM_NAMES:
            self._send_command(
                event_id=f"claim-issued:{claim_id}:{target}",
                event_type="claim.issued",
                claim_id=claim_id,
                target_system=target,
                at=at,
                payload=payload,
                idempotency_key=f"claim.issued:{claim_id}",
            )

    def request_payment_settlement(
        self, *, claim_id: str, at: SimTime, request_id: str
    ) -> None:
        self._send_command(
            event_id=f"payment-settlement-request:{claim_id}:{request_id}",
            event_type="payment.settlement_requested",
            claim_id=claim_id,
            target_system="payment",
            at=at,
            payload={"request_id": request_id},
            idempotency_key=f"payment.settlement_requested:{claim_id}:{request_id}",
        )

    def file_contestation(
        self, *, claim_id: str, at: SimTime, contestation_id: str
    ) -> None:
        payload: dict[str, object] = {"contestation_id": contestation_id}
        for target in ("servicing", "adjudication"):
            self._send_command(
                event_id=f"contestation-filed:{claim_id}:{contestation_id}:{target}",
                event_type="contestation.filed",
                claim_id=claim_id,
                target_system=target,
                at=at,
                payload=payload,
                idempotency_key=f"contestation.filed:{claim_id}:{contestation_id}",
            )

    def run(
        self,
        *,
        until: SimTime | None = None,
        max_events: int | None = None,
    ) -> RunResult:
        return self.event_loop.run(until=until, max_events=max_events)
