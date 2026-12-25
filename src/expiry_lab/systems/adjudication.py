"""Adjudication intake and evidence retrieval with integrity verification."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, replace
from enum import Enum

from expiry_lab.event_engine import (
    EventEnvelope,
    EventLoop,
    MessageTransport,
    SimTime,
    TimePhase,
    TransportStatus,
)

from .base import SystemAdapter, require_int, require_text
from .evidence import (
    ArchiveResponseStatus,
    EvidenceRetrievalAttempt,
    EvidenceRetrievalPolicy,
    EvidenceRetrievalStatus,
)
from .lifecycle import LifecycleAuditEntry, RecoveryApplicationStatus


class EvidenceStatus(str, Enum):
    """Backward-compatible summary used by the earlier lifecycle model."""

    PENDING = "pending"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class DecisionStatus(str, Enum):
    NOT_DECIDED = "not_decided"
    UPHELD = "upheld"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class AdjudicationClaimState:
    claim_id: str
    evidence_id: str
    evidence_version: int
    expected_sha256: str


@dataclass(frozen=True, slots=True)
class AdjudicationCaseState:
    contestation_id: str
    claim_id: str
    opened_at_day: int
    evidence_status: EvidenceStatus = EvidenceStatus.PENDING
    retrieval_status: EvidenceRetrievalStatus = EvidenceRetrievalStatus.PENDING
    retrieval_request_id: str | None = None
    latest_attempt_number: int = 0
    retrieval_attempts: tuple[EvidenceRetrievalAttempt, ...] = ()
    retrieval_closed: bool = False
    verified_sha256: str | None = None
    verified_at: SimTime | None = None
    decision_status: DecisionStatus = DecisionStatus.NOT_DECIDED
    model_merit_outcome: bool | None = None
    extension_days: int | None = None
    expected_expiry_day: int | None = None
    decision_day: int | None = None
    recovery_application_status: RecoveryApplicationStatus = (
        RecoveryApplicationStatus.NOT_APPLICABLE
    )


class AdjudicationSystem(SystemAdapter):
    """Owns case state and verifies archive bytes against the issuance commitment."""

    system_name = "adjudication"

    def __init__(
        self,
        event_loop: EventLoop,
        transport: MessageTransport,
        retrieval_policy: EvidenceRetrievalPolicy | None = None,
    ) -> None:
        super().__init__(event_loop, transport)
        self.retrieval_policy = retrieval_policy or EvidenceRetrievalPolicy()
        self.claims: dict[str, AdjudicationClaimState] = {}
        self.cases: dict[str, AdjudicationCaseState] = {}
        self.ignored_recovery_events: list[LifecycleAuditEntry] = []
        self._register("claim.issued", self._on_claim_issued)
        self._register("contestation.filed", self._on_contestation_filed)
        self._register("recovery.contestation_filed", self._on_recovery_contestation_filed)
        self._register("evidence.retrieved", self._on_evidence_retrieved)
        self._register("evidence.unavailable", self._on_evidence_unavailable)
        self._register("evidence.request_timeout", self._on_evidence_request_timeout)
        self._register("evidence.retry_due", self._on_evidence_retry_due)
        self._register("operational.recovery_applied", self._on_recovery_applied)
        self._register("operational.recovery_rejected", self._on_recovery_rejected)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        expected_sha256 = require_text(event.payload, "evidence_sha256")
        if len(expected_sha256) != 64 or any(
            char not in "0123456789abcdef" for char in expected_sha256
        ):
            raise ValueError("evidence_sha256 must be a lowercase SHA-256 hex digest")
        self.claims[event.claim_id] = AdjudicationClaimState(
            claim_id=event.claim_id,
            evidence_id=require_text(event.payload, "evidence_id"),
            evidence_version=require_int(event.payload, "evidence_version", minimum=1),
            expected_sha256=expected_sha256,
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
            retrieval_request_id=contestation_id,
        )
        self._request_evidence(event, contestation_id)

    def _on_recovery_contestation_filed(
        self, event: EventEnvelope, loop: EventLoop
    ) -> None:
        contestation_id = require_text(event.payload, "contestation_id")
        if contestation_id in self.cases:
            return
        claim = self.claims.get(event.claim_id)
        if claim is None:
            raise KeyError(f"adjudication system has no claim {event.claim_id!r}")

        expected_expiry_day = require_int(event.payload, "expected_expiry_day")
        extension_days = require_int(event.payload, "extension_days", minimum=1)
        contestation_window_days = require_int(
            event.payload, "contestation_window_days", minimum=1
        )
        merits_outcome = event.payload.get("model_merit_outcome")
        if not isinstance(merits_outcome, bool):
            raise TypeError("payload field 'model_merit_outcome' must be a boolean")

        elapsed = loop.current_time.day - expected_expiry_day
        if elapsed < 1 or elapsed > contestation_window_days:
            self.ignored_recovery_events.append(
                LifecycleAuditEntry(
                    event_id=event.event_id,
                    event_type=event.event_type,
                    reason="recovery filing arrived outside the configured post-expiry window",
                    occurred_at=event.occurred_at,
                    received_at=loop.current_time,
                )
            )
            return

        self.cases[contestation_id] = AdjudicationCaseState(
            contestation_id=contestation_id,
            claim_id=event.claim_id,
            opened_at_day=loop.current_time.day,
            retrieval_request_id=contestation_id,
            model_merit_outcome=merits_outcome,
            extension_days=extension_days,
            expected_expiry_day=expected_expiry_day,
            recovery_application_status=RecoveryApplicationStatus.PENDING,
        )
        self._request_evidence(event, contestation_id)

    def _request_evidence(self, cause: EventEnvelope, request_id: str) -> None:
        self._start_attempt(cause, request_id, 1)

    def _start_attempt(
        self,
        cause: EventEnvelope,
        request_id: str,
        attempt_number: int,
    ) -> None:
        current = self.cases.get(request_id)
        if current is None or current.retrieval_closed:
            return
        if current.retrieval_status is EvidenceRetrievalStatus.VERIFIED:
            return
        if attempt_number != current.latest_attempt_number + 1:
            return

        now = self.event_loop.current_time
        attempt_id = f"{request_id}:attempt:{attempt_number}"
        claim = self.claims[current.claim_id]
        result = self._emit(
            cause,
            event_type="evidence.requested",
            target_system="evidence_archive",
            payload={
                "evidence_id": claim.evidence_id,
                "evidence_version": claim.evidence_version,
                "expected_sha256": claim.expected_sha256,
                "request_id": request_id,
                "attempt_id": attempt_id,
                "attempt_number": attempt_number,
            },
        )
        attempt = EvidenceRetrievalAttempt(
            attempt_id=attempt_id,
            attempt_number=attempt_number,
            requested_at=now,
            request_transport_status=result.status,
            response_status=(
                "transport_failed" if result.status is TransportStatus.FAILED else None
            ),
            responded_at=(now if result.status is TransportStatus.FAILED else None),
        )
        updated = replace(
            current,
            retrieval_status=EvidenceRetrievalStatus.PENDING,
            latest_attempt_number=attempt_number,
            retrieval_attempts=current.retrieval_attempts + (attempt,),
        )
        self.cases[request_id] = updated

        if result.status is TransportStatus.FAILED:
            self._schedule_retry_or_exhaust(request_id, attempt_number)
        elif (
            self.transport.config.max_latency_days > 0
            or self.transport.config.failure_probability > 0.0
        ):
            self._schedule_attempt_timeout(cause, request_id, attempt)

    def _schedule_attempt_timeout(
        self,
        cause: EventEnvelope,
        request_id: str,
        attempt: EvidenceRetrievalAttempt,
    ) -> None:
        now = self.event_loop.current_time
        deadline = SimTime.end_of_day(now.day + self.retrieval_policy.timeout_days)
        self.event_loop.schedule(
            EventEnvelope(
                event_id=f"evidence-timeout:{attempt.attempt_id}",
                event_type="evidence.request_timeout",
                claim_id=self.cases[request_id].claim_id,
                occurred_at=now,
                scheduled_at=deadline,
                source_system=self.system_name,
                target_system=self.system_name,
                correlation_id=request_id,
                causation_id=cause.event_id,
                payload={
                    "request_id": request_id,
                    "attempt_id": attempt.attempt_id,
                    "attempt_number": attempt.attempt_number,
                },
            )
        )

    def _schedule_retry_or_exhaust(self, request_id: str, completed_attempt: int) -> None:
        current = self.cases[request_id]
        if current.retrieval_closed or current.retrieval_status is EvidenceRetrievalStatus.VERIFIED:
            return
        if completed_attempt >= self.retrieval_policy.max_attempts:
            self._close_failed_request(request_id, EvidenceRetrievalStatus.RETRY_EXHAUSTED)
            return

        delay = self.retrieval_policy.delay_after(completed_attempt)
        now = self.event_loop.current_time
        retry_at = SimTime(day=now.day + delay, phase=int(TimePhase.DAYTIME))
        self.cases[request_id] = replace(
            current,
            retrieval_status=EvidenceRetrievalStatus.RETRY_WAIT,
        )
        self.event_loop.schedule(
            EventEnvelope(
                event_id=f"evidence-retry:{request_id}:{completed_attempt + 1}",
                event_type="evidence.retry_due",
                claim_id=current.claim_id,
                occurred_at=now,
                scheduled_at=retry_at,
                source_system=self.system_name,
                target_system=self.system_name,
                correlation_id=request_id,
                payload={
                    "request_id": request_id,
                    "attempt_number": completed_attempt + 1,
                },
            )
        )

    def _on_evidence_retry_due(self, event: EventEnvelope, _: EventLoop) -> None:
        request_id = require_text(event.payload, "request_id")
        attempt_number = require_int(event.payload, "attempt_number", minimum=1)
        current = self.cases.get(request_id)
        if (
            current is None
            or current.retrieval_closed
            or current.retrieval_status is not EvidenceRetrievalStatus.RETRY_WAIT
            or current.latest_attempt_number + 1 != attempt_number
        ):
            return
        self._start_attempt(event, request_id, attempt_number)

    def _on_evidence_request_timeout(self, event: EventEnvelope, loop: EventLoop) -> None:
        request_id = require_text(event.payload, "request_id")
        attempt_id = require_text(event.payload, "attempt_id")
        attempt_number = require_int(event.payload, "attempt_number", minimum=1)
        current = self.cases.get(request_id)
        if current is None or current.retrieval_closed:
            return
        index = next(
            (i for i, item in enumerate(current.retrieval_attempts) if item.attempt_id == attempt_id),
            None,
        )
        if index is None:
            return
        attempt = current.retrieval_attempts[index]
        if attempt.response_status is not None or attempt.timed_out_at is not None:
            return

        attempts = list(current.retrieval_attempts)
        attempts[index] = replace(
            attempt,
            response_status="timeout",
            timed_out_at=loop.current_time,
        )
        self.cases[request_id] = replace(current, retrieval_attempts=tuple(attempts))
        current = self.cases[request_id]
        if attempt_number < current.latest_attempt_number:
            return
        self._schedule_retry_or_exhaust(request_id, attempt_number)

    def _record_attempt_response(
        self,
        current: AdjudicationCaseState,
        attempt_id: str,
        response_status: str,
        now: SimTime,
    ) -> AdjudicationCaseState:
        attempts = list(current.retrieval_attempts)
        index = next(
            (i for i, item in enumerate(attempts) if item.attempt_id == attempt_id),
            None,
        )
        if index is None:
            raise ValueError(f"response references unknown evidence attempt {attempt_id!r}")
        if attempts[index].response_status is None or attempts[index].response_status == "timeout":
            attempts[index] = replace(
                attempts[index],
                response_status=response_status,
                responded_at=now,
            )
        return replace(current, retrieval_attempts=tuple(attempts))

    def _on_evidence_retrieved(self, event: EventEnvelope, loop: EventLoop) -> None:
        self._process_evidence_response(event, loop)

    def _on_evidence_unavailable(self, event: EventEnvelope, loop: EventLoop) -> None:
        self._process_evidence_response(event, loop)

    def _process_evidence_response(self, event: EventEnvelope, loop: EventLoop) -> None:
        request_id = require_text(event.payload, "request_id")
        attempt_id = require_text(event.payload, "attempt_id")
        attempt_number = require_int(event.payload, "attempt_number", minimum=1)
        current = self.cases.get(request_id)
        if current is None:
            return
        if attempt_id != f"{request_id}:attempt:{attempt_number}":
            raise ValueError("evidence response attempt identity is inconsistent")
        current = self._record_attempt_response(
            current,
            attempt_id,
            str(event.payload.get("archive_status", "unknown")),
            loop.current_time,
        )
        self.cases[request_id] = current

        if current.retrieval_closed:
            return
        try:
            archive_status = ArchiveResponseStatus(
                require_text(event.payload, "archive_status")
            )
        except ValueError as exc:
            raise ValueError("archive returned an unsupported evidence status") from exc

        if archive_status is ArchiveResponseStatus.AVAILABLE:
            self._verify_retrieved_evidence(event, loop, current, attempt_number)
            return
        if attempt_number < current.latest_attempt_number:
            return
        if archive_status is ArchiveResponseStatus.TRANSIENT_UNAVAILABLE:
            self.cases[request_id] = replace(
                current,
                retrieval_status=EvidenceRetrievalStatus.TRANSIENT_UNAVAILABLE,
            )
            self._schedule_retry_or_exhaust(request_id, attempt_number)
        elif archive_status is ArchiveResponseStatus.EXPIRED:
            self._close_failed_request(request_id, EvidenceRetrievalStatus.EXPIRED)
        elif archive_status is ArchiveResponseStatus.MISSING:
            self._close_failed_request(request_id, EvidenceRetrievalStatus.MISSING)

    def _verify_retrieved_evidence(
        self,
        event: EventEnvelope,
        loop: EventLoop,
        current: AdjudicationCaseState,
        attempt_number: int,
    ) -> None:
        request_id = current.retrieval_request_id
        assert request_id is not None
        claim = self.claims[current.claim_id]
        try:
            returned_id = require_text(event.payload, "evidence_id")
            returned_version = require_int(event.payload, "evidence_version", minimum=1)
            content_b64 = require_text(event.payload, "evidence_content_b64")
            archive_sha256 = require_text(event.payload, "archive_sha256")
            content = base64.b64decode(content_b64, validate=True)
        except (ValueError, TypeError):
            if attempt_number >= current.latest_attempt_number:
                self._close_failed_request(request_id, EvidenceRetrievalStatus.CORRUPTED)
            return

        if returned_id != claim.evidence_id or returned_version != claim.evidence_version:
            if attempt_number >= current.latest_attempt_number:
                self._close_failed_request(request_id, EvidenceRetrievalStatus.IDENTITY_MISMATCH)
            return

        actual_sha256 = hashlib.sha256(content).hexdigest()
        if actual_sha256 != claim.expected_sha256 or actual_sha256 != archive_sha256:
            if attempt_number >= current.latest_attempt_number:
                self._close_failed_request(request_id, EvidenceRetrievalStatus.CORRUPTED)
            return

        # A verified late success from an earlier attempt may complete the same
        # still-open request. Retry timers and later failure responses then no-op.
        updated = replace(
            current,
            evidence_status=EvidenceStatus.AVAILABLE,
            retrieval_status=EvidenceRetrievalStatus.VERIFIED,
            retrieval_closed=True,
            verified_sha256=actual_sha256,
            verified_at=loop.current_time,
        )
        if updated.recovery_application_status is RecoveryApplicationStatus.PENDING:
            assert updated.model_merit_outcome is not None
            if updated.model_merit_outcome:
                updated = replace(
                    updated,
                    decision_status=DecisionStatus.UPHELD,
                    decision_day=loop.current_time.day,
                )
                self.cases[request_id] = updated
                assert updated.extension_days is not None
                assert updated.expected_expiry_day is not None
                self._emit(
                    event,
                    event_type="recovery.upheld",
                    target_system="token_enforcement",
                    payload={
                        "contestation_id": request_id,
                        "expected_expiry_day": updated.expected_expiry_day,
                        "extension_days": updated.extension_days,
                    },
                )
                return
            updated = replace(
                updated,
                decision_status=DecisionStatus.REJECTED,
                decision_day=loop.current_time.day,
                recovery_application_status=RecoveryApplicationStatus.REJECTED,
            )
        self.cases[request_id] = updated

    def _close_failed_request(
        self,
        request_id: str,
        status: EvidenceRetrievalStatus,
    ) -> None:
        current = self.cases[request_id]
        self.cases[request_id] = replace(
            current,
            evidence_status=EvidenceStatus.UNAVAILABLE,
            retrieval_status=status,
            retrieval_closed=True,
            recovery_application_status=(
                RecoveryApplicationStatus.NOT_APPLICABLE
                if current.recovery_application_status is RecoveryApplicationStatus.PENDING
                else current.recovery_application_status
            ),
        )

    def _on_recovery_applied(self, event: EventEnvelope, _: EventLoop) -> None:
        contestation_id = require_text(event.payload, "contestation_id")
        current = self.cases.get(contestation_id)
        if current is None:
            raise KeyError(f"adjudication case {contestation_id!r} is not open")
        self.cases[contestation_id] = replace(
            current,
            recovery_application_status=RecoveryApplicationStatus.APPLIED,
        )

    def _on_recovery_rejected(self, event: EventEnvelope, _: EventLoop) -> None:
        contestation_id = require_text(event.payload, "contestation_id")
        current = self.cases.get(contestation_id)
        if current is None:
            return
        self.cases[contestation_id] = replace(
            current,
            recovery_application_status=RecoveryApplicationStatus.REJECTED,
        )
