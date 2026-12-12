"""Servicing/issuer-side claim records and event handlers."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_amount, require_int, require_text


class ServicingStatus(str, Enum):
    ACTIVE = "active"
    SETTLED = "settled"


@dataclass(frozen=True, slots=True)
class ServicingClaimState:
    claim_id: str
    due_day: int
    operational_expiry_day: int
    amount: float
    status: ServicingStatus = ServicingStatus.ACTIVE
    settlement_day: int | None = None
    contestation_ids: tuple[str, ...] = ()


class ServicingSystem(SystemAdapter):
    """Owns servicing facts; it does not share a mutable claim object."""

    system_name = "servicing"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.claims: dict[str, ServicingClaimState] = {}
        self._register("claim.issued", self._on_claim_issued)
        self._register("payment.settled", self._on_payment_settled)
        self._register("contestation.filed", self._on_contestation_filed)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        self.claims[event.claim_id] = ServicingClaimState(
            claim_id=event.claim_id,
            due_day=require_int(event.payload, "due_day"),
            operational_expiry_day=require_int(
                event.payload, "operational_expiry_day"
            ),
            amount=require_amount(event.payload),
        )

    def _on_payment_settled(self, event: EventEnvelope, _: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"servicing system has no claim {event.claim_id!r}")
        settlement_day = require_int(event.payload, "settlement_day")
        self.claims[event.claim_id] = replace(
            current,
            status=ServicingStatus.SETTLED,
            settlement_day=settlement_day,
        )

    def _on_contestation_filed(self, event: EventEnvelope, _: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"servicing system has no claim {event.claim_id!r}")
        contestation_id = require_text(event.payload, "contestation_id")
        if contestation_id not in current.contestation_ids:
            self.claims[event.claim_id] = replace(
                current,
                contestation_ids=current.contestation_ids + (contestation_id,),
            )
