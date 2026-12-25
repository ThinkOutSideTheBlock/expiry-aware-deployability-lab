"""Read-only cross-system projection checks; no automatic repair is performed."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from expiry_lab.event_engine import SimTime

from .adjudication import AdjudicationSystem
from .evidence_archive import EvidenceArchiveSystem
from .payment import PaymentStatus, PaymentSystem
from .servicing import ServicingStatus, ServicingSystem
from .token_enforcement import TokenEnforcementSystem, TokenPaymentStatus


class ReconciliationStatus(str, Enum):
    CONSISTENT = "consistent"
    DIVERGENT = "divergent"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True, slots=True)
class ReconciliationCheck:
    name: str
    values: tuple[tuple[str, str], ...]
    consistent: bool | None


@dataclass(frozen=True, slots=True)
class ReconciliationReport:
    claim_id: str
    checked_at: SimTime
    status: ReconciliationStatus
    checks: tuple[ReconciliationCheck, ...]


def reconcile_claim(
    claim_id: str,
    *,
    checked_at: SimTime,
    servicing: ServicingSystem,
    payment: PaymentSystem,
    token_enforcement: TokenEnforcementSystem,
    evidence_archive: EvidenceArchiveSystem,
    adjudication: AdjudicationSystem,
) -> ReconciliationReport:
    """Compare only projections that represent the same modeled fact.

    The report is diagnostic and read-only. It does not choose a canonical
    writer, mutate a subsystem, or repair divergent projections.
    """
    service = servicing.claims.get(claim_id)
    paid = payment.claims.get(claim_id)
    token = token_enforcement.claims.get(claim_id)
    archive = evidence_archive.records.get(claim_id)
    adjudication_claim = adjudication.claims.get(claim_id)

    checks: list[ReconciliationCheck] = []

    if service is None or paid is None or token is None:
        values = tuple(
            (name, "missing" if value is None else "present")
            for name, value in (
                ("servicing", service),
                ("payment", paid),
                ("token_enforcement", token),
            )
        )
        checks.append(ReconciliationCheck("payment_projection", values, None))
    else:
        expected_service = (
            ServicingStatus.SETTLED
            if paid.status is PaymentStatus.SETTLED
            else ServicingStatus.ACTIVE
        )
        expected_token = (
            TokenPaymentStatus.SETTLED
            if paid.status is PaymentStatus.SETTLED
            else TokenPaymentStatus.UNPAID
        )
        values = (
            ("payment", paid.status.value),
            ("servicing", service.status.value),
            ("token_enforcement", token.payment_status.value),
        )
        checks.append(
            ReconciliationCheck(
                "payment_projection",
                values,
                service.status is expected_service and token.payment_status is expected_token,
            )
        )

    if service is None or token is None:
        values = tuple(
            (name, "missing" if value is None else str(value.operational_expiry_day))
            for name, value in (("servicing", service), ("token_enforcement", token))
        )
        checks.append(ReconciliationCheck("operational_expiry", values, None))
    else:
        values = (
            ("servicing", str(service.operational_expiry_day)),
            ("token_enforcement", str(token.operational_expiry_day)),
        )
        checks.append(
            ReconciliationCheck(
                "operational_expiry",
                values,
                service.operational_expiry_day == token.operational_expiry_day,
            )
        )

    if service is None or paid is None or token is None:
        values = tuple(
            (
                name,
                "missing"
                if value is None
                else f"due={value.due_day};settled={value.settlement_day}",
            )
            for name, value in (
                ("payment", paid),
                ("servicing", service),
                ("token_enforcement", token),
            )
        )
        checks.append(ReconciliationCheck("payment_timing", values, None))
    else:
        values = (
            ("payment", f"due={paid.due_day};settled={paid.settlement_day}"),
            ("servicing", f"due={service.due_day};settled={service.settlement_day}"),
            ("token_enforcement", f"settled={token.settlement_day}"),
        )
        checks.append(
            ReconciliationCheck(
                "payment_timing",
                values,
                paid.due_day == service.due_day
                and paid.settlement_day == service.settlement_day == token.settlement_day,
            )
        )

    if archive is None or adjudication_claim is None:
        values = (
            ("evidence_archive", "missing" if archive is None else archive.evidence_id),
            (
                "adjudication",
                "missing" if adjudication_claim is None else adjudication_claim.evidence_id,
            ),
        )
        checks.append(ReconciliationCheck("evidence_identity", values, None))
        checks.append(ReconciliationCheck("evidence_commitment", values, None))
        checks.append(ReconciliationCheck("evidence_content_integrity", values, None))
    else:
        identity_values = (
            ("evidence_archive", archive.evidence_id),
            ("adjudication", adjudication_claim.evidence_id),
        )
        checks.append(
            ReconciliationCheck(
                "evidence_identity",
                identity_values,
                archive.evidence_id == adjudication_claim.evidence_id,
            )
        )
        commitment_values = (
            (
                "evidence_archive",
                f"id={archive.evidence_id};version={archive.evidence_version};"
                f"sha256={archive.committed_sha256}",
            ),
            (
                "adjudication",
                f"id={adjudication_claim.evidence_id};"
                f"version={adjudication_claim.evidence_version};"
                f"sha256={adjudication_claim.expected_sha256}",
            ),
        )
        checks.append(
            ReconciliationCheck(
                "evidence_commitment",
                commitment_values,
                archive.evidence_id == adjudication_claim.evidence_id
                and archive.evidence_version == adjudication_claim.evidence_version
                and archive.committed_sha256 == adjudication_claim.expected_sha256,
            )
        )
        content_values = (
            ("archive_committed_sha256", archive.committed_sha256),
            ("archive_content_sha256", archive.content_sha256),
            ("adjudication_expected_sha256", adjudication_claim.expected_sha256),
        )
        checks.append(
            ReconciliationCheck(
                "evidence_content_integrity",
                content_values,
                archive.content_sha256 == archive.committed_sha256
                == adjudication_claim.expected_sha256,
            )
        )

    claim_cases = [case for case in adjudication.cases.values() if case.claim_id == claim_id]
    if not claim_cases:
        checks.append(ReconciliationCheck("evidence_retrieval", (("cases", "none"),), True))
    elif any(not case.retrieval_closed for case in claim_cases):
        checks.append(
            ReconciliationCheck(
                "evidence_retrieval",
                tuple(
                    (case.contestation_id, case.retrieval_status.value)
                    for case in claim_cases
                ),
                None,
            )
        )
    else:
        retrieval_values = tuple(
            (
                case.contestation_id,
                f"status={case.retrieval_status.value};"
                f"verified_sha256={case.verified_sha256 or 'none'}",
            )
            for case in claim_cases
        )
        retrieval_consistent = all(
            (case.verified_sha256 == adjudication_claim.expected_sha256)
            if case.retrieval_status.value == "verified"
            else case.verified_sha256 is None
            for case in claim_cases
        ) if adjudication_claim is not None else False
        checks.append(
            ReconciliationCheck("evidence_retrieval", retrieval_values, retrieval_consistent)
        )

    if any(check.consistent is None for check in checks):
        status = ReconciliationStatus.INCOMPLETE
    elif any(check.consistent is False for check in checks):
        status = ReconciliationStatus.DIVERGENT
    else:
        status = ReconciliationStatus.CONSISTENT

    return ReconciliationReport(
        claim_id=claim_id,
        checked_at=checked_at,
        status=status,
        checks=tuple(checks),
    )
