"""Evidence archive records and retention-bounded retrieval responses."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, replace

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport

from .base import SystemAdapter, require_int, require_text
from .evidence import ArchiveResponseStatus


@dataclass(frozen=True, slots=True)
class EvidenceRecordState:
    """Archive-owned copy of an issued evidence artifact."""

    claim_id: str
    evidence_id: str
    evidence_version: int
    committed_sha256: str
    evidence_content: bytes
    available_until_day: int
    transient_failures_remaining: int = 0
    retrieval_requests: int = 0
    successful_retrievals: int = 0

    @property
    def content_sha256(self) -> str:
        """Digest the exact stored bytes, without normalization."""
        return hashlib.sha256(self.evidence_content).hexdigest()


class EvidenceArchiveSystem(SystemAdapter):
    """Owns evidence bytes and an inclusive retention-end boundary."""

    system_name = "evidence_archive"

    def __init__(self, event_loop: EventLoop, transport: MessageTransport) -> None:
        super().__init__(event_loop, transport)
        self.records: dict[str, EvidenceRecordState] = {}
        self._register("evidence.archive_stored", self._on_archive_stored)
        self._register("evidence.requested", self._on_evidence_requested)

    def _on_archive_stored(self, event: EventEnvelope, _: EventLoop) -> None:
        content_b64 = require_text(event.payload, "evidence_content_b64")
        try:
            content = base64.b64decode(content_b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError("evidence_content_b64 must be valid base64") from exc
        committed_sha256 = require_text(event.payload, "evidence_sha256")
        if len(committed_sha256) != 64 or any(
            char not in "0123456789abcdef" for char in committed_sha256
        ):
            raise ValueError("evidence_sha256 must be a lowercase SHA-256 hex digest")

        self.records[event.claim_id] = EvidenceRecordState(
            claim_id=event.claim_id,
            evidence_id=require_text(event.payload, "evidence_id"),
            evidence_version=require_int(event.payload, "evidence_version", minimum=1),
            committed_sha256=committed_sha256,
            evidence_content=content,
            available_until_day=require_int(
                event.payload, "evidence_available_until_day"
            ),
            transient_failures_remaining=require_int(
                event.payload, "evidence_transient_failures", minimum=0
            ),
        )

    def _on_evidence_requested(self, event: EventEnvelope, loop: EventLoop) -> None:
        request_id = require_text(event.payload, "request_id")
        attempt_id = require_text(event.payload, "attempt_id")
        attempt_number = require_int(event.payload, "attempt_number", minimum=1)
        current = self.records.get(event.claim_id)

        archive_status: ArchiveResponseStatus
        if current is None:
            archive_status = ArchiveResponseStatus.MISSING
        else:
            current = replace(current, retrieval_requests=current.retrieval_requests + 1)
            if loop.current_time.day > current.available_until_day:
                archive_status = ArchiveResponseStatus.EXPIRED
            elif current.transient_failures_remaining > 0:
                archive_status = ArchiveResponseStatus.TRANSIENT_UNAVAILABLE
                current = replace(
                    current,
                    transient_failures_remaining=current.transient_failures_remaining - 1,
                )
            else:
                archive_status = ArchiveResponseStatus.AVAILABLE
                current = replace(
                    current,
                    successful_retrievals=current.successful_retrievals + 1,
                )
            self.records[event.claim_id] = current

        payload: dict[str, object] = {
            "request_id": request_id,
            "attempt_id": attempt_id,
            "attempt_number": attempt_number,
            "archive_status": archive_status.value,
        }
        if current is not None:
            payload.update(
                {
                    "evidence_id": current.evidence_id,
                    "evidence_version": current.evidence_version,
                    "archive_sha256": current.content_sha256,
                }
            )
        if archive_status is ArchiveResponseStatus.AVAILABLE:
            assert current is not None
            payload["evidence_content_b64"] = base64.b64encode(
                current.evidence_content
            ).decode("ascii")

        response_type = (
            "evidence.retrieved"
            if archive_status is ArchiveResponseStatus.AVAILABLE
            else "evidence.unavailable"
        )
        self._emit(
            event,
            event_type=response_type,
            target_system="adjudication",
            payload=payload,
        )
