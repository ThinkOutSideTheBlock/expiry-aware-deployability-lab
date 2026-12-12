"""Payment-system ledger and settlement request handler."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_amount, require_int


class PaymentStatus(str, Enum):
    PENDING = "pending"
    SETTLED = "settled"


@dataclass(frozen=True, slots=True)
class PaymentClaimState:
    claim_id: str
    due_day: int
    amount: float
    status: PaymentStatus = PaymentStatus.PENDING
    settlement_day: int | None = None

    @property
    def settlement_delay_days(self) -> int | None:
        """Observed delay after payment maturity; ``None`` while unpaid."""
        if self.settlement_day is None:
            return None
        return max(0, self.settlement_day - self.due_day)


class PaymentSystem(SystemAdapter):
    """Owns payment status and emits settlement facts to downstream systems."""

    system_name = "payment"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.claims: dict[str, PaymentClaimState] = {}
        self._register("claim.issued", self._on_claim_issued)
        self._register("payment.settlement_requested", self._on_settlement_requested)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        self.claims[event.claim_id] = PaymentClaimState(
            claim_id=event.claim_id,
            due_day=require_int(event.payload, "due_day"),
            amount=require_amount(event.payload),
        )

    def _on_settlement_requested(self, event: EventEnvelope, loop: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"payment system has no claim {event.claim_id!r}")
        if current.status is PaymentStatus.SETTLED:
            return

        settlement_day = loop.current_time.day
        self.claims[event.claim_id] = replace(
            current,
            status=PaymentStatus.SETTLED,
            settlement_day=settlement_day,
        )
        payload = {
            "amount": current.amount,
            "settlement_day": settlement_day,
        }
        for target in ("servicing", "token_enforcement"):
            self._emit(
                event,
                event_type="payment.settled",
                target_system=target,
                payload=payload,
            )
