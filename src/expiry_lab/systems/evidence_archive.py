"""Evidence archive records and retention-bounded retrieval responses."""

from __future__ import annotations

from dataclasses import dataclass, replace

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_int, require_text


@dataclass(frozen=True, slots=True)
class EvidenceRecordState:
    claim_id: str
    evidence_id: str
    available_until_day: int
    retrieval_requests: int = 0
    successful_retrievals: int = 0


class EvidenceArchiveSystem(SystemAdapter):
    """Owns evidence identifiers and an inclusive retention-end boundary."""

    system_name = "evidence_archive"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.records: dict[str, EvidenceRecordState] = {}
        self._register("claim.issued", self._on_claim_issued)
        self._register("evidence.requested", self._on_evidence_requested)

    def _on_claim_issued(self, event: EventEnvelope, _: EventLoop) -> None:
        self.records[event.claim_id] = EvidenceRecordState(
            claim_id=event.claim_id,
            evidence_id=require_text(event.payload, "evidence_id"),
            available_until_day=require_int(
                event.payload, "evidence_available_until_day"
            ),
        )

    def _on_evidence_requested(self, event: EventEnvelope, loop: EventLoop) -> None:
        current = self.records.get(event.claim_id)
        if current is None:
            raise KeyError(f"evidence archive has no claim {event.claim_id!r}")
        request_evidence_id = require_text(event.payload, "evidence_id")
        if request_evidence_id != current.evidence_id:
            raise ValueError("requested evidence_id does not match archived record")

        updated = replace(current, retrieval_requests=current.retrieval_requests + 1)
        available = loop.current_time.day <= current.available_until_day
        if available:
            updated = replace(
                updated,
                successful_retrievals=updated.successful_retrievals + 1,
            )
        self.records[event.claim_id] = updated

        response_type = "evidence.retrieved" if available else "evidence.unavailable"
        self._emit(
            event,
            event_type=response_type,
            target_system="adjudication",
            payload={
                "evidence_id": current.evidence_id,
                "request_id": require_text(event.payload, "request_id"),
                "retrieved_at_day": loop.current_time.day,
            },
        )
