from __future__ import annotations

import pytest

from expiry_lab.reference_integration.cancellation import (
    EXPECTED_CANCELLATION_OBSERVATIONS,
    REQUIRED_CANCELLATION_OBSERVATION_KEYS,
    parse_cancellation_observations,
    validate_cancellation_observations,
)


def test_parser_reads_all_expected_cancellation_observations() -> None:
    output = "\n".join(
        f"REFOBS|{key}| {value}"
        for key, value in EXPECTED_CANCELLATION_OBSERVATIONS.items()
    )
    assert parse_cancellation_observations(output) == EXPECTED_CANCELLATION_OBSERVATIONS


def test_parser_accepts_ansi_codes_and_digit_grouping() -> None:
    output = "\x1b[32mREFOBS|deposit_cancel_claimed_assets| 100_000_000\x1b[0m"
    assert parse_cancellation_observations(output) == {
        "deposit_cancel_claimed_assets": 100_000_000
    }


def test_parser_rejects_duplicate_observation_keys() -> None:
    output = "REFOBS|deposit_cancel_claimed_assets| 100\nREFOBS|deposit_cancel_claimed_assets| 100"
    with pytest.raises(ValueError, match="duplicate cancellation observation"):
        parse_cancellation_observations(output)


def test_parser_rejects_output_without_observations() -> None:
    with pytest.raises(ValueError, match="no cancellation REFOBS"):
        parse_cancellation_observations("forge completed without REFOBS")


def test_validator_rejects_missing_observation() -> None:
    assert validate_cancellation_observations({"deposit_cancel_claimed_assets": 100_000_000})


def test_validator_rejects_extra_observation() -> None:
    observations = dict(EXPECTED_CANCELLATION_OBSERVATIONS)
    observations["unexpected_key"] = 1
    failures = validate_cancellation_observations(observations)
    assert any("unexpected observation" in item for item in failures)


def test_validator_rejects_incorrect_amount() -> None:
    observations = dict(EXPECTED_CANCELLATION_OBSERVATIONS)
    observations["redeem_cancel_claimed_shares"] = 99
    failures = validate_cancellation_observations(observations)
    assert any("redeem_cancel_claimed_shares" in item for item in failures)


def test_validator_rejects_boolean_as_integer() -> None:
    observations = dict(EXPECTED_CANCELLATION_OBSERVATIONS)
    observations["deposit_cancel_outbound_message_valid"] = True
    failures = validate_cancellation_observations(observations)
    assert any("must be an integer" in item for item in failures)


def test_expected_key_contract_is_stable_and_unique() -> None:
    assert len(REQUIRED_CANCELLATION_OBSERVATION_KEYS) == len(
        set(REQUIRED_CANCELLATION_OBSERVATION_KEYS)
    )
    assert set(REQUIRED_CANCELLATION_OBSERVATION_KEYS) == set(EXPECTED_CANCELLATION_OBSERVATIONS)
