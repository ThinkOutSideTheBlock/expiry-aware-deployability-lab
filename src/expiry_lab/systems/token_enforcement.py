"""Token/enforcement-side operational state, separate from payment status."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_int


class OperationalStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"


class TokenPaymentStatus(str, Enum):
    UNPAID = "unpaid"
    SETTLED = "settled"


@dataclass(frozen=True, slots=True)
class TokenClaimState:
    claim_id: str
    operational_expiry_day: int
    operational_status: OperationalStatus = OperationalStatus.ACTIVE
    payment_status: TokenPaymentStatus = TokenPaymentStatus.UNPAID
    settlement_day: int | None = None


class TokenEnforcementSystem(SystemAdapter):
    """Owns operational validity and a local copy of received payment facts."""

    system_name = "token_enforcement"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.claims: dict[str, TokenClaimState] = {}
        self._register("claim.issued", self._on_claim_issued)
        self._register("payment.settled", self._on_payment_settled)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        self.claims[event.claim_id] = TokenClaimState(
            claim_id=event.claim_id,
            operational_expiry_day=require_int(
                event.payload, "operational_expiry_day"
            ),
        )

    def _on_payment_settled(self, event: EventEnvelope, _: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"token enforcement system has no claim {event.claim_id!r}")
        settlement_day = require_int(event.payload, "settlement_day")
        # Payment settlement and operational validity are intentionally distinct.
        self.claims[event.claim_id] = replace(
            current,
            payment_status=TokenPaymentStatus.SETTLED,
            settlement_day=settlement_day,
        )
