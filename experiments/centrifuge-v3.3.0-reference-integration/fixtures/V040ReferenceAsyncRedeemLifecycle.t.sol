// SPDX-License-Identifier: BUSL-1.1
pragma solidity 0.8.28;

import {AsyncVault, VaultBaseTest as BaseTest} from "./VaultBaseTest.sol";
import {CastLib} from "../../../src/misc/libraries/CastLib.sol";
import {IShareToken} from "../../../src/token/interfaces/IShareToken.sol";
import {console2} from "forge-std/console2.sol";

/// @notice Deterministic, spoke-side reference fixture for the async deposit -> redeem -> claim path.
/// @dev Uses Centrifuge's own VaultBaseTest deployment and MockCentrifugeChainDirect helper.
///      Outbound requests use the test's mock adapter set; inbound hub callbacks are injected
///      directly through SpokeHandler by MockCentrifugeChainDirect. This is NOT a two-chain fork.
contract V040ReferenceAsyncRedeemLifecycle is BaseTest {
    using CastLib for *;

    uint128 internal constant FIXTURE_AMOUNT = 100_000_000; // 100 units at the fixture asset's 6 decimals.

    function testReferenceAsyncRedeemLifecycle() public {
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);
        IShareToken shareToken = IShareToken(address(vault.share()));

        // The inherited helper executes requestDeposit -> spoke callback -> deposit claim.
        deposit(vaultAddress, self, FIXTURE_AMOUNT);
        assertEq(shareToken.balanceOf(self), FIXTURE_AMOUNT, "deposit claim did not deliver shares");
        assertEq(vault.pendingDepositRequest(0, self), 0, "deposit request remains pending after claim");

        console2.log("REFOBS|deposit_claimed_shares|", shareToken.balanceOf(self));
        console2.log("REFOBS|deposit_pending_assets|", vault.pendingDepositRequest(0, self));

        // REQUEST: shares leave the investor and enter the pool escrow; no asset payout is yet claimable.
        vault.requestRedeem(FIXTURE_AMOUNT, self, self);
        uint256 escrowSharesAtRequest = shareToken.balanceOf(address(spoke.escrow(vault.poolId())));
        assertEq(vault.pendingRedeemRequest(0, self), FIXTURE_AMOUNT, "redeem request not pending");
        assertEq(escrowSharesAtRequest, FIXTURE_AMOUNT, "shares not moved to pool escrow");
        assertEq(vault.maxWithdraw(self), 0, "assets became claimable before fulfillment");

        console2.log("REFOBS|redeem_request_pending_shares|", vault.pendingRedeemRequest(0, self));
        console2.log("REFOBS|redeem_request_escrow_shares|", escrowSharesAtRequest);
        console2.log("REFOBS|redeem_request_max_withdraw|", vault.maxWithdraw(self));

        // CALLBACK: the fixture's direct hub simulator delivers the real callback entrypoint
        // through SpokeHandler, which routes to AsyncRequestManager.callback().
        uint128 assets = uint128((uint256(FIXTURE_AMOUNT) * 1e18) / uint256(defaultPrice));
        centrifugeChain.isFulfilledRedeemRequest(
            vault.poolId().raw(),
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            assets,
            FIXTURE_AMOUNT,
            0
        );

        uint256 reservedAssetBalance = erc20.balanceOf(address(escrowFactory.escrow(vault.poolId())));
        assertEq(vault.pendingRedeemRequest(0, self), 0, "pending redeem not cleared by callback");
        assertEq(vault.maxWithdraw(self), assets, "callback did not expose fulfilled assets");
        assertEq(vault.maxRedeem(self), FIXTURE_AMOUNT, "callback did not expose fulfilled shares");
        assertEq(
            shareToken.balanceOf(address(spoke.escrow(vault.poolId()))),
            0,
            "fulfilled shares remain in pool escrow"
        );
        assertEq(reservedAssetBalance, assets, "redemption assets not present in spoke escrow");

        console2.log("REFOBS|redeem_fulfilled_pending_shares|", vault.pendingRedeemRequest(0, self));
        console2.log("REFOBS|redeem_fulfilled_max_withdraw|", vault.maxWithdraw(self));
        console2.log("REFOBS|redeem_fulfilled_max_redeem|", vault.maxRedeem(self));
        console2.log("REFOBS|redeem_fulfilled_escrow_shares|", shareToken.balanceOf(address(spoke.escrow(vault.poolId()))));
        console2.log("REFOBS|redeem_fulfilled_reserved_assets|", reservedAssetBalance);

        // CLAIM: the investor withdraws only the amount made claimable by the callback.
        vault.withdraw(assets, self, self);
        assertEq(erc20.balanceOf(self), assets, "withdraw claim did not transfer the reserved assets");
        assertEq(vault.maxWithdraw(self), 0, "withdraw claim left maxWithdraw non-zero");
        assertEq(vault.maxRedeem(self), 0, "withdraw claim left maxRedeem non-zero");
        assertEq(shareToken.balanceOf(self), 0, "redeemed shares remain with investor");

        console2.log("REFOBS|claim_user_asset_balance|", erc20.balanceOf(self));
        console2.log("REFOBS|claim_remaining_max_withdraw|", vault.maxWithdraw(self));
        console2.log("REFOBS|claim_remaining_max_redeem|", vault.maxRedeem(self));
        console2.log("REFOBS|claim_user_share_balance|", shareToken.balanceOf(self));
    }
}
