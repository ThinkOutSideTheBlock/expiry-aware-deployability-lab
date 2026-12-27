from __future__ import annotations

import base64
import hashlib

from expiry_lab.event_engine import EventEnvelope, EventLoop, MessageTransport, SimTime
from expiry_lab.systems import MultiSystemRuntime
from expiry_lab.systems.runtime import SYSTEM_NAMES


class CapturingTransport(MessageTransport):
    def __init__(self) -> None:
        super().__init__()
        self.sent_envelopes: list[EventEnvelope] = []

    def send(self, event: EventEnvelope, event_loop: EventLoop):
        self.sent_envelopes.append(event)
        return super().send(event, event_loop)


def test_claim_issuance_sends_evidence_bytes_only_to_archive() -> None:
    content = b"private evidence fixture\x00with exact bytes\r\n"
    transport = CapturingTransport()
    runtime = MultiSystemRuntime(EventLoop(), transport)

    runtime.issue_claim(
        claim_id="claim-data-scope",
        at=SimTime(0),
        due_day=10,
        operational_expiry_day=40,
        evidence_available_until_day=80,
        amount=125.0,
        evidence_id="evidence-data-scope",
        evidence_version=3,
        evidence_content=content,
        evidence_transient_failures=0,
    )
    runtime.run()

    issuance_events = [
        event
        for event in transport.sent_envelopes
        if event.claim_id == "claim-data-scope"
        and event.event_type in {"claim.issued", "evidence.archive_stored"}
    ]
    assert len(issuance_events) == len(SYSTEM_NAMES)
    assert {event.target_system for event in issuance_events} == set(SYSTEM_NAMES)

    by_target = {event.target_system: event for event in issuance_events}
    archive_event = by_target["evidence_archive"]
    assert archive_event.event_type == "evidence.archive_stored"
    assert base64.b64decode(
        str(archive_event.payload["evidence_content_b64"]), validate=True
    ) == content

    for target in ("servicing", "payment", "token_enforcement", "adjudication"):
        assert by_target[target].event_type == "claim.issued"
        assert "evidence_content_b64" not in by_target[target].payload

    assert "evidence_sha256" not in by_target["servicing"].payload
    assert "evidence_sha256" not in by_target["payment"].payload
    assert "evidence_sha256" not in by_target["token_enforcement"].payload
    assert by_target["adjudication"].payload["evidence_sha256"] == hashlib.sha256(
        content
    ).hexdigest()

    expected_payload_keys = {
        "servicing": {"due_day", "operational_expiry_day", "amount"},
        "payment": {"due_day", "amount"},
        "token_enforcement": {"operational_expiry_day"},
        "evidence_archive": {
            "evidence_id",
            "evidence_version",
            "evidence_sha256",
            "evidence_content_b64",
            "evidence_available_until_day",
            "evidence_transient_failures",
        },
        "adjudication": {"evidence_id", "evidence_version", "evidence_sha256"},
    }
    for target, expected_keys in expected_payload_keys.items():
        actual_keys = set(by_target[target].payload)
        assert actual_keys == expected_keys, (
            f"Unexpected payload fields for {target}: "
            f"expected {sorted(expected_keys)}, got {sorted(actual_keys)}"
        )

    assert runtime.evidence_archive.records["claim-data-scope"].evidence_content == content
    assert runtime.adjudication.claims["claim-data-scope"].expected_sha256 == hashlib.sha256(
        content
    ).hexdigest()
