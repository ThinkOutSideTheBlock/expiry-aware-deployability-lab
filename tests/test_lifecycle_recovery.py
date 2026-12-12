"""Lifecycle, prospective recovery, stale-message, and reconciliation tests."""

from __future__ import annotations

import pytest

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport, SimTime
from expiry_lab.systems import (
    DecisionStatus,
    EvidenceStatus,
    MultiSystemRuntime,
    OperationalStatus,
    PaymentStatus,
    ReconciliationStatus,
    RecoveryApplicationStatus,
    RenewalRequestStatus,
    ServicingStatus,
    TokenOperationStatus,
    TokenPaymentStatus,
)


def make_runtime() -> MultiSystemRuntime:
    return MultiSystemRuntime(EventLoop(), MessageTransport())


def issue(runtime: MultiSystemRuntime, *, retention_day: int = 40) -> None:
    runtime.issue_claim(
        claim_id="claim-life-001",
        at=SimTime(0),
        due_day=10,
        operational_expiry_day=12,
        evidence_available_until_day=retention_day,
        amount=1250.0,
        evidence_id="evidence-life-001",
    )
    runtime.run(until=SimTime(0))


def expire(runtime: MultiSystemRuntime) -> None:
    runtime.schedule_expiry_check(claim_id="claim-life-001")
    runtime.run(until=SimTime.end_of_day(12))


def test_expiry_is_inclusive_through_end_of_expiry_day() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.schedule_expiry_check(claim_id="claim-life-001")

    runtime.request_token_operation(
        claim_id="claim-life-001",
        at=SimTime(12),
        operation_id="on-expiry-day",
    )
    runtime.run(until=SimTime(12))
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert token.operation_records[-1].status is TokenOperationStatus.ACCEPTED
    assert token.operational_status is OperationalStatus.ACTIVE

    runtime.run(until=SimTime.end_of_day(12))
    assert (
        runtime.token_enforcement.claims["claim-life-001"].operational_status
        is OperationalStatus.EXPIRED
    )

    runtime.request_token_operation(
        claim_id="claim-life-001",
        at=SimTime(13),
        operation_id="after-expiry",
    )
    runtime.run()
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert token.operation_records[-1].status is TokenOperationStatus.BLOCKED
    assert token.blocked_operation_count == 1


def test_successful_renewal_extends_both_projections_and_old_expiry_is_stale() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.schedule_expiry_check(claim_id="claim-life-001")

    runtime.request_renewal(
        claim_id="claim-life-001",
        at=SimTime(8),
        request_id="renewal-001",
        extension_days=60,
        lead_days=14,
        approved=True,
    )
    runtime.run(until=SimTime(8))

    service = runtime.servicing.claims["claim-life-001"]
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert service.renewal_status is RenewalRequestStatus.ACCEPTED_PENDING_APPLICATION
    assert service.operational_expiry_day == 12
    assert token.operational_expiry_day == 12
    assert token.pending_renewal_extension_days == 60

    runtime.run(until=SimTime.end_of_day(12))
    token = runtime.token_enforcement.claims["claim-life-001"]
    service = runtime.servicing.claims["claim-life-001"]
    assert service.renewal_status is RenewalRequestStatus.APPLIED
    assert token.operational_status is OperationalStatus.ACTIVE
    assert token.operational_expiry_day == 72
    assert service.operational_expiry_day == 72

    stale_timer = EventEnvelope(
        event_id="replayed-old-expiry-timer",
        event_type="operational.expiry_check",
        claim_id="claim-life-001",
        occurred_at=SimTime(13),
        scheduled_at=SimTime(13),
        source_system="token_enforcement",
        target_system="token_enforcement",
        correlation_id="claim-life-001",
        idempotency_key="replayed-old-expiry-timer",
        payload={"expected_expiry_day": 12},
    )
    runtime.event_loop.schedule(stale_timer)
    runtime.run(until=SimTime(13))
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert token.operational_status is OperationalStatus.ACTIVE
    assert token.operational_expiry_day == 72
    assert runtime.token_enforcement.ignored_lifecycle_events[-1].event_id == (
        "replayed-old-expiry-timer"
    )
    assert runtime.reconcile_claim("claim-life-001").status is ReconciliationStatus.CONSISTENT


def test_late_arriving_renewal_is_rejected_without_retroactive_extension() -> None:
    runtime = make_runtime()
    issue(runtime)
    expire(runtime)

    old_expiry = 12
    late_renewal = EventEnvelope(
        event_id="late-renewal-001",
        event_type="renewal.accepted",
        claim_id="claim-life-001",
        occurred_at=SimTime(8),
        scheduled_at=SimTime(13),
        source_system="servicing",
        target_system="token_enforcement",
        correlation_id="claim-life-001",
        idempotency_key="late-renewal-001",
        payload={
            "request_id": "renewal-late",
            "expected_expiry_day": old_expiry,
            "extension_days": 60,
        },
    )
    runtime.event_loop.schedule(late_renewal)
    runtime.run(until=SimTime(13))

    token = runtime.token_enforcement.claims["claim-life-001"]
    assert token.operational_status is OperationalStatus.EXPIRED
    assert token.operational_expiry_day == old_expiry
    assert runtime.token_enforcement.ignored_lifecycle_events[-1].event_id == "late-renewal-001"


def test_late_payment_fact_does_not_reactivate_expired_operational_window() -> None:
    runtime = make_runtime()
    issue(runtime)
    expire(runtime)

    runtime.request_payment_settlement(
        claim_id="claim-life-001", at=SimTime(13), request_id="cash-payment-001"
    )
    runtime.run()

    payment = runtime.payment.claims["claim-life-001"]
    service = runtime.servicing.claims["claim-life-001"]
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert payment.status is PaymentStatus.SETTLED
    assert payment.settlement_delay_days == 3
    assert service.status is ServicingStatus.SETTLED
    assert token.payment_status is TokenPaymentStatus.SETTLED
    assert token.operational_status is OperationalStatus.EXPIRED

    runtime.request_token_operation(
        claim_id="claim-life-001", at=SimTime(14), operation_id="blocked-after-payment"
    )
    runtime.run()
    assert (
        runtime.token_enforcement.claims["claim-life-001"].operation_records[-1].status
        is TokenOperationStatus.BLOCKED
    )
    with pytest.raises(ValueError, match="paid claim"):
        runtime.file_recovery_contestation(
            claim_id="claim-life-001",
            at=SimTime(15),
            contestation_id="invalid-recovery-paid",
            model_merit_outcome=True,
        )


def test_evidence_backed_recovery_reopens_only_prospectively() -> None:
    runtime = make_runtime()
    issue(runtime, retention_day=40)
    expire(runtime)

    runtime.request_token_operation(
        claim_id="claim-life-001", at=SimTime(13), operation_id="blocked-before-recovery"
    )
    runtime.run(until=SimTime(13))
    assert (
        runtime.token_enforcement.claims["claim-life-001"].operation_records[-1].status
        is TokenOperationStatus.BLOCKED
    )

    runtime.file_recovery_contestation(
        claim_id="claim-life-001",
        at=SimTime(13),
        contestation_id="recovery-001",
        model_merit_outcome=True,
        extension_days=60,
        contestation_window_days=30,
    )
    runtime.run(until=SimTime.end_of_day(13))

    token = runtime.token_enforcement.claims["claim-life-001"]
    service = runtime.servicing.claims["claim-life-001"]
    case = runtime.adjudication.cases["recovery-001"]
    assert case.evidence_status is EvidenceStatus.AVAILABLE
    assert case.decision_status is DecisionStatus.UPHELD
    assert case.recovery_application_status is RecoveryApplicationStatus.APPLIED
    assert token.operational_status is OperationalStatus.ACTIVE
    assert token.reinstated_at_day == 13
    assert token.operational_expiry_day == 73
    assert service.operational_expiry_day == 73
    assert token.blocked_operation_count == 1
    assert token.operation_records[0].status is TokenOperationStatus.BLOCKED

    runtime.request_token_operation(
        claim_id="claim-life-001", at=SimTime(14), operation_id="accepted-after-recovery"
    )
    runtime.run()
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert token.operation_records[-1].status is TokenOperationStatus.ACCEPTED
    assert token.operation_records[0].status is TokenOperationStatus.BLOCKED
    assert runtime.reconcile_claim("claim-life-001").status is ReconciliationStatus.CONSISTENT


def test_unavailable_evidence_does_not_start_adjudication_or_recovery() -> None:
    runtime = make_runtime()
    issue(runtime, retention_day=12)
    expire(runtime)

    runtime.file_recovery_contestation(
        claim_id="claim-life-001",
        at=SimTime(13),
        contestation_id="recovery-no-evidence",
        model_merit_outcome=True,
    )
    runtime.run(until=SimTime.end_of_day(13))

    case = runtime.adjudication.cases["recovery-no-evidence"]
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert case.evidence_status is EvidenceStatus.UNAVAILABLE
    assert case.decision_status is DecisionStatus.NOT_DECIDED
    assert case.recovery_application_status is RecoveryApplicationStatus.NOT_APPLICABLE
    assert token.operational_status is OperationalStatus.EXPIRED
    assert token.recovery_count == 0


def test_negative_model_merit_outcome_rejects_recovery() -> None:
    runtime = make_runtime()
    issue(runtime, retention_day=40)
    expire(runtime)

    runtime.file_recovery_contestation(
        claim_id="claim-life-001",
        at=SimTime(13),
        contestation_id="recovery-rejected",
        model_merit_outcome=False,
    )
    runtime.run(until=SimTime.end_of_day(13))

    case = runtime.adjudication.cases["recovery-rejected"]
    token = runtime.token_enforcement.claims["claim-life-001"]
    assert case.evidence_status is EvidenceStatus.AVAILABLE
    assert case.decision_status is DecisionStatus.REJECTED
    assert case.recovery_application_status is RecoveryApplicationStatus.REJECTED
    assert token.operational_status is OperationalStatus.EXPIRED
    assert token.recovery_count == 0


def test_recovery_filing_is_bounded_to_post_expiry_window() -> None:
    runtime = make_runtime()
    issue(runtime)
    expire(runtime)

    with pytest.raises(ValueError, match="1..window days"):
        runtime.file_recovery_contestation(
            claim_id="claim-life-001",
            at=SimTime(43),
            contestation_id="recovery-too-late",
            model_merit_outcome=True,
            contestation_window_days=30,
        )


def test_reconciliation_is_read_only_and_reports_missing_projections() -> None:
    runtime = make_runtime()
    report = runtime.reconcile_claim("not-issued")
    assert report.status is ReconciliationStatus.INCOMPLETE

    issue(runtime)
    before = runtime.reconcile_claim("claim-life-001")
    assert before.status is ReconciliationStatus.CONSISTENT
    # A report is an observation only; it must not change any projection.
    assert runtime.reconcile_claim("claim-life-001") == before


def test_pre_recovery_operation_delivered_after_recovery_is_not_revived() -> None:
    runtime = make_runtime()
    issue(runtime, retention_day=40)
    expire(runtime)

    runtime.file_recovery_contestation(
        claim_id="claim-life-001",
        at=SimTime(13),
        contestation_id="recovery-in-flight",
        model_merit_outcome=True,
    )
    runtime.run(until=SimTime.end_of_day(13))
    assert (
        runtime.token_enforcement.claims["claim-life-001"].operational_status
        is OperationalStatus.ACTIVE
    )

    stale_attempt = EventEnvelope(
        event_id="pre-recovery-attempt-delivered-late",
        event_type="token.operation_requested",
        claim_id="claim-life-001",
        occurred_at=SimTime(13),
        scheduled_at=SimTime(14),
        source_system="settlement_gateway",
        target_system="token_enforcement",
        correlation_id="claim-life-001",
        idempotency_key="pre-recovery-attempt-delivered-late",
        payload={"operation_id": "attempt-before-recovery", "operation_type": "settlement"},
    )
    runtime.event_loop.schedule(stale_attempt)
    runtime.run(until=SimTime(14))

    record = runtime.token_enforcement.claims["claim-life-001"].operation_records[-1]
    assert record.operation_id == "attempt-before-recovery"
    assert record.status is TokenOperationStatus.BLOCKED
    assert record.reason == "attempt_time_outside_all_operational_windows"


def test_reconciliation_detects_and_then_clears_renewal_projection_lag() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.schedule_expiry_check(claim_id="claim-life-001")
    runtime.request_renewal(
        claim_id="claim-life-001",
        at=SimTime(8),
        request_id="renewal-reconcile",
        extension_days=60,
        approved=True,
    )

    # Process request and acceptance, then stop after the token's end-of-day
    # renewal application but before its acknowledgement reaches servicing.
    runtime.run(until=SimTime(8))
    runtime.run(until=SimTime.end_of_day(12), max_events=1)
    interim = runtime.reconcile_claim("claim-life-001")
    assert interim.status is ReconciliationStatus.DIVERGENT
    assert any(
        check.name == "operational_expiry" and check.consistent is False
        for check in interim.checks
    )

    runtime.run(until=SimTime.end_of_day(12))
    final = runtime.reconcile_claim("claim-life-001")
    assert final.status is ReconciliationStatus.CONSISTENT


def test_accepted_renewal_is_not_effective_if_payment_is_settled_before_expiry() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.schedule_expiry_check(claim_id="claim-life-001")
    runtime.request_renewal(
        claim_id="claim-life-001",
        at=SimTime(8),
        request_id="renewal-but-paid",
        extension_days=60,
        approved=True,
    )
    runtime.run(until=SimTime(8))

    runtime.request_payment_settlement(
        claim_id="claim-life-001", at=SimTime(10), request_id="paid-before-expiry"
    )
    runtime.run(until=SimTime(10))
    assert (
        runtime.token_enforcement.claims["claim-life-001"].payment_status
        is TokenPaymentStatus.SETTLED
    )

    runtime.run(until=SimTime.end_of_day(12))
    token = runtime.token_enforcement.claims["claim-life-001"]
    service = runtime.servicing.claims["claim-life-001"]
    assert token.operational_status is OperationalStatus.EXPIRED
    assert token.operational_expiry_day == 12
    assert token.pending_renewal_extension_days is None
    assert service.operational_expiry_day == 12
    assert service.renewal_status is RenewalRequestStatus.REJECTED


def test_pre_expiry_operation_delivered_after_expiry_keeps_its_original_validity() -> None:
    runtime = make_runtime()
    issue(runtime)
    expire(runtime)

    delayed_valid_attempt = EventEnvelope(
        event_id="valid-expiry-day-attempt-delivered-late",
        event_type="token.operation_requested",
        claim_id="claim-life-001",
        occurred_at=SimTime(12),
        scheduled_at=SimTime(13),
        source_system="settlement_gateway",
        target_system="token_enforcement",
        correlation_id="claim-life-001",
        idempotency_key="valid-expiry-day-attempt-delivered-late",
        payload={"operation_id": "expiry-day-attempt", "operation_type": "settlement"},
    )
    runtime.event_loop.schedule(delayed_valid_attempt)
    runtime.run(until=SimTime(13))

    token = runtime.token_enforcement.claims["claim-life-001"]
    assert token.operation_records[-1].status is TokenOperationStatus.ACCEPTED
    assert token.operational_status is OperationalStatus.EXPIRED


def test_older_payment_notification_cannot_roll_back_newer_settlement_projection() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.request_payment_settlement(
        claim_id="claim-life-001", at=SimTime(11), request_id="settlement-newer"
    )
    runtime.run(until=SimTime(11))

    for target in ("servicing", "token_enforcement"):
        runtime.event_loop.schedule(
            EventEnvelope(
                event_id=f"older-payment-notice:{target}",
                event_type="payment.settled",
                claim_id="claim-life-001",
                occurred_at=SimTime(10),
                scheduled_at=SimTime(12),
                source_system="payment",
                target_system=target,
                correlation_id="claim-life-001",
                idempotency_key=f"older-payment-notice:{target}",
                payload={"amount": 1250.0, "settlement_day": 10},
            )
        )
    runtime.run(until=SimTime(12))

    assert runtime.payment.claims["claim-life-001"].settlement_day == 11
    assert runtime.servicing.claims["claim-life-001"].settlement_day == 11
    assert runtime.token_enforcement.claims["claim-life-001"].settlement_day == 11
    assert any(
        item.event_id == "older-payment-notice:token_enforcement"
        for item in runtime.token_enforcement.ignored_lifecycle_events
    )
    assert runtime.reconcile_claim("claim-life-001").status is ReconciliationStatus.CONSISTENT
