from __future__ import annotations

import pytest

from expiry_lab.reference_integration.partial_fulfillment import (
    OBSERVATION_SPECS,
    REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS,
    parse_partial_fulfillment_observations,
    validate_partial_fulfillment_observations,
)


def expected_observations() -> dict[str, int]:
    return {
        key: int(spec["expected"] if spec["expected"] is not None else 0)
        for key, spec in OBSERVATION_SPECS.items()
    }


def test_parser_reads_all_required_partial_fulfillment_observations() -> None:
    expected = expected_observations()
    output = "\n".join(f"REFOBS|{key}| {value}" for key, value in expected.items())
    assert parse_partial_fulfillment_observations(output) == expected


def test_parser_accepts_ansi_codes_and_digit_grouping() -> None:
    output = "\x1b[32mREFOBS|deposit_initial_pending_assets| 100_000_000\x1b[0m"
    assert parse_partial_fulfillment_observations(output) == {
        "deposit_initial_pending_assets": 100_000_000
    }


def test_parser_rejects_duplicate_observation_keys() -> None:
    output = (
        "REFOBS|deposit_initial_pending_assets| 100\n"
        "REFOBS|deposit_initial_pending_assets| 100"
    )
    with pytest.raises(ValueError, match="duplicate partial-fulfillment observation"):
        parse_partial_fulfillment_observations(output)


def test_parser_rejects_malformed_observation_line() -> None:
    with pytest.raises(ValueError, match="malformed partial-fulfillment observation"):
        parse_partial_fulfillment_observations("REFOBS|deposit_bad| not-a-number")


def test_parser_rejects_output_without_observations() -> None:
    with pytest.raises(ValueError, match="no partial-fulfillment REFOBS"):
        parse_partial_fulfillment_observations("forge completed without observations")


def test_validator_accepts_reference_observation_contract() -> None:
    assert validate_partial_fulfillment_observations(expected_observations()) == []


def test_validator_rejects_missing_observation() -> None:
    observations = expected_observations()
    observations.pop("redeem_second_weighted_price")
    failures = validate_partial_fulfillment_observations(observations)
    assert any("missing observation: redeem_second_weighted_price" in item for item in failures)


def test_validator_rejects_extra_observation() -> None:
    observations = expected_observations()
    observations["unexpected_key"] = 1
    failures = validate_partial_fulfillment_observations(observations)
    assert any("unexpected observation" in item for item in failures)


def test_validator_rejects_incorrect_weighted_price() -> None:
    observations = expected_observations()
    observations["deposit_second_weighted_price"] += 1
    failures = validate_partial_fulfillment_observations(observations)
    assert any("deposit_second_weighted_price" in item for item in failures)


def test_validator_applies_explicit_rounding_tolerance() -> None:
    observations = expected_observations()
    observations["deposit_first_claimable_assets"] += 2
    assert validate_partial_fulfillment_observations(observations) == []
    observations["deposit_first_claimable_assets"] += 1
    failures = validate_partial_fulfillment_observations(observations)
    assert any("deposit_first_claimable_assets" in item for item in failures)


def test_validator_rejects_boolean_and_negative_values() -> None:
    observations = expected_observations()
    observations["deposit_initial_pending_assets"] = True  # type: ignore[assignment]
    observations["redeem_final_escrow_asset_token_balance"] = -1
    failures = validate_partial_fulfillment_observations(observations)
    assert any("must be an integer" in item for item in failures)
    assert any("must be non-negative" in item for item in failures)


def test_observation_contract_is_unique_and_complete() -> None:
    assert len(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS) == len(
        set(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS)
    )
    assert set(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS) == set(OBSERVATION_SPECS)
