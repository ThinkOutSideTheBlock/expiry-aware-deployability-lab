"""v0.6.0 evidence commitment, verification, retry, and recovery invariants."""

from __future__ import annotations

from dataclasses import replace
import hashlib

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport, SimTime, TransportConfig
from expiry_lab.systems import (
    DecisionStatus,
    EvidenceRetrievalPolicy,
    EvidenceRetrievalStatus,
    EvidenceStatus,
    MultiSystemRuntime,
    OperationalStatus,
    ReconciliationStatus,
    RecoveryApplicationStatus,
)


def make_runtime(
    transport_config: TransportConfig | None = None,
    retrieval_policy: EvidenceRetrievalPolicy | None = None,
) -> MultiSystemRuntime:
    return MultiSystemRuntime(
        EventLoop(),
        MessageTransport(transport_config or TransportConfig()),
        retrieval_policy,
    )


def issue(
    runtime: MultiSystemRuntime,
    *,
    retention_day: int = 40,
    evidence_content: bytes = b"evidence fixture\x00exact bytes\n",
    evidence_version: int = 7,
    transient_failures: int = 0,
) -> None:
    runtime.issue_claim(
        claim_id="claim-v060",
        at=SimTime(0),
        due_day=10,
        operational_expiry_day=12,
        evidence_available_until_day=retention_day,
        amount=1250.0,
        evidence_id="evidence-v060",
        evidence_version=evidence_version,
        evidence_content=evidence_content,
        evidence_transient_failures=transient_failures,
    )
    runtime.run(until=SimTime(0))


def open_contestation(
    runtime: MultiSystemRuntime,
    *,
    at_day: int = 1,
    contestation_id: str = "case-v060",
) -> None:
    runtime.file_contestation(
        claim_id="claim-v060",
        at=SimTime(at_day),
        contestation_id=contestation_id,
    )
    runtime.run()


def test_issuance_persists_exact_bytes_version_and_separate_commitment() -> None:
    content = b"raw artifact\r\nsecond line\x00"
    runtime = make_runtime()
    issue(runtime, evidence_content=content, evidence_version=4)

    archive = runtime.evidence_archive.records["claim-v060"]
    adjudication_claim = runtime.adjudication.claims["claim-v060"]
    expected = hashlib.sha256(content).hexdigest()

    assert archive.evidence_content == content
    assert archive.evidence_version == 4
    assert archive.committed_sha256 == expected
    assert adjudication_claim.evidence_version == 4
    assert adjudication_claim.expected_sha256 == expected
    assert archive.content_sha256 == expected


def test_successful_retrieval_requires_exact_byte_digest_verification() -> None:
    runtime = make_runtime()
    issue(runtime)
    open_contestation(runtime)

    case = runtime.adjudication.cases["case-v060"]
    expected = runtime.adjudication.claims["claim-v060"].expected_sha256
    assert case.evidence_status is EvidenceStatus.AVAILABLE
    assert case.retrieval_status is EvidenceRetrievalStatus.VERIFIED
    assert case.verified_sha256 == expected
    assert case.verified_at is not None
    assert case.retrieval_closed is True
    assert len(case.retrieval_attempts) == 1
    assert case.retrieval_attempts[0].attempt_id == "case-v060:attempt:1"
    assert runtime.reconcile_claim("claim-v060").status is ReconciliationStatus.CONSISTENT


def test_archive_retention_end_day_remains_inclusive() -> None:
    available = make_runtime()
    issue(available, retention_day=3)
    open_contestation(available, at_day=3, contestation_id="on-boundary")
    assert (
        available.adjudication.cases["on-boundary"].retrieval_status
        is EvidenceRetrievalStatus.VERIFIED
    )

    expired = make_runtime()
    issue(expired, retention_day=3)
    open_contestation(expired, at_day=4, contestation_id="after-boundary")
    assert (
        expired.adjudication.cases["after-boundary"].retrieval_status
        is EvidenceRetrievalStatus.EXPIRED
    )


def test_missing_archive_record_is_a_typed_result_not_a_handler_exception() -> None:
    runtime = make_runtime()
    issue(runtime)
    del runtime.evidence_archive.records["claim-v060"]

    open_contestation(runtime)

    case = runtime.adjudication.cases["case-v060"]
    assert case.retrieval_status is EvidenceRetrievalStatus.MISSING
    assert case.evidence_status is EvidenceStatus.UNAVAILABLE
    assert case.decision_status is DecisionStatus.NOT_DECIDED


def test_transient_archive_failure_uses_application_retry_with_unique_attempt_id() -> None:
    runtime = make_runtime()
    issue(runtime, transient_failures=1)
    open_contestation(runtime)

    case = runtime.adjudication.cases["case-v060"]
    assert case.retrieval_status is EvidenceRetrievalStatus.VERIFIED
    assert [attempt.attempt_number for attempt in case.retrieval_attempts] == [1, 2]
    assert [attempt.attempt_id for attempt in case.retrieval_attempts] == [
        "case-v060:attempt:1",
        "case-v060:attempt:2",
    ]
    assert case.retrieval_attempts[0].response_status == "transient_unavailable"
    assert case.retrieval_attempts[1].response_status == "available"


def test_corrupted_archive_bytes_fail_integrity_even_when_archive_reports_its_own_digest() -> None:
    runtime = make_runtime()
    issue(runtime)
    record = runtime.evidence_archive.records["claim-v060"]
    runtime.evidence_archive.records["claim-v060"] = replace(
        record,
        evidence_content=b"changed after issuance",
    )

    open_contestation(runtime)

    case = runtime.adjudication.cases["case-v060"]
    assert case.retrieval_status is EvidenceRetrievalStatus.CORRUPTED
    assert case.evidence_status is EvidenceStatus.UNAVAILABLE
    assert case.verified_sha256 is None


def test_evidence_version_mismatch_is_rejected_before_adjudication() -> None:
    runtime = make_runtime()
    issue(runtime)
    record = runtime.evidence_archive.records["claim-v060"]
    runtime.evidence_archive.records["claim-v060"] = replace(
        record,
        evidence_version=record.evidence_version + 1,
    )

    open_contestation(runtime)

    assert (
        runtime.adjudication.cases["case-v060"].retrieval_status
        is EvidenceRetrievalStatus.IDENTITY_MISMATCH
    )


def test_permanent_request_transport_failure_exhausts_application_attempts() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.file_contestation(
        claim_id="claim-v060",
        at=SimTime(1),
        contestation_id="transport-exhausted",
    )
    # Process servicing's copy first, then make the adjudication-to-archive
    # request transport fail. The coordinator's two file events are separate.
    runtime.run(max_events=1)
    runtime.transport.config = TransportConfig(failure_probability=1.0, max_retries=0, seed=9)
    runtime.run()

    case = runtime.adjudication.cases["transport-exhausted"]
    assert case.retrieval_status is EvidenceRetrievalStatus.RETRY_EXHAUSTED
    assert case.evidence_status is EvidenceStatus.UNAVAILABLE
    assert len(case.retrieval_attempts) == 3
    assert all(
        attempt.request_transport_status.value == "failed"
        for attempt in case.retrieval_attempts
    )


def test_delayed_response_can_complete_request_after_a_new_attempt_started() -> None:
    runtime = make_runtime(
        TransportConfig(min_latency_days=3, max_latency_days=3, seed=21),
        EvidenceRetrievalPolicy(max_attempts=3, timeout_days=2, backoff_days=(1, 2)),
    )
    issue(runtime)
    open_contestation(runtime)

    case = runtime.adjudication.cases["case-v060"]
    assert case.latest_attempt_number >= 2
    assert case.retrieval_status is EvidenceRetrievalStatus.VERIFIED
    assert case.verified_sha256 == runtime.adjudication.claims["claim-v060"].expected_sha256
    assert case.retrieval_closed is True
    assert case.retrieval_attempts[0].timed_out_at is not None
    assert case.retrieval_attempts[0].responded_at is not None
    assert case.retrieval_attempts[0].response_status == "available"


def test_corrupted_evidence_cannot_authorize_prospective_recovery() -> None:
    runtime = make_runtime()
    issue(runtime)
    runtime.schedule_expiry_check(claim_id="claim-v060")
    runtime.run(until=SimTime.end_of_day(12))
    record = runtime.evidence_archive.records["claim-v060"]
    runtime.evidence_archive.records["claim-v060"] = replace(
        record,
        evidence_content=b"tampered evidence",
    )
    runtime.file_recovery_contestation(
        claim_id="claim-v060",
        at=SimTime(13),
        contestation_id="recovery-corrupt",
        model_merit_outcome=True,
    )
    runtime.run()

    case = runtime.adjudication.cases["recovery-corrupt"]
    token = runtime.token_enforcement.claims["claim-v060"]
    assert case.retrieval_status is EvidenceRetrievalStatus.CORRUPTED
    assert case.recovery_application_status is RecoveryApplicationStatus.NOT_APPLICABLE
    assert token.operational_status is OperationalStatus.EXPIRED
    assert token.recovery_count == 0


def test_reconciliation_detects_archive_content_tampering_and_is_read_only() -> None:
    runtime = make_runtime()
    issue(runtime)
    before_state = runtime.evidence_archive.records["claim-v060"]
    runtime.evidence_archive.records["claim-v060"] = replace(
        before_state,
        evidence_content=b"changed archive content",
    )

    first = runtime.reconcile_claim("claim-v060")
    second = runtime.reconcile_claim("claim-v060")

    assert first == second
    assert first.status is ReconciliationStatus.DIVERGENT
    assert any(
        check.name == "evidence_content_integrity" and check.consistent is False
        for check in first.checks
    )
    assert runtime.evidence_archive.records["claim-v060"].evidence_content == b"changed archive content"


def test_late_failure_from_old_attempt_cannot_downgrade_verified_case() -> None:
    runtime = make_runtime()
    issue(runtime, transient_failures=1)
    open_contestation(runtime)
    case = runtime.adjudication.cases["case-v060"]
    assert case.retrieval_status is EvidenceRetrievalStatus.VERIFIED

    late_failure = EventEnvelope(
        event_id="late-old-attempt-failure",
        event_type="evidence.unavailable",
        claim_id="claim-v060",
        occurred_at=runtime.event_loop.current_time,
        scheduled_at=runtime.event_loop.current_time.next_day(),
        source_system="evidence_archive",
        target_system="adjudication",
        correlation_id="case-v060",
        payload={
            "request_id": "case-v060",
            "attempt_id": "case-v060:attempt:1",
            "attempt_number": 1,
            "archive_status": "transient_unavailable",
        },
    )
    runtime.event_loop.schedule(late_failure)
    runtime.run()

    final_case = runtime.adjudication.cases["case-v060"]
    assert final_case.retrieval_status is EvidenceRetrievalStatus.VERIFIED
    assert final_case.verified_sha256 == case.verified_sha256
