"""Integration tests for independent v0.3.0 system state and message flow."""

from __future__ import annotations

from expiry_lab.event_engine import EventLoop, MessageTransport, SimTime, TransportConfig
from expiry_lab.systems import (
    DecisionStatus,
    EvidenceStatus,
    MultiSystemRuntime,
    OperationalStatus,
    PaymentStatus,
    ServicingStatus,
    TokenPaymentStatus,
)


def make_runtime(
    transport_config: TransportConfig | None = None,
) -> MultiSystemRuntime:
    return MultiSystemRuntime(
        EventLoop(),
        MessageTransport(transport_config or TransportConfig()),
    )


def issue(runtime: MultiSystemRuntime, *, retention_day: int = 20) -> None:
    runtime.issue_claim(
        claim_id="claim-001",
        at=SimTime(0),
        due_day=10,
        operational_expiry_day=12,
        evidence_available_until_day=retention_day,
        amount=1250.0,
        evidence_id="evidence-001",
    )


def test_claim_issuance_creates_five_independent_local_records() -> None:
    runtime = make_runtime()
    issue(runtime)
    result = runtime.run()

    assert result.events_processed == 5
    assert set(runtime.servicing.claims) == {"claim-001"}
    assert set(runtime.payment.claims) == {"claim-001"}
    assert set(runtime.token_enforcement.claims) == {"claim-001"}
    assert set(runtime.evidence_archive.records) == {"claim-001"}
    assert set(runtime.adjudication.claims) == {"claim-001"}

    local_records = [
        runtime.servicing.claims["claim-001"],
        runtime.payment.claims["claim-001"],
        runtime.token_enforcement.claims["claim-001"],
        runtime.evidence_archive.records["claim-001"],
        runtime.adjudication.claims["claim-001"],
    ]
    assert len({id(record) for record in local_records}) == 5
    assert runtime.servicing.claims["claim-001"].amount == 1250.0
    assert runtime.payment.claims["claim-001"].amount == 1250.0
    assert runtime.token_enforcement.claims["claim-001"].operational_expiry_day == 12
    assert runtime.evidence_archive.records["claim-001"].evidence_id == "evidence-001"


def test_payment_settlement_propagates_as_messages_without_merging_clocks() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.run()

    runtime.request_payment_settlement(
        claim_id="claim-001", at=SimTime(3), request_id="settlement-001"
    )
    result = runtime.run()

    assert result.events_processed == 3
    assert runtime.payment.claims["claim-001"].status is PaymentStatus.SETTLED
    assert runtime.servicing.claims["claim-001"].status is ServicingStatus.SETTLED
    token_state = runtime.token_enforcement.claims["claim-001"]
    assert token_state.payment_status is TokenPaymentStatus.SETTLED
    assert token_state.operational_status is OperationalStatus.ACTIVE
    assert token_state.operational_expiry_day == 12


def test_contestation_requests_evidence_and_updates_adjudication_case() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.run()

    runtime.file_contestation(
        claim_id="claim-001", at=SimTime(4), contestation_id="contest-001"
    )
    result = runtime.run()

    case = runtime.adjudication.cases["contest-001"]
    assert case.evidence_status is EvidenceStatus.AVAILABLE
    assert case.decision_status is DecisionStatus.NOT_DECIDED
    assert runtime.servicing.claims["claim-001"].contestation_ids == ("contest-001",)
    assert runtime.evidence_archive.records["claim-001"].retrieval_requests == 1
    assert runtime.evidence_archive.records["claim-001"].successful_retrievals == 1
    assert result.events_processed == 4


def test_evidence_is_available_on_retention_end_day_but_not_after() -> None:
    available_runtime = make_runtime()
    issue(available_runtime, retention_day=5)
    available_runtime.run()
    available_runtime.file_contestation(
        claim_id="claim-001", at=SimTime(5), contestation_id="contest-on-boundary"
    )
    available_runtime.run()
    assert (
        available_runtime.adjudication.cases["contest-on-boundary"].evidence_status
        is EvidenceStatus.AVAILABLE
    )

    expired_runtime = make_runtime()
    issue(expired_runtime, retention_day=5)
    expired_runtime.run()
    expired_runtime.file_contestation(
        claim_id="claim-001", at=SimTime(6), contestation_id="contest-after-boundary"
    )
    expired_runtime.run()
    assert (
        expired_runtime.adjudication.cases["contest-after-boundary"].evidence_status
        is EvidenceStatus.UNAVAILABLE
    )


def test_transport_duplicates_do_not_create_duplicate_local_claim_records() -> None:
    runtime = make_runtime(
        TransportConfig(duplicate_probability=1.0, duplicate_delay_days=0, seed=7)
    )
    issue(runtime)
    result = runtime.run()

    assert result.events_processed == 5
    assert result.duplicates_dropped == 5
    assert len(runtime.servicing.claims) == 1
    assert len(runtime.payment.claims) == 1
    assert len(runtime.token_enforcement.claims) == 1
    assert len(runtime.evidence_archive.records) == 1
    assert len(runtime.adjudication.claims) == 1


def test_same_claim_idempotency_key_is_scoped_per_target_system() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.run()

    # Each system receives the same business idempotency key on its own
    # target-specific envelope; all five systems must process their own copy.
    assert len(runtime.servicing.claims) == 1
    assert len(runtime.payment.claims) == 1
    assert len(runtime.token_enforcement.claims) == 1
    assert len(runtime.evidence_archive.records) == 1
    assert len(runtime.adjudication.claims) == 1


def test_internal_system_emissions_retain_failed_transport_results() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.run()

    runtime.request_payment_settlement(
        claim_id="claim-001", at=SimTime(3), request_id="settlement-with-failure"
    )
    runtime.transport.config = TransportConfig(
        failure_probability=1.0, max_retries=1, seed=11
    )
    runtime.run(until=SimTime(3))

    failed = [
        result
        for result in runtime.transport.transmission_history
        if result.status.value == "failed"
    ]
    assert len(failed) == 2
    assert {result.event_id for result in failed} == {
        (
            "payment-settlement-request:claim-001:settlement-with-failure:"
            ":payment.settled::servicing"
        ),
        (
            "payment-settlement-request:claim-001:settlement-with-failure:"
            ":payment.settled::token_enforcement"
        ),
    }
    assert all(result.retry_count == 1 for result in failed)
    assert all(len(result.attempts) == 2 for result in failed)
