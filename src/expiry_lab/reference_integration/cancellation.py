"""Parse and validate Centrifuge v3.3.0 cancellation/callback observations."""

from __future__ import annotations

import re
from collections.abc import Mapping

FIXTURE_AMOUNT = 100_000_000

EXPECTED_CANCELLATION_OBSERVATIONS: dict[str, int] = {
    "deposit_cancel_pending_assets_before_cancel": FIXTURE_AMOUNT,
    "deposit_cancel_cancel_pending_before_callback": 1,
    "deposit_cancel_outbound_message_valid": 1,
    "deposit_cancel_duplicate_attempt_rejected": 1,
    "deposit_cancel_pending_assets_after_callback": 0,
    "deposit_cancel_cancel_pending_after_callback": 0,
    "deposit_cancel_claimable_assets_before_claim": FIXTURE_AMOUNT,
    "deposit_cancel_claimed_assets": FIXTURE_AMOUNT,
    "deposit_cancel_user_asset_balance_after_claim": FIXTURE_AMOUNT,
    "deposit_cancel_claimable_assets_after_claim": 0,
    "redeem_cancel_pending_shares_before_cancel": FIXTURE_AMOUNT,
    "redeem_cancel_escrow_shares_before_cancel": FIXTURE_AMOUNT,
    "redeem_cancel_cancel_pending_before_callback": 1,
    "redeem_cancel_outbound_message_valid": 1,
    "redeem_cancel_duplicate_attempt_rejected": 1,
    "redeem_cancel_pending_shares_after_callback": 0,
    "redeem_cancel_cancel_pending_after_callback": 0,
    "redeem_cancel_claimable_shares_before_claim": FIXTURE_AMOUNT,
    "redeem_cancel_claimed_shares": FIXTURE_AMOUNT,
    "redeem_cancel_user_share_balance_after_claim": FIXTURE_AMOUNT,
    "redeem_cancel_escrow_shares_after_claim": 0,
    "redeem_cancel_claimable_shares_after_claim": 0,
}


def _observation_metadata(key: str) -> dict[str, str]:
    if key.startswith("deposit_cancel"):
        if "before_claim" in key or "claimed_" in key or "after_claim" in key:
            phase = "refund_claim"
            surface = (
                "AsyncVault.claimCancelDepositRequest / "
                "AsyncRequestManager.claimCancelDepositRequest"
            )
        elif "after_callback" in key or "claimable_assets_before_claim" in key:
            phase = "cancel_callback"
            surface = "AsyncRequestManager.fulfillDepositRequest / SpokeHandler.requestCallback"
        else:
            phase = "cancel_request"
            surface = "AsyncVault.cancelDepositRequest / AsyncRequestManager.cancelDepositRequest"
        unit = "asset_base_units" if "asset" in key else "boolean_or_count"
    else:
        if "before_claim" in key or "claimed_" in key or "after_claim" in key:
            phase = "refund_claim"
            surface = (
                "AsyncVault.claimCancelRedeemRequest / "
                "AsyncRequestManager.claimCancelRedeemRequest"
            )
        elif "after_callback" in key or "claimable_shares_before_claim" in key:
            phase = "cancel_callback"
            surface = "AsyncRequestManager.fulfillRedeemRequest / SpokeHandler.requestCallback"
        else:
            phase = "cancel_request"
            surface = (
                "BaseAsyncRedeemVault.cancelRedeemRequest / "
                "AsyncRequestManager.cancelRedeemRequest"
            )
        unit = "share_base_units" if "share" in key else "boolean_or_count"
    return {"phase": phase, "unit": unit, "reference_surface": surface}


CANCELLATION_OBSERVATION_MAP: dict[str, dict[str, str]] = {
    key: _observation_metadata(key) for key in EXPECTED_CANCELLATION_OBSERVATIONS
}

REQUIRED_CANCELLATION_OBSERVATION_KEYS = tuple(EXPECTED_CANCELLATION_OBSERVATIONS)
_OBSERVATION_PATTERN = re.compile(
    r"REFOBS\|(?P<key>[a-z0-9_]+)\|\s*[:=]?\s*(?P<value>[0-9][0-9_]*)"
)
_ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def parse_cancellation_observations(output: str) -> dict[str, int]:
    """Parse unique integer REFOBS lines from Foundry output."""
    if not isinstance(output, str):
        raise TypeError("Foundry output must be a string")
    clean_output = _ANSI_ESCAPE_PATTERN.sub("", output)
    observations: dict[str, int] = {}
    for line in clean_output.splitlines():
        match = _OBSERVATION_PATTERN.search(line)
        if match is None:
            continue
        key = match.group("key")
        value = int(match.group("value").replace("_", ""))
        if key in observations:
            raise ValueError(f"duplicate cancellation observation key: {key}")
        observations[key] = value
    if not observations:
        raise ValueError("no cancellation REFOBS observations found")
    return observations


def validate_cancellation_observations(observations: Mapping[str, int]) -> list[str]:
    """Return invariant failures; an empty list means the fixture matched its assertions."""
    failures: list[str] = []
    expected_keys = set(REQUIRED_CANCELLATION_OBSERVATION_KEYS)
    actual_keys = set(observations)
    for key in sorted(expected_keys - actual_keys):
        failures.append(f"missing observation: {key}")
    for key in sorted(actual_keys - expected_keys):
        failures.append(f"unexpected observation: {key}")
    for key in sorted(expected_keys & actual_keys):
        actual = observations[key]
        if isinstance(actual, bool) or not isinstance(actual, int):
            failures.append(f"{key} must be an integer")
        elif actual != EXPECTED_CANCELLATION_OBSERVATIONS[key]:
            failures.append(
                f"{key}: expected {EXPECTED_CANCELLATION_OBSERVATIONS[key]}, observed {actual}"
            )
    return failures
