"""Parse and validate deterministic observations emitted by the Foundry fixture."""

from __future__ import annotations

import re
from collections.abc import Mapping

FIXTURE_AMOUNT = 100_000_000

OBSERVATION_MAP: dict[str, dict[str, str]] = {
    "deposit_claimed_shares": {
        "phase": "deposit_claimed",
        "unit": "share_base_units",
        "reference_surface": "AsyncVault.deposit / AsyncRequestManager._processDeposit",
        "project_fact": "reference.deposit_claimed",
        "project_system": "token_enforcement",
    },
    "deposit_pending_assets": {
        "phase": "deposit_claimed",
        "unit": "asset_base_units",
        "reference_surface": "AsyncRequestManager.investments.pendingDepositRequest",
        "project_fact": "reference.deposit_claimed",
        "project_system": "servicing",
    },
    "redeem_request_pending_shares": {
        "phase": "redeem_requested",
        "unit": "share_base_units",
        "reference_surface": "AsyncRequestManager.requestRedeem",
        "project_fact": "reference.redeem_requested",
        "project_system": "token_enforcement",
    },
    "redeem_request_escrow_shares": {
        "phase": "redeem_requested",
        "unit": "share_base_units",
        "reference_surface": "Spoke.transferSharesFrom",
        "project_fact": "reference.redeem_requested",
        "project_system": "token_enforcement",
    },
    "redeem_request_max_withdraw": {
        "phase": "redeem_requested",
        "unit": "asset_base_units",
        "reference_surface": "AsyncRequestManager.maxWithdraw",
        "project_fact": "reference.redeem_requested",
        "project_system": "payment",
    },
    "redeem_fulfilled_pending_shares": {
        "phase": "redeem_fulfilled",
        "unit": "share_base_units",
        "reference_surface": "AsyncRequestManager.fulfillRedeemRequest",
        "project_fact": "reference.redeem_fulfilled",
        "project_system": "token_enforcement",
    },
    "redeem_fulfilled_max_withdraw": {
        "phase": "redeem_fulfilled",
        "unit": "asset_base_units",
        "reference_surface": "AsyncRequestManager.fulfillRedeemRequest / maxWithdraw",
        "project_fact": "reference.redeem_fulfilled",
        "project_system": "payment",
    },
    "redeem_fulfilled_max_redeem": {
        "phase": "redeem_fulfilled",
        "unit": "share_base_units",
        "reference_surface": "AsyncRequestManager.maxRedeem",
        "project_fact": "reference.redeem_fulfilled",
        "project_system": "token_enforcement",
    },
    "redeem_fulfilled_escrow_shares": {
        "phase": "redeem_fulfilled",
        "unit": "share_base_units",
        "reference_surface": "Spoke.revoke / pool escrow share balance",
        "project_fact": "reference.redeem_fulfilled",
        "project_system": "token_enforcement",
    },
    "redeem_fulfilled_reserved_assets": {
        "phase": "redeem_fulfilled",
        "unit": "asset_base_units",
        "reference_surface": "Spoke.reserve / spoke escrow asset balance",
        "project_fact": "reference.redeem_fulfilled",
        "project_system": "payment",
    },
    "claim_user_asset_balance": {
        "phase": "redeem_claimed",
        "unit": "asset_base_units",
        "reference_surface": "AsyncRequestManager._processRedeem / Spoke.withdrawReserved",
        "project_fact": "reference.redeem_claimed",
        "project_system": "payment",
    },
    "claim_remaining_max_withdraw": {
        "phase": "redeem_claimed",
        "unit": "asset_base_units",
        "reference_surface": "AsyncRequestManager.maxWithdraw",
        "project_fact": "reference.redeem_claimed",
        "project_system": "payment",
    },
    "claim_remaining_max_redeem": {
        "phase": "redeem_claimed",
        "unit": "share_base_units",
        "reference_surface": "AsyncRequestManager.maxRedeem",
        "project_fact": "reference.redeem_claimed",
        "project_system": "token_enforcement",
    },
    "claim_user_share_balance": {
        "phase": "redeem_claimed",
        "unit": "share_base_units",
        "reference_surface": "ShareToken.balanceOf(investor)",
        "project_fact": "reference.redeem_claimed",
        "project_system": "token_enforcement",
    },
}

EXPECTED_FIXTURE_OBSERVATIONS: dict[str, int] = {
    "deposit_claimed_shares": FIXTURE_AMOUNT,
    "deposit_pending_assets": 0,
    "redeem_request_pending_shares": FIXTURE_AMOUNT,
    "redeem_request_escrow_shares": FIXTURE_AMOUNT,
    "redeem_request_max_withdraw": 0,
    "redeem_fulfilled_pending_shares": 0,
    "redeem_fulfilled_max_withdraw": FIXTURE_AMOUNT,
    "redeem_fulfilled_max_redeem": FIXTURE_AMOUNT,
    "redeem_fulfilled_escrow_shares": 0,
    "redeem_fulfilled_reserved_assets": FIXTURE_AMOUNT,
    "claim_user_asset_balance": FIXTURE_AMOUNT,
    "claim_remaining_max_withdraw": 0,
    "claim_remaining_max_redeem": 0,
    "claim_user_share_balance": 0,
}

REQUIRED_OBSERVATION_KEYS = tuple(EXPECTED_FIXTURE_OBSERVATIONS)
_OBSERVATION_PATTERN = re.compile(
    r"REFOBS\|(?P<key>[a-z0-9_]+)\|\s*[:=]?\s*(?P<value>[0-9][0-9_]*)"
)
_ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def parse_foundry_observations(output: str) -> dict[str, int]:
    """Extract unique ``REFOBS|key| value`` lines from Foundry console output."""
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
            raise ValueError(f"duplicate Foundry observation key: {key}")
        observations[key] = value
    if not observations:
        raise ValueError("no REFOBS observations found in Foundry output")
    return observations


def validate_reference_observations(
    observations: Mapping[str, int],
) -> list[str]:
    """Return deterministic fixture-invariant failures; an empty list means pass."""
    failures: list[str] = []
    expected_keys = set(REQUIRED_OBSERVATION_KEYS)
    actual_keys = set(observations)
    missing = sorted(expected_keys - actual_keys)
    extra = sorted(actual_keys - expected_keys)
    if missing:
        failures.append(f"missing observations: {', '.join(missing)}")
    if extra:
        failures.append(f"unexpected observations: {', '.join(extra)}")
    for key in sorted(expected_keys & actual_keys):
        actual = observations[key]
        expected = EXPECTED_FIXTURE_OBSERVATIONS[key]
        if isinstance(actual, bool) or not isinstance(actual, int):
            failures.append(f"{key} must be an integer observation")
        elif actual != expected:
            failures.append(f"{key}: expected {expected}, observed {actual}")
    return failures
