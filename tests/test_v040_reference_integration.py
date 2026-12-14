from __future__ import annotations

import pytest

from expiry_lab.reference_integration import (
    EXPECTED_FIXTURE_OBSERVATIONS,
    OBSERVATION_MAP,
    REQUIRED_OBSERVATION_KEYS,
    parse_foundry_observations,
    validate_reference_observations,
)


def test_parser_reads_machine_observation_lines() -> None:
    output = "\n".join(
        f"REFOBS|{key}| {value}"
        for key, value in EXPECTED_FIXTURE_OBSERVATIONS.items()
    )
    assert parse_foundry_observations(output) == EXPECTED_FIXTURE_OBSERVATIONS


def test_parser_accepts_colon_and_underscore_grouping() -> None:
    assert parse_foundry_observations("REFOBS|deposit_claimed_shares|: 100_000_000") == {
        "deposit_claimed_shares": 100_000_000
    }


def test_parser_rejects_duplicate_keys() -> None:
    with pytest.raises(ValueError, match="duplicate Foundry observation"):
        parse_foundry_observations("REFOBS|deposit_pending_assets| 0\nREFOBS|deposit_pending_assets| 0")


def test_parser_rejects_missing_observations_at_validation() -> None:
    assert validate_reference_observations({"deposit_pending_assets": 0})


def test_fixture_values_match_reference_invariants() -> None:
    assert validate_reference_observations(EXPECTED_FIXTURE_OBSERVATIONS) == []


def test_every_observation_has_a_project_mapping() -> None:
    assert set(REQUIRED_OBSERVATION_KEYS) == set(OBSERVATION_MAP)
    assert all(OBSERVATION_MAP[key]["project_fact"].startswith("reference.") for key in REQUIRED_OBSERVATION_KEYS)
