from __future__ import annotations

from expiry_lab.reference_integration.model_mapping import (
    ARCHITECTURAL_CORRESPONDENCES,
    GAP_REGISTER,
    build_mapping_catalog,
    build_observation_mappings,
    validate_mapping_catalog,
)


def test_every_reference_observation_is_accounted_for_once() -> None:
    rows = build_observation_mappings()
    keys = [row["observation_key"] for row in rows]
    assert len(rows) == 81
    assert len(keys) == len(set(keys))


def test_no_unverified_direct_business_state_equivalence_is_claimed() -> None:
    catalog = build_mapping_catalog()
    counts = catalog["summary"]["observation_mapping_status_counts"]
    assert counts == {"DIRECT": 0, "PARTIAL": 0, "NO_EQUIVALENT": 81}
    assert all(row["model_target"] is None for row in catalog["observations"])


def test_prior_project_fact_labels_are_explicitly_unverified() -> None:
    rows = build_observation_mappings()
    initial = [row for row in rows if row["checkpoint"] == "checkpoint_1_async_redeem"]
    assert len(initial) == 14
    assert all(row["mapping_status"] == "NO_EQUIVALENT" for row in initial)
    assert all(row["numeric_conformance_allowed"] is False for row in initial)
    assert any(row["legacy_project_system_hint_unverified"] == "payment" for row in initial)


def test_message_metadata_is_not_mistaken_for_protocol_semantics() -> None:
    rows = {row["observation_key"]: row for row in build_observation_mappings()}
    duplicate = rows["deposit_cancel_duplicate_attempt_rejected"]
    outbound = rows["deposit_cancel_outbound_message_valid"]
    assert duplicate["mapping_status"] == "NO_EQUIVALENT"
    assert "does not establish" in duplicate["rationale"]
    assert outbound["mapping_status"] == "NO_EQUIVALENT"
    assert "no Centrifuge message schema" in outbound["rationale"]


def test_architectural_correspondences_are_partial_and_limited() -> None:
    assert len(ARCHITECTURAL_CORRESPONDENCES) == 5
    assert all(item["status"] == "PARTIAL" for item in ARCHITECTURAL_CORRESPONDENCES)
    assert all(item["limitation"] for item in ARCHITECTURAL_CORRESPONDENCES)


def test_gap_register_covers_missing_vault_capabilities() -> None:
    capabilities = {item["capability"] for item in GAP_REGISTER}
    assert "Asynchronous vault request state" in capabilities
    assert "Asset/share custody and escrow accounting" in capabilities
    assert "Partial fulfilment accumulators" in capabilities
    assert "Cancellation lifecycle and refund claims" in capabilities


def test_every_observation_preserves_its_reference_units_and_surface() -> None:
    for row in build_observation_mappings():
        assert row["unit"]
        assert row["reference_surface"]
        assert row["numeric_conformance_allowed"] is False


def test_mapping_validator_accepts_the_canonical_catalog() -> None:
    assert validate_mapping_catalog(build_mapping_catalog()) == []


def test_mapping_validator_rejects_a_false_direct_mapping() -> None:
    catalog = build_mapping_catalog()
    catalog["observations"][0]["mapping_status"] = "DIRECT"
    assert any("direct mapping is unsupported" in item for item in validate_mapping_catalog(catalog))


def test_mapping_validator_rejects_missing_observation() -> None:
    catalog = build_mapping_catalog()
    catalog["observations"].pop()
    assert any("observation coverage mismatch" in item for item in validate_mapping_catalog(catalog))


def test_mapping_validator_rejects_duplicate_observation_key() -> None:
    catalog = build_mapping_catalog()
    catalog["observations"].append(dict(catalog["observations"][0]))
    assert any("duplicate observation mapping keys" in item for item in validate_mapping_catalog(catalog))


def test_mapping_validator_rejects_direct_architectural_claim() -> None:
    catalog = build_mapping_catalog()
    catalog["architectural_correspondences"][0]["status"] = "DIRECT"
    assert any("architectural correspondence must remain PARTIAL" in item for item in validate_mapping_catalog(catalog))
