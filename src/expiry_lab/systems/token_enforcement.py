"""Token/enforcement-side operational state and lifecycle guards."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport, SimTime

from .base import SystemAdapter, require_int, require_text
from .lifecycle import LifecycleAuditEntry, TokenOperationRecord, TokenOperationStatus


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
    renewal_count: int = 0
    recovery_count: int = 0
    pending_renewal_request_id: str | None = None
    pending_renewal_extension_days: int | None = None
    reinstated_at_day: int | None = None
    accepted_operation_count: int = 0
    blocked_operation_count: int = 0
    operation_records: tuple[TokenOperationRecord, ...] = ()
    validity_windows: tuple[tuple[SimTime, SimTime], ...] = ()


class TokenEnforcementSystem(SystemAdapter):
    """Owns operational validity, separately from payment and servicing facts."""

    system_name = "token_enforcement"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.claims: dict[str, TokenClaimState] = {}
        self.ignored_lifecycle_events: list[LifecycleAuditEntry] = []
        self._register("claim.issued", self._on_claim_issued)
        self._register("payment.settled", self._on_payment_settled)
        self._register("operational.expiry_check", self._on_expiry_check)
        self._register("renewal.accepted", self._on_renewal_accepted)
        self._register("recovery.upheld", self._on_recovery_upheld)
        self._register("token.operation_requested", self._on_token_operation_requested)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        expiry_day = require_int(event.payload, "operational_expiry_day")
        self.claims[event.claim_id] = TokenClaimState(
            claim_id=event.claim_id,
            operational_expiry_day=expiry_day,
            validity_windows=((event.occurred_at, SimTime.end_of_day(expiry_day)),),
        )

    def _on_payment_settled(self, event: EventEnvelope, _: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"token enforcement system has no claim {event.claim_id!r}")
        settlement_day = require_int(event.payload, "settlement_day")
        if current.settlement_day is not None and settlement_day < current.settlement_day:
            self._record_ignored(event, "older payment fact cannot replace a newer settlement")
            return
        # A cash/payment fact can be true even when a token operation is expired.
        self.claims[event.claim_id] = replace(
            current,
            payment_status=TokenPaymentStatus.SETTLED,
            settlement_day=settlement_day,
        )

    def schedule_expiry_check(self, claim_id: str) -> str:
        """Schedule a local end-of-day timer; this is not a transported message."""
        current = self.claims.get(claim_id)
        if current is None:
            raise KeyError(f"token enforcement system has no claim {claim_id!r}")
        expiry_at = SimTime.end_of_day(current.operational_expiry_day)
        if expiry_at < self.event_loop.current_time:
            raise ValueError("cannot schedule expiry check in the simulated past")
        event_id = f"operational-expiry:{claim_id}:{current.operational_expiry_day}"
        event = EventEnvelope(
            event_id=event_id,
            event_type="operational.expiry_check",
            claim_id=claim_id,
            occurred_at=self.event_loop.current_time,
            scheduled_at=expiry_at,
            source_system=self.system_name,
            target_system=self.system_name,
            correlation_id=claim_id,
            idempotency_key=event_id,
            payload={"expected_expiry_day": current.operational_expiry_day},
        )
        self.event_loop.schedule(event)
        return event_id

    def _on_expiry_check(self, event: EventEnvelope, loop: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"token enforcement system has no claim {event.claim_id!r}")
        expected_expiry_day = require_int(event.payload, "expected_expiry_day")
        if (
            expected_expiry_day != current.operational_expiry_day
            or current.operational_status is OperationalStatus.EXPIRED
        ):
            self._record_ignored(event, "stale expiry timer does not match the current window")
            return
        if loop.current_time < SimTime.end_of_day(current.operational_expiry_day):
            self._record_ignored(event, "expiry timer arrived before the end-of-day boundary")
            return

        # A renewal request is only effective at the original boundary if the
        # token's local payment projection is still unpaid. This is an
        # intentionally asynchronous local-view rule; delayed payment facts can
        # create temporary projection lag and are surfaced by reconciliation.
        if (
            current.pending_renewal_extension_days is not None
            and current.payment_status is TokenPaymentStatus.UNPAID
        ):
            extension_days = current.pending_renewal_extension_days
            new_expiry_day = current.operational_expiry_day + extension_days
            if not current.validity_windows:
                raise RuntimeError("token claim has no initial operational validity window")
            extended_windows = current.validity_windows[:-1] + (
                (current.validity_windows[-1][0], SimTime.end_of_day(new_expiry_day)),
            )
            self.claims[event.claim_id] = replace(
                current,
                operational_expiry_day=new_expiry_day,
                pending_renewal_request_id=None,
                pending_renewal_extension_days=None,
                validity_windows=extended_windows,
            )
            self._schedule_expiry_check_for_day(event.claim_id, new_expiry_day)
            self._emit(
                event,
                event_type="operational.window_extended",
                target_system="servicing",
                payload={
                    "request_id": current.pending_renewal_request_id or "renewal",
                    "operational_expiry_day": new_expiry_day,
                },
            )
            return

        self.claims[event.claim_id] = replace(
            current,
            operational_status=OperationalStatus.EXPIRED,
            pending_renewal_request_id=None,
            pending_renewal_extension_days=None,
        )
        if current.pending_renewal_extension_days is not None:
            self._emit(
                event,
                event_type="operational.renewal_rejected",
                target_system="servicing",
                payload={"reason": "payment_not_unpaid_at_expiry"},
            )

    def _on_renewal_accepted(self, event: EventEnvelope, loop: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"token enforcement system has no claim {event.claim_id!r}")
        expected_expiry_day = require_int(event.payload, "expected_expiry_day")
        extension_days = require_int(event.payload, "extension_days", minimum=1)
        valid = (
            current.operational_status is OperationalStatus.ACTIVE
            and current.payment_status is TokenPaymentStatus.UNPAID
            and current.renewal_count == 0
            and expected_expiry_day == current.operational_expiry_day
            and loop.current_time.day <= current.operational_expiry_day
            and loop.current_time <= SimTime.end_of_day(current.operational_expiry_day)
        )
        if not valid:
            self._record_ignored(
                event,
                "renewal arrived after expiry or no longer matches current state",
            )
            self._emit(
                event,
                event_type="operational.renewal_rejected",
                target_system="servicing",
                payload={"reason": "stale_or_ineligible_renewal"},
            )
            return

        request_id = require_text(event.payload, "request_id")
        self.claims[event.claim_id] = replace(
            current,
            renewal_count=1,
            pending_renewal_request_id=request_id,
            pending_renewal_extension_days=extension_days,
        )

    def _on_recovery_upheld(self, event: EventEnvelope, loop: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"token enforcement system has no claim {event.claim_id!r}")
        extension_days = require_int(event.payload, "extension_days", minimum=1)
        contestation_id = require_text(event.payload, "contestation_id")
        expected_expiry_day = require_int(event.payload, "expected_expiry_day")
        valid = (
            current.operational_status is OperationalStatus.EXPIRED
            and current.payment_status is TokenPaymentStatus.UNPAID
            and current.recovery_count == 0
            and expected_expiry_day == current.operational_expiry_day
            and loop.current_time.day > current.operational_expiry_day
        )
        if not valid:
            self._record_ignored(
                event,
                "recovery cannot reopen a paid, active, or superseded claim",
            )
            self._emit(
                event,
                event_type="operational.recovery_rejected",
                target_system="adjudication",
                payload={
                    "contestation_id": contestation_id,
                    "reason": "state_changed_before_application",
                },
            )
            return

        # Prospective recovery starts in the next logical phase after the
        # decision is applied. Earlier attempted operations cannot become valid
        # merely because their messages arrive after reinstatement.
        new_expiry_day = loop.current_time.day + extension_days
        prospective_start = SimTime(
            day=loop.current_time.day,
            phase=loop.current_time.phase + 1,
        )
        self.claims[event.claim_id] = replace(
            current,
            operational_status=OperationalStatus.ACTIVE,
            operational_expiry_day=new_expiry_day,
            recovery_count=1,
            reinstated_at_day=loop.current_time.day,
            validity_windows=current.validity_windows
            + ((prospective_start, SimTime.end_of_day(new_expiry_day)),),
        )
        self._schedule_expiry_check_for_day(event.claim_id, new_expiry_day)
        payload = {
            "contestation_id": contestation_id,
            "operational_expiry_day": new_expiry_day,
            "reinstated_at_day": loop.current_time.day,
        }
        self._emit(
            event,
            event_type="operational.window_reinstated",
            target_system="servicing",
            payload=payload,
        )
        self._emit(
            event,
            event_type="operational.recovery_applied",
            target_system="adjudication",
            payload=payload,
        )

    def _on_token_operation_requested(self, event: EventEnvelope, loop: EventLoop) -> None:
        current = self.claims.get(event.claim_id)
        if current is None:
            raise KeyError(f"token enforcement system has no claim {event.claim_id!r}")
        operation_id = require_text(event.payload, "operation_id")
        operation_type = require_text(event.payload, "operation_type")
        # Eligibility is evaluated at the operation's source/attempt time, not
        # at delivery time. This preserves valid pre-expiry attempts while
        # preventing post-expiry attempts from being revived by late delivery.
        in_window = any(
            start <= event.occurred_at <= end
            for start, end in current.validity_windows
        )
        status = TokenOperationStatus.ACCEPTED if in_window else TokenOperationStatus.BLOCKED
        reason = None if in_window else "attempt_time_outside_all_operational_windows"
        record = TokenOperationRecord(
            operation_id=operation_id,
            event_id=event.event_id,
            operation_type=operation_type,
            requested_at=event.occurred_at,
            processed_at=loop.current_time,
            status=status,
            reason=reason,
        )
        self.claims[event.claim_id] = replace(
            current,
            accepted_operation_count=current.accepted_operation_count + int(in_window),
            blocked_operation_count=current.blocked_operation_count + int(not in_window),
            operation_records=current.operation_records + (record,),
        )

    def _schedule_expiry_check_for_day(self, claim_id: str, expiry_day: int) -> str:
        expiry_at = SimTime.end_of_day(expiry_day)
        if expiry_at < self.event_loop.current_time:
            raise ValueError("cannot schedule expiry check in the simulated past")
        event_id = f"operational-expiry:{claim_id}:{expiry_day}"
        event = EventEnvelope(
            event_id=event_id,
            event_type="operational.expiry_check",
            claim_id=claim_id,
            occurred_at=self.event_loop.current_time,
            scheduled_at=expiry_at,
            source_system=self.system_name,
            target_system=self.system_name,
            correlation_id=claim_id,
            idempotency_key=event_id,
            payload={"expected_expiry_day": expiry_day},
        )
        self.event_loop.schedule(event)
        return event_id

    def _record_ignored(self, event: EventEnvelope, reason: str) -> None:
        self.ignored_lifecycle_events.append(
            LifecycleAuditEntry(
                event_id=event.event_id,
                event_type=event.event_type,
                reason=reason,
                occurred_at=event.occurred_at,
                received_at=self.event_loop.current_time,
            )
        )
