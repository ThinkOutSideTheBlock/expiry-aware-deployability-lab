"""Evidence-based mapping between Centrifuge observations and the v0.3 model.

This module deliberately distinguishes business-state equivalence from generic
architectural resemblance. It does not claim that the v0.3 receivables model
simulates Centrifuge's asynchronous vault accounting.
"""

from __future__ import annotations

from typing import Any

from .cancellation import CANCELLATION_OBSERVATION_MAP, REQUIRED_CANCELLATION_OBSERVATION_KEYS
from .observations import OBSERVATION_MAP, REQUIRED_OBSERVATION_KEYS
from .partial_fulfillment import OBSERVATION_SPECS, REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS

PROTOCOL_TAG = "v3.3.0"
PROTOCOL_COMMIT = "051718ed55e3db59ed713596441e1dc837b8d461"
MODEL_BASELINE = "v0.3.0 multi-system receivables lifecycle simulator"

VALID_MAPPING_STATUSES = ("DIRECT", "PARTIAL", "NO_EQUIVALENT")

# These records are architectural correspondences only. They are not business-
# state mappings and cannot be used as behavioural-conformance claims.
ARCHITECTURAL_CORRESPONDENCES: tuple[dict[str, Any], ...] = (
    {
        "mapping_id": "ARCH-001",
        "reference_concept": "Cross-system request/callback message envelope",
        "model_target": "expiry_lab.event_engine.event.EventEnvelope",
        "status": "PARTIAL",
        "supported_fields": [
            "event_id",
            "event_type",
            "source_system",
            "target_system",
            "correlation_id",
            "payload",
        ],
        "scope": "Generic event representation and routing metadata only.",
        "limitation": (
            "No Centrifuge-specific request/callback schema, protocol codec, vault state handler, "
            "or adapter is implemented in the v0.3 model."
        ),
    },
    {
        "mapping_id": "ARCH-002",
        "reference_concept": "Causal linkage and idempotency-labelled messages",
        "model_target": "EventEnvelope.causation_id / correlation_id / idempotency_key; SystemAdapter._emit",
        "status": "PARTIAL",
        "supported_fields": ["causation_id", "correlation_id", "idempotency_key"],
        "scope": "Metadata capability only.",
        "limitation": (
            "The presence of an idempotency key does not establish that the event queue or a domain "
            "handler rejects a duplicate cancellation request in the same way as Centrifuge."
        ),
    },
    {
        "mapping_id": "ARCH-003",
        "reference_concept": "Source occurrence time versus scheduled delivery time",
        "model_target": "EventEnvelope.occurred_at / scheduled_at and SimTime",
        "status": "PARTIAL",
        "supported_fields": ["occurred_at", "scheduled_at"],
        "scope": "Logical simulation time representation only.",
        "limitation": (
            "The supplied Centrifuge fixtures invoke callbacks synchronously through a test helper; "
            "they do not provide measured chain timestamps, block heights, bridge latency, or a direct "
            "SimTime calibration."
        ),
    },
    {
        "mapping_id": "ARCH-004",
        "reference_concept": "Independent subsystem state ownership",
        "model_target": "MultiSystemRuntime and independent servicing/payment/token_enforcement adapters",
        "status": "PARTIAL",
        "supported_fields": ["separate local state owners", "target-specific event handlers"],
        "scope": "Architectural pattern only.",
        "limitation": (
            "The v0.3 state owners represent receivable servicing, payment, token enforcement, evidence, "
            "and adjudication. They are not Centrifuge's AsyncRequestManager, Spoke, ShareToken, or escrow."
        ),
    },
    {
        "mapping_id": "ARCH-005",
        "reference_concept": "Read-only reconciliation across independent projections",
        "model_target": "expiry_lab.systems.reconciliation.reconcile_claim",
        "status": "PARTIAL",
        "supported_fields": ["diagnostic checks", "CONSISTENT/DIVERGENT/INCOMPLETE status"],
        "scope": "Reconciliation design pattern only.",
        "limitation": (
            "The current checks compare payment status/timing, operational expiry, and evidence identity. "
            "They do not reconcile vault assets, share balances, escrow holdings, reserves, or claimable amounts."
        ),
    },
)

GAP_REGISTER: tuple[dict[str, str], ...] = (
    {
        "gap_id": "GAP-001",
        "capability": "Asynchronous vault request state",
        "missing_from_model": "Per-vault, per-investor Deposit/Redeem requests and pending quantities.",
        "why_it_matters": "The reference observations expose pending assets/shares and request-specific transitions.",
        "status": "NOT_IMPLEMENTED",
    },
    {
        "gap_id": "GAP-002",
        "capability": "Asset/share custody and escrow accounting",
        "missing_from_model": "Share balances, asset balances, escrow holdings, reserved and available amounts.",
        "why_it_matters": "Raw ERC20 balances and protocol-accounted available balances are distinct facts.",
        "status": "NOT_IMPLEMENTED",
    },
    {
        "gap_id": "GAP-003",
        "capability": "Partial fulfilment accumulators",
        "missing_from_model": "Cumulative fulfilled quantities, remaining pending amounts, weighted prices and claimable values.",
        "why_it_matters": "Two or more callbacks update request state incrementally; v0.3 has no corresponding state machine.",
        "status": "NOT_IMPLEMENTED",
    },
    {
        "gap_id": "GAP-004",
        "capability": "Cancellation lifecycle and refund claims",
        "missing_from_model": "Cancellation-pending flags, cancellation callbacks, refundable asset/share quantities and refund claims.",
        "why_it_matters": "A cancellation request is not the same as a receivable contestation, expiry, or recovery.",
        "status": "NOT_IMPLEMENTED",
    },
    {
        "gap_id": "GAP-005",
        "capability": "Unit-safe financial quantities",
        "missing_from_model": "Explicit asset/share decimal scales, fixed-point prices, and unit-typed amounts.",
        "why_it_matters": "The fixtures distinguish asset base units, share base units, and 1e18 fixed-point prices; v0.3 uses float amounts for receivables.",
        "status": "NOT_IMPLEMENTED",
    },
    {
        "gap_id": "GAP-006",
        "capability": "Vault-specific identity dimensions",
        "missing_from_model": "Pool, share class, asset, investor, vault and request identifiers as first-class state keys.",
        "why_it_matters": "The model is keyed primarily by claim_id, which denotes a receivable claim and is not an investor vault request.",
        "status": "NOT_IMPLEMENTED",
    },
    {
        "gap_id": "GAP-007",
        "capability": "Centrifuge protocol adapter and callback semantics",
        "missing_from_model": "Centrifuge-specific request encoding/decoding, callback routing, and protocol state transitions.",
        "why_it_matters": "A generic EventEnvelope is not a protocol adapter and does not implement the source contract's behavior.",
        "status": "NOT_IMPLEMENTED",
    },
    {
        "gap_id": "GAP-008",
        "capability": "Vault accounting reconciliation",
        "missing_from_model": "Cross-checks over investor balances, pending requests, share escrow, asset escrow, reserves and claimables.",
        "why_it_matters": "Current reconcile_claim only checks receivable payment, expiry and evidence projections.",
        "status": "NOT_IMPLEMENTED",
    },
)


def _business_gap_for(key: str, checkpoint: str) -> tuple[str, str, str]:
    """Return candidate area, rationale, and missing capability for an observation."""
    if "outbound_message_valid" in key:
        return (
            "event_engine.EventEnvelope (structural candidate only)",
            "The observation validates Centrifuge-specific message fields. EventEnvelope can carry generic source/target/payload metadata, but it has no Centrifuge message schema or codec.",
            "Centrifuge-specific outbound message schema and validation handler",
        )
    if "duplicate_attempt_rejected" in key:
        return (
            "EventEnvelope.idempotency_key (metadata candidate only)",
            "The observation records a protocol-level duplicate-cancellation rejection. The model exposes idempotency metadata, but that field alone does not establish equivalent duplicate rejection semantics.",
            "A cancellation domain state machine and tested duplicate-request rejection rule",
        )
    if checkpoint == "checkpoint_1":
        return (
            "None",
            "The observation concerns vault deposit/redeem balances, share ownership, pending requests, reserved assets or investor claims. The v0.3 model has no vault/share/escrow ledger; its payment and token states represent receivable claims.",
            "Vault request, share, asset, escrow and claimable state",
        )
    if checkpoint == "checkpoint_2":
        return (
            "None",
            "The observation concerns cancellation-pending state, protocol cancellation callbacks, or a refund claim. v0.3 has no asynchronous vault cancellation or cancellation-refund lifecycle; contestation/recovery is a different domain process.",
            "Cancellation request state, callback transition and refund-claim accounting",
        )
    return (
        "None",
        "The observation concerns partial Deposit/Redeem execution, per-callback quantities, weighted prices, pending amounts, claimable amounts or escrow balances. v0.3 has no incremental vault fulfilment accumulator or unit-safe asset/share ledger.",
        "Partial fulfilment accumulators, weighted-price accounting and unit-safe vault balances",
    )


def build_observation_mappings() -> list[dict[str, Any]]:
    """Build a complete, explicit mapping record for each reference observation."""
    records: list[dict[str, Any]] = []

    for key in REQUIRED_OBSERVATION_KEYS:
        metadata = OBSERVATION_MAP[key]
        candidate, rationale, missing = _business_gap_for(key, "checkpoint_1")
        records.append(
            {
                "observation_key": key,
                "checkpoint": "checkpoint_1_async_redeem",
                "phase": metadata["phase"],
                "reference_surface": metadata["reference_surface"],
                "unit": metadata["unit"],
                "mapping_status": "NO_EQUIVALENT",
                "model_target": None,
                "structural_candidate_only": candidate,
                "rationale": rationale,
                "missing_model_capability": missing,
                "legacy_project_fact_hint_unverified": metadata.get("project_fact"),
                "legacy_project_system_hint_unverified": metadata.get("project_system"),
                "numeric_conformance_allowed": False,
            }
        )

    for key in REQUIRED_CANCELLATION_OBSERVATION_KEYS:
        metadata = CANCELLATION_OBSERVATION_MAP[key]
        candidate, rationale, missing = _business_gap_for(key, "checkpoint_2")
        records.append(
            {
                "observation_key": key,
                "checkpoint": "checkpoint_2_cancellation",
                "phase": metadata["phase"],
                "reference_surface": metadata["reference_surface"],
                "unit": metadata["unit"],
                "mapping_status": "NO_EQUIVALENT",
                "model_target": None,
                "structural_candidate_only": candidate,
                "rationale": rationale,
                "missing_model_capability": missing,
                "legacy_project_fact_hint_unverified": None,
                "legacy_project_system_hint_unverified": None,
                "numeric_conformance_allowed": False,
            }
        )

    for key in REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS:
        metadata = OBSERVATION_SPECS[key]
        candidate, rationale, missing = _business_gap_for(key, "checkpoint_3")
        records.append(
            {
                "observation_key": key,
                "checkpoint": "checkpoint_3_partial_fulfillment",
                "phase": metadata["phase"],
                "reference_surface": metadata["surface"],
                "unit": metadata["unit"],
                "mapping_status": "NO_EQUIVALENT",
                "model_target": None,
                "structural_candidate_only": candidate,
                "rationale": rationale,
                "missing_model_capability": missing,
                "legacy_project_fact_hint_unverified": None,
                "legacy_project_system_hint_unverified": None,
                "numeric_conformance_allowed": False,
            }
        )

    return records


def build_mapping_catalog(*, model_git_head: str = "not-recorded") -> dict[str, Any]:
    """Return the deterministic catalog used by the generator and validator."""
    observations = build_observation_mappings()
    statuses = {status: sum(row["mapping_status"] == status for row in observations) for status in VALID_MAPPING_STATUSES}
    return {
        "schema_version": "1.0.0",
        "protocol": {
            "repository": "https://github.com/centrifuge/protocol",
            "tag": PROTOCOL_TAG,
            "commit": PROTOCOL_COMMIT,
        },
        "model": {
            "baseline": MODEL_BASELINE,
            "git_head_at_generation": model_git_head,
            "scope_note": "Receivables lifecycle simulator; not a Centrifuge asynchronous vault simulator.",
        },
        "summary": {
            "reference_observation_count": len(observations),
            "observation_mapping_status_counts": statuses,
            "architectural_correspondence_count": len(ARCHITECTURAL_CORRESPONDENCES),
            "architectural_correspondence_status_counts": {
                "DIRECT": sum(item["status"] == "DIRECT" for item in ARCHITECTURAL_CORRESPONDENCES),
                "PARTIAL": sum(item["status"] == "PARTIAL" for item in ARCHITECTURAL_CORRESPONDENCES),
                "NO_EQUIVALENT": sum(item["status"] == "NO_EQUIVALENT" for item in ARCHITECTURAL_CORRESPONDENCES),
            },
            "interpretation": "No reference observation has a direct business-state equivalent in the audited v0.3 model. Five architectural correspondences are partial and metadata/design-level only.",
        },
        "observations": observations,
        "architectural_correspondences": list(ARCHITECTURAL_CORRESPONDENCES),
        "gap_register": list(GAP_REGISTER),
        "decision": {
            "behavioural_conformance_claim_supported": False,
            "v0_3_model_changes_required_before_any_behavioural_conformance_claim": True,
            "recommended_next_step": "Decide whether v0.4 remains a reference-mapping study or whether a separately scoped asynchronous-vault state model is justified. Do not retrofit Centrifuge state into receivable claim fields.",
        },
    }


def validate_mapping_catalog(catalog: dict[str, Any]) -> list[str]:
    """Return catalog-contract failures; an empty list means pass."""
    failures: list[str] = []
    expected_keys = (
        list(REQUIRED_OBSERVATION_KEYS)
        + list(REQUIRED_CANCELLATION_OBSERVATION_KEYS)
        + list(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS)
    )
    rows = catalog.get("observations")
    if not isinstance(rows, list):
        return ["observations must be a list"]
    actual_keys = [row.get("observation_key") for row in rows if isinstance(row, dict)]
    if len(actual_keys) != len(rows):
        failures.append("every observation row must be an object")
    if len(actual_keys) != len(set(actual_keys)):
        failures.append("duplicate observation mapping keys")
    if set(actual_keys) != set(expected_keys):
        failures.append(
            f"observation coverage mismatch: expected {len(expected_keys)}, observed {len(actual_keys)}"
        )
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = row.get("observation_key", "<unknown>")
        if row.get("mapping_status") not in VALID_MAPPING_STATUSES:
            failures.append(f"{key}: invalid mapping status")
        if row.get("mapping_status") == "DIRECT":
            failures.append(f"{key}: direct mapping is unsupported by the audited model")
        if row.get("mapping_status") == "NO_EQUIVALENT" and row.get("model_target") is not None:
            failures.append(f"{key}: NO_EQUIVALENT row must not declare a model_target")
        for field in ("phase", "reference_surface", "unit", "rationale", "missing_model_capability"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                failures.append(f"{key}: missing/empty {field}")
        if row.get("numeric_conformance_allowed") is not False:
            failures.append(f"{key}: numeric conformance must remain disabled")

    architecture = catalog.get("architectural_correspondences")
    if not isinstance(architecture, list) or len(architecture) != len(ARCHITECTURAL_CORRESPONDENCES):
        failures.append("architectural correspondence inventory mismatch")
    else:
        ids = [item.get("mapping_id") for item in architecture]
        if len(ids) != len(set(ids)):
            failures.append("duplicate architectural mapping IDs")
        for item in architecture:
            if item.get("status") != "PARTIAL":
                failures.append(f"{item.get('mapping_id')}: architectural correspondence must remain PARTIAL")
            if not item.get("limitation"):
                failures.append(f"{item.get('mapping_id')}: limitation must be explicit")

    if catalog.get("protocol", {}).get("commit") != PROTOCOL_COMMIT:
        failures.append("protocol source pin mismatch")
    if len(catalog.get("gap_register", [])) != len(GAP_REGISTER):
        failures.append("gap register inventory mismatch")
    return failures
