"""Servicing/issuer-side claim records and lifecycle request handling."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_amount, require_int, require_text
from .lifecycle import RenewalRequestStatus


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
    renewal_status: RenewalRequestStatus = RenewalRequestStatus.NOT_REQUESTED
    renewal_count: int = 0
    recovery_count: int = 0


class ServicingSystem(SystemAdapter):
    """Owns servicing facts and renewal requests, not token operational state."""

    system_name = "servicing"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.claims: dict[str, ServicingClaimState] = {}
        self._register("claim.issued", self._on_claim_issued)
        self._register("payment.settled", self._on_payment_settled)
        self._register("contestation.filed", self._on_contestation_filed)
        self._register("recovery.contestation_filed", self._on_contestation_filed)
        self._register("renewal.requested", self._on_renewal_requested)
        self._register("operational.window_extended", self._on_operational_window_extended)
        self._register("operational.window_reinstated", self._on_operational_window_reinstated)
        self._register("operational.renewal_rejected", self._on_operational_renewal_rejected)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        self.claims[event.claim_id] = ServicingClaimState(
            claim_id=event.claim_id,
            due_day=require_int(event.payload, "due_day"),
            operational_expiry_day=require_int(event.payload, "operational_expiry_day"),
            amount=require_amount(event.payload),
        )

    def _on_payment_settled(self, event: EventEnvelope, _: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"servicing system has no claim {event.claim_id!r}")
        settlement_day = require_int(event.payload, "settlement_day")
        if current.settlement_day is not None and settlement_day < current.settlement_day:
            # A delayed older fact must not roll a finalised payment projection back.
            return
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

    def _on_renewal_requested(self, event: EventEnvelope, loop: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"servicing system has no claim {event.claim_id!r}")
        request_id = require_text(event.payload, "request_id")
        extension_days = require_int(event.payload, "extension_days", minimum=1)
        lead_days = require_int(event.payload, "lead_days")
        approved = event.payload.get("approved")
        if not isinstance(approved, bool):
            raise TypeError("payload field 'approved' must be a boolean")

        expiry_day = current.operational_expiry_day
        in_request_window = (
            expiry_day - lead_days <= loop.current_time.day <= expiry_day
        )
        eligible = (
            current.status is ServicingStatus.ACTIVE
            and current.renewal_count == 0
            and current.renewal_status is RenewalRequestStatus.NOT_REQUESTED
            and in_request_window
        )
        if not eligible or not approved:
            self.claims[event.claim_id] = replace(
                current,
                renewal_status=RenewalRequestStatus.REJECTED,
            )
            return

        self.claims[event.claim_id] = replace(
            current,
            renewal_status=RenewalRequestStatus.ACCEPTED_PENDING_APPLICATION,
            renewal_count=1,
        )
        self._emit(
            event,
            event_type="renewal.accepted",
            target_system="token_enforcement",
            payload={
                "request_id": request_id,
                "expected_expiry_day": expiry_day,
                "extension_days": extension_days,
            },
        )

    def _on_operational_window_extended(self, event: EventEnvelope, _: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"servicing system has no claim {event.claim_id!r}")
        new_expiry_day = require_int(event.payload, "operational_expiry_day")
        if new_expiry_day > current.operational_expiry_day:
            self.claims[event.claim_id] = replace(
                current,
                operational_expiry_day=new_expiry_day,
                renewal_status=RenewalRequestStatus.APPLIED,
            )

    def _on_operational_window_reinstated(
        self, event: EventEnvelope, _: EventLoop
    ) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"servicing system has no claim {event.claim_id!r}")
        new_expiry_day = require_int(event.payload, "operational_expiry_day")
        if new_expiry_day > current.operational_expiry_day:
            self.claims[event.claim_id] = replace(
                current,
                operational_expiry_day=new_expiry_day,
                recovery_count=current.recovery_count + 1,
            )

    def _on_operational_renewal_rejected(
        self, event: EventEnvelope, _: EventLoop
    ) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            return
        self.claims[event.claim_id] = replace(
            current,
            renewal_status=RenewalRequestStatus.REJECTED,
        )
