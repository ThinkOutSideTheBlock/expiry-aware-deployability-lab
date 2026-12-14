"""Observation contract for the pinned Centrifuge v3.3.0 partial-fulfillment fixture."""

from __future__ import annotations

import re

ANSI_ESCAPE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
OBSERVATION_SPECS: dict[str, dict[str, object]] = {
    "deposit_initial_pending_assets": {"phase": "deposit_request", "unit": "asset_base_units", "expected": 100_000_000, "tolerance": 0, "surface": "AsyncRequestManager.pendingDepositRequest"},
    "deposit_initial_user_asset_balance": {"phase": "deposit_request", "unit": "asset_base_units", "expected": 0, "tolerance": 0, "surface": "ERC20.balanceOf(investor)"},
    "deposit_first_pending_assets": {"phase": "deposit_callback_1", "unit": "asset_base_units", "expected": 50_000_000, "tolerance": 0, "surface": "AsyncRequestManager.fulfillDepositRequest"},
    "deposit_first_max_mint_shares": {"phase": "deposit_callback_1", "unit": "share_base_units", "expected": 35_714_285_714_285_714_285, "tolerance": 0, "surface": "AsyncRequestManager.maxMint"},
    "deposit_first_claimable_assets": {"phase": "deposit_callback_1", "unit": "asset_base_units", "expected": 50_000_000, "tolerance": 2, "surface": "AsyncVault.claimableDepositRequest / maxDeposit"},
    "deposit_first_weighted_price": {"phase": "deposit_callback_1", "unit": "asset_per_share_1e18", "expected": 1_400_000_000_000_000_000, "tolerance": 0, "surface": "AsyncRequestManager.investments.depositPrice"},
    "deposit_first_escrow_share_balance": {"phase": "deposit_callback_1", "unit": "share_base_units", "expected": 35_714_285_714_285_714_285, "tolerance": 0, "surface": "Spoke.escrow share-token balance"},
    "deposit_first_user_share_balance": {"phase": "deposit_callback_1", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "IShareToken.balanceOf(investor)"},
    "deposit_second_pending_assets": {"phase": "deposit_callback_2", "unit": "asset_base_units", "expected": 0, "tolerance": 0, "surface": "AsyncRequestManager.pendingDepositRequest"},
    "deposit_second_max_mint_shares": {"phase": "deposit_callback_2", "unit": "share_base_units", "expected": 77_380_952_380_952_380_951, "tolerance": 0, "surface": "AsyncRequestManager.maxMint"},
    "deposit_second_claimable_assets": {"phase": "deposit_callback_2", "unit": "asset_base_units", "expected": 100_000_000, "tolerance": 2, "surface": "AsyncVault.claimableDepositRequest / maxDeposit"},
    "deposit_second_weighted_price": {"phase": "deposit_callback_2", "unit": "asset_per_share_1e18", "expected": 1_292_307_679_384_615_384, "tolerance": 0, "surface": "AsyncRequestManager.investments.depositPrice"},
    "deposit_second_escrow_share_balance": {"phase": "deposit_callback_2", "unit": "share_base_units", "expected": 77_380_952_380_952_380_951, "tolerance": 0, "surface": "Spoke.escrow share-token balance"},
    "deposit_mint_claimed_assets": {"phase": "deposit_claim", "unit": "asset_base_units_equivalent", "expected": 100_000_000, "tolerance": 2, "surface": "AsyncVault.mint return value"},
    "deposit_final_user_share_balance": {"phase": "deposit_claim", "unit": "share_base_units", "expected": 77_380_952_380_952_380_951, "tolerance": 0, "surface": "IShareToken.balanceOf(investor)"},
    "deposit_final_escrow_share_balance": {"phase": "deposit_claim", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "Spoke.escrow share-token balance"},
    "deposit_final_pending_assets": {"phase": "deposit_claim", "unit": "asset_base_units", "expected": 0, "tolerance": 0, "surface": "AsyncRequestManager.pendingDepositRequest"},
    "deposit_final_max_mint_shares": {"phase": "deposit_claim", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "AsyncRequestManager.maxMint"},
    "deposit_final_claimable_assets": {"phase": "deposit_claim", "unit": "asset_base_units", "expected": 0, "tolerance": 0, "surface": "AsyncVault.claimableDepositRequest / maxDeposit"},
    "redeem_initial_pending_shares": {"phase": "redeem_request", "unit": "share_base_units", "expected": 100_000_000, "tolerance": 0, "surface": "AsyncRequestManager.pendingRedeemRequest"},
    "redeem_initial_escrow_share_balance": {"phase": "redeem_request", "unit": "share_base_units", "expected": 100_000_000, "tolerance": 0, "surface": "Spoke.escrow share-token balance"},
    "redeem_initial_user_share_balance": {"phase": "redeem_request", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "IShareToken.balanceOf(investor)"},
    "redeem_initial_available_asset_balance": {"phase": "redeem_liquidity_setup", "unit": "asset_base_units", "expected": 150_000_000, "tolerance": 0, "surface": "Spoke.availableBalanceOf / Escrow.availableBalanceOf"},
    "redeem_first_pending_shares": {"phase": "redeem_callback_1", "unit": "share_base_units", "expected": 50_000_000, "tolerance": 0, "surface": "AsyncRequestManager.fulfillRedeemRequest"},
    "redeem_first_max_withdraw_assets": {"phase": "redeem_callback_1", "unit": "asset_base_units", "expected": 75_000_000, "tolerance": 0, "surface": "AsyncRequestManager.maxWithdraw"},
    "redeem_first_max_redeem_shares": {"phase": "redeem_callback_1", "unit": "share_base_units", "expected": 50_000_000, "tolerance": 0, "surface": "AsyncRequestManager.maxRedeem"},
    "redeem_first_weighted_price": {"phase": "redeem_callback_1", "unit": "asset_per_share_1e18", "expected": 1_500_000_000_000_000_000, "tolerance": 0, "surface": "AsyncRequestManager.investments.redeemPrice"},
    "redeem_first_escrow_share_balance": {"phase": "redeem_callback_1", "unit": "share_base_units", "expected": 50_000_000, "tolerance": 0, "surface": "Spoke.escrow share-token balance"},
    "redeem_first_escrow_asset_token_balance": {"phase": "redeem_callback_1", "unit": "asset_base_units", "expected": 150_000_000, "tolerance": 0, "surface": "ERC20.balanceOf(Escrow)"},
    "redeem_first_available_asset_balance": {"phase": "redeem_callback_1", "unit": "asset_base_units", "expected": 75_000_000, "tolerance": 0, "surface": "Spoke.availableBalanceOf / Escrow.availableBalanceOf"},
    "redeem_second_pending_shares": {"phase": "redeem_callback_2", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "AsyncRequestManager.pendingRedeemRequest"},
    "redeem_second_max_withdraw_assets": {"phase": "redeem_callback_2", "unit": "asset_base_units", "expected": 125_000_000, "tolerance": 0, "surface": "AsyncRequestManager.maxWithdraw"},
    "redeem_second_max_redeem_shares": {"phase": "redeem_callback_2", "unit": "share_base_units", "expected": 100_000_000, "tolerance": 0, "surface": "AsyncRequestManager.maxRedeem"},
    "redeem_second_weighted_price": {"phase": "redeem_callback_2", "unit": "asset_per_share_1e18", "expected": 1_250_000_000_000_000_000, "tolerance": 0, "surface": "AsyncRequestManager.investments.redeemPrice"},
    "redeem_second_escrow_share_balance": {"phase": "redeem_callback_2", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "Spoke.escrow share-token balance"},
    "redeem_second_escrow_asset_token_balance": {"phase": "redeem_callback_2", "unit": "asset_base_units", "expected": 150_000_000, "tolerance": 0, "surface": "ERC20.balanceOf(Escrow)"},
    "redeem_second_available_asset_balance": {"phase": "redeem_callback_2", "unit": "asset_base_units", "expected": 25_000_000, "tolerance": 0, "surface": "Spoke.availableBalanceOf / Escrow.availableBalanceOf"},
    "redeem_claimed_assets": {"phase": "redeem_claim", "unit": "asset_base_units", "expected": 125_000_000, "tolerance": 0, "surface": "AsyncVault.redeem return value"},
    "redeem_final_user_asset_balance": {"phase": "redeem_claim", "unit": "asset_base_units", "expected": 125_000_000, "tolerance": 0, "surface": "ERC20.balanceOf(investor)"},
    "redeem_final_user_share_balance": {"phase": "redeem_claim", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "IShareToken.balanceOf(investor)"},
    "redeem_final_max_withdraw_assets": {"phase": "redeem_claim", "unit": "asset_base_units", "expected": 0, "tolerance": 0, "surface": "AsyncRequestManager.maxWithdraw"},
    "redeem_final_max_redeem_shares": {"phase": "redeem_claim", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "AsyncRequestManager.maxRedeem"},
    "redeem_final_escrow_share_balance": {"phase": "redeem_claim", "unit": "share_base_units", "expected": 0, "tolerance": 0, "surface": "Spoke.escrow share-token balance"},
    "redeem_final_escrow_asset_token_balance": {"phase": "redeem_claim", "unit": "asset_base_units", "expected": 25_000_000, "tolerance": 0, "surface": "ERC20.balanceOf(Escrow) after redeem claim"},
    "redeem_final_available_asset_balance": {"phase": "redeem_claim", "unit": "asset_base_units", "expected": 25_000_000, "tolerance": 0, "surface": "Spoke.availableBalanceOf / Escrow.availableBalanceOf"},
}

REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS = tuple(OBSERVATION_SPECS)


def parse_partial_fulfillment_observations(output: str) -> dict[str, int]:
    """Parse REFOBS lines while rejecting duplicate keys and malformed values."""
    clean = ANSI_ESCAPE.sub("", output)
    pattern = re.compile(r"^REFOBS\|([a-z0-9_]+)\|\s*(-?[0-9][0-9_]*)\s*$")
    observations: dict[str, int] = {}
    for line in clean.splitlines():
        if "REFOBS|" not in line:
            continue
        match = pattern.search(line.strip())
        if not match:
            raise ValueError(f"malformed partial-fulfillment observation line: {line!r}")
        key, raw_value = match.groups()
        if key in observations:
            raise ValueError(f"duplicate partial-fulfillment observation: {key}")
        observations[key] = int(raw_value.replace("_", ""))
    if not observations:
        raise ValueError("no partial-fulfillment REFOBS observations found")
    return observations


def validate_partial_fulfillment_observations(observations: dict[str, int]) -> list[str]:
    failures: list[str] = []
    expected_keys = set(REQUIRED_PARTIAL_FULFILLMENT_OBSERVATION_KEYS)
    actual_keys = set(observations)
    for key in sorted(expected_keys - actual_keys):
        failures.append(f"missing observation: {key}")
    for key in sorted(actual_keys - expected_keys):
        failures.append(f"unexpected observation: {key}")

    for key in sorted(expected_keys & actual_keys):
        value = observations[key]
        if type(value) is not int:
            failures.append(f"{key} must be an integer")
            continue
        if value < 0:
            failures.append(f"{key} must be non-negative")
            continue
        spec = OBSERVATION_SPECS[key]
        expected = spec["expected"]
        if expected is not None:
            tolerance = int(spec["tolerance"])
            if abs(value - int(expected)) > tolerance:
                failures.append(
                    f"{key} expected {expected} ± {tolerance}, observed {value}"
                )
    return failures
