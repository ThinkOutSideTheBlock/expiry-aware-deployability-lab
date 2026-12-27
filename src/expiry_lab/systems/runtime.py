"""Composition root for the five independent v0.3.0 system adapters."""

from __future__ import annotations

import base64
import hashlib

from expiry_lab.event_engine import (
    EventEnvelope,
    EventLoop,
    MessageTransport,
    RunResult,
    SimTime,
    TransmissionResult,
)

from .adjudication import AdjudicationSystem
from .evidence import EvidenceRetrievalPolicy
from .evidence_archive import EvidenceArchiveSystem
from .payment import PaymentSystem
from .reconciliation import ReconciliationReport, reconcile_claim
from .servicing import ServicingSystem
from .token_enforcement import (
    OperationalStatus,
    TokenEnforcementSystem,
    TokenPaymentStatus,
)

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

    def __init__(
        self,
        event_loop: EventLoop,
        transport: MessageTransport,
        retrieval_policy: EvidenceRetrievalPolicy | None = None,
    ) -> None:
        self.event_loop = event_loop
        self.transport = transport
        self.servicing = ServicingSystem(event_loop, transport)
        self.payment = PaymentSystem(event_loop, transport)
        self.token_enforcement = TokenEnforcementSystem(event_loop, transport)
        self.evidence_archive = EvidenceArchiveSystem(event_loop, transport)
        self.adjudication = AdjudicationSystem(event_loop, transport, retrieval_policy)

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
    ) -> TransmissionResult:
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
        return self.transport.send(event, self.event_loop)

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
        evidence_version: int = 1,
        evidence_content: bytes | None = None,
        evidence_transient_failures: int = 0,
    ) -> None:
        """Broadcast claim terms and a separately committed evidence artifact.

        When no byte sequence is supplied, a deterministic synthetic fixture is
        generated from the claim/evidence identity for backwards-compatible
        examples. Research scenarios should pass their exact evidence bytes.
        """
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("evidence_id must be a non-empty string")
        if isinstance(evidence_version, bool) or not isinstance(evidence_version, int):
            raise TypeError("evidence_version must be an integer")
        if evidence_version < 1:
            raise ValueError("evidence_version must be positive")
        if isinstance(evidence_transient_failures, bool) or not isinstance(
            evidence_transient_failures, int
        ):
            raise TypeError("evidence_transient_failures must be an integer")
        if evidence_transient_failures < 0:
            raise ValueError("evidence_transient_failures cannot be negative")
        if evidence_content is None:
            evidence_content = (
                f"synthetic-evidence:{claim_id}:{evidence_id}:v{evidence_version}"
            ).encode("utf-8")
        if not isinstance(evidence_content, bytes):
            raise TypeError("evidence_content must be bytes when supplied")
        evidence_sha256 = hashlib.sha256(evidence_content).hexdigest()
        # Each subsystem receives only the fields required for its local projection.
        # Evidence bytes are sent to the archive only; adjudication receives the
        # independently recorded identity and commitment, not the artifact itself.
        payloads: dict[str, dict[str, object]] = {
            "servicing": {
                "due_day": due_day,
                "operational_expiry_day": operational_expiry_day,
                "amount": amount,
            },
            "payment": {
                "due_day": due_day,
                "amount": amount,
            },
            "token_enforcement": {
                "operational_expiry_day": operational_expiry_day,
            },
            "evidence_archive": {
                "evidence_id": evidence_id,
                "evidence_version": evidence_version,
                "evidence_sha256": evidence_sha256,
                "evidence_content_b64": base64.b64encode(evidence_content).decode("ascii"),
                "evidence_available_until_day": evidence_available_until_day,
                "evidence_transient_failures": evidence_transient_failures,
            },
            "adjudication": {
                "evidence_id": evidence_id,
                "evidence_version": evidence_version,
                "evidence_sha256": evidence_sha256,
            },
        }
        for target in SYSTEM_NAMES:
            is_archive = target == "evidence_archive"
            event_type = "evidence.archive_stored" if is_archive else "claim.issued"
            idempotency_type = "evidence.archive_stored" if is_archive else "claim.issued"
            self._send_command(
                event_id=f"claim-issued:{claim_id}:{target}",
                event_type=event_type,
                claim_id=claim_id,
                target_system=target,
                at=at,
                payload=payloads[target],
                idempotency_key=f"{idempotency_type}:{claim_id}",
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


    def schedule_expiry_check(self, *, claim_id: str) -> str:
        """Schedule the token system's local end-of-day expiry timer.

        This is deliberately explicit so callers can run the issue/registration
        messages before scheduling or advancing the lifecycle clock.
        """
        return self.token_enforcement.schedule_expiry_check(claim_id)

    def request_renewal(
        self,
        *,
        claim_id: str,
        at: SimTime,
        request_id: str,
        extension_days: int = 60,
        lead_days: int = 14,
        approved: bool = True,
    ) -> None:
        """Submit one modelled renewal request inside the servicing window.

        ``approved`` is an explicit scenario outcome, not a random draw or a
        claim about a real issuer's underwriting decision. Servicing and token
        enforcement still validate their own local state when messages arrive.
        """
        if not isinstance(approved, bool):
            raise TypeError("approved must be a boolean")
        if isinstance(extension_days, bool) or not isinstance(extension_days, int):
            raise TypeError("extension_days must be an integer")
        if isinstance(lead_days, bool) or not isinstance(lead_days, int):
            raise TypeError("lead_days must be an integer")
        if extension_days <= 0 or lead_days < 0:
            raise ValueError("extension_days must be positive and lead_days non-negative")
        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("request_id must be a non-empty string")
        self._send_command(
            event_id=f"renewal-request:{claim_id}:{request_id}",
            event_type="renewal.requested",
            claim_id=claim_id,
            target_system="servicing",
            at=at,
            payload={
                "request_id": request_id,
                "extension_days": extension_days,
                "lead_days": lead_days,
                "approved": approved,
            },
            idempotency_key=f"renewal.requested:{claim_id}:{request_id}",
        )

    def request_token_operation(
        self,
        *,
        claim_id: str,
        at: SimTime,
        operation_id: str,
        operation_type: str = "settlement",
    ) -> None:
        """Attempt an operational token action through the local expiry gate.

        This is distinct from ``request_payment_settlement``: payment records
        an underlying cash/payment fact, whereas this command tests whether a
        token/ledger operation is currently permitted.
        """
        if (
            not isinstance(operation_id, str)
            or not operation_id.strip()
            or not isinstance(operation_type, str)
            or not operation_type.strip()
        ):
            raise ValueError("operation_id and operation_type must be non-empty strings")
        self._send_command(
            event_id=f"token-operation:{claim_id}:{operation_id}",
            event_type="token.operation_requested",
            claim_id=claim_id,
            target_system="token_enforcement",
            at=at,
            payload={
                "operation_id": operation_id,
                "operation_type": operation_type,
            },
            idempotency_key=f"token.operation:{claim_id}:{operation_id}",
        )

    def file_recovery_contestation(
        self,
        *,
        claim_id: str,
        at: SimTime,
        contestation_id: str,
        model_merit_outcome: bool,
        extension_days: int = 60,
        contestation_window_days: int = 30,
    ) -> None:
        """File a bounded evidence-backed recovery request after expiry.

        The merit flag is an explicit synthetic scenario outcome. It is not a
        legal determination. Adjudication starts only when evidence retrieval
        succeeds; a successful decision opens a prospective operational window.
        """
        token_claim = self.token_enforcement.claims.get(claim_id)
        if token_claim is None:
            raise KeyError(f"token enforcement system has no claim {claim_id!r}")
        if not isinstance(model_merit_outcome, bool):
            raise TypeError("model_merit_outcome must be a boolean")
        if isinstance(extension_days, bool) or not isinstance(extension_days, int):
            raise TypeError("extension_days must be an integer")
        if isinstance(contestation_window_days, bool) or not isinstance(
            contestation_window_days, int
        ):
            raise TypeError("contestation_window_days must be an integer")
        if extension_days <= 0 or contestation_window_days <= 0:
            raise ValueError("extension_days and contestation_window_days must be positive")
        if not isinstance(contestation_id, str) or not contestation_id.strip():
            raise ValueError("contestation_id must be a non-empty string")
        if token_claim.operational_status is not OperationalStatus.EXPIRED:
            raise ValueError("recovery contestation requires an expired operational window")
        if token_claim.payment_status is not TokenPaymentStatus.UNPAID:
            raise ValueError("recovery contestation is not available for a paid claim")
        elapsed = at.day - token_claim.operational_expiry_day
        if elapsed < 1 or elapsed > contestation_window_days:
            raise ValueError("contestation must be filed 1..window days after expiry")
        payload: dict[str, object] = {
            "contestation_id": contestation_id,
            "expected_expiry_day": token_claim.operational_expiry_day,
            "extension_days": extension_days,
            "contestation_window_days": contestation_window_days,
            "model_merit_outcome": model_merit_outcome,
        }
        for target in ("servicing", "adjudication"):
            self._send_command(
                event_id=f"recovery-contestation:{claim_id}:{contestation_id}:{target}",
                event_type="recovery.contestation_filed",
                claim_id=claim_id,
                target_system=target,
                at=at,
                payload=payload,
                idempotency_key=f"recovery.contestation_filed:{claim_id}:{contestation_id}",
            )

    def reconcile_claim(self, claim_id: str) -> ReconciliationReport:
        """Return a read-only comparison of selected independent projections."""
        return reconcile_claim(
            claim_id,
            checked_at=self.event_loop.current_time,
            servicing=self.servicing,
            payment=self.payment,
            token_enforcement=self.token_enforcement,
            evidence_archive=self.evidence_archive,
            adjudication=self.adjudication,
        )

    def run(
        self,
        *,
        until: SimTime | None = None,
        max_events: int | None = None,
    ) -> RunResult:
        return self.event_loop.run(until=until, max_events=max_events)
