// SPDX-License-Identifier: BUSL-1.1
pragma solidity 0.8.28;

import {AsyncVault, VaultBaseTest as BaseTest} from "./VaultBaseTest.sol";
import {IAsyncRequestManager} from "../../../src/vaults/interfaces/IVaultManagers.sol";
import {MessageLib} from "../../../src/core/messaging/libraries/MessageLib.sol";
import {RequestMessageLib} from "../../../src/vaults/libraries/RequestMessageLib.sol";
import {IShareToken} from "../../../src/token/interfaces/IShareToken.sol";
import {console2} from "forge-std/console2.sol";

/// @notice Exercises the pinned v3.3.0 cancellation request -> callback -> claim paths.
/// @dev Uses Centrifuge's VaultBaseTest deployment and MockCentrifugeChainDirect. Outbound
///      requests pass through the configured MockAdapter; inbound callbacks enter the real
///      SpokeHandler.requestCallback and AsyncRequestManager callback path. This is not a
///      live adapter or two-chain fork.
contract V040ReferenceCancellationCallbacks is BaseTest {
    using MessageLib for *;
    using RequestMessageLib for *;

    uint128 internal constant FIXTURE_AMOUNT = 100_000_000;

    function testReferenceDepositCancellationLifecycle() public {
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);
        centrifugeChain.updateMember(
            vault.poolId().raw(), vault.scId().raw(), self, type(uint64).max
        );

        erc20.mint(self, FIXTURE_AMOUNT);
        erc20.approve(vaultAddress, FIXTURE_AMOUNT);
        vault.requestDeposit(FIXTURE_AMOUNT, self, self);

        assertEq(
            vault.pendingDepositRequest(0, self), FIXTURE_AMOUNT, "deposit request not pending"
        );
        assertEq(erc20.balanceOf(self), 0, "deposit assets were not escrowed");
        console2.log(
            "REFOBS|deposit_cancel_pending_assets_before_cancel|",
            vault.pendingDepositRequest(0, self)
        );

        vault.cancelDepositRequest(0, self);
        assertTrue(vault.pendingCancelDepositRequest(0, self), "deposit cancellation not pending");
        console2.log("REFOBS|deposit_cancel_cancel_pending_before_callback|", uint256(1));

        MessageLib.Request memory outbound = adapter1.values_bytes("send").deserializeRequest();
        assertEq(outbound.poolId, vault.poolId().raw(), "cancel-deposit pool id mismatch");
        assertEq(outbound.scId, vault.scId().raw(), "cancel-deposit share class mismatch");
        assertEq(outbound.assetId, assetId, "cancel-deposit asset id mismatch");
        RequestMessageLib.CancelDepositRequest memory cancelMessage =
            RequestMessageLib.deserializeCancelDepositRequest(outbound.payload);
        assertEq(
            cancelMessage.investor, bytes32(bytes20(self)), "cancel-deposit investor mismatch"
        );
        console2.log("REFOBS|deposit_cancel_outbound_message_valid|", uint256(1));

        vm.expectRevert(IAsyncRequestManager.CancellationIsPending.selector);
        vault.cancelDepositRequest(0, self);
        console2.log("REFOBS|deposit_cancel_duplicate_attempt_rejected|", uint256(1));

        // The direct hub test helper sends the encoded cancellation result through the real
        // SpokeHandler.requestCallback -> AsyncRequestManager callback path.
        centrifugeChain.isFulfilledDepositRequest(
            vault.poolId().raw(),
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            0,
            0,
            FIXTURE_AMOUNT
        );

        assertEq(vault.pendingDepositRequest(0, self), 0, "deposit pending amount not cleared");
        assertFalse(
            vault.pendingCancelDepositRequest(0, self), "deposit cancellation flag not cleared"
        );
        assertEq(
            vault.claimableCancelDepositRequest(0, self),
            FIXTURE_AMOUNT,
            "deposit cancellation refund not claimable"
        );
        console2.log(
            "REFOBS|deposit_cancel_pending_assets_after_callback|",
            vault.pendingDepositRequest(0, self)
        );
        console2.log("REFOBS|deposit_cancel_cancel_pending_after_callback|", uint256(0));
        console2.log(
            "REFOBS|deposit_cancel_claimable_assets_before_claim|",
            vault.claimableCancelDepositRequest(0, self)
        );

        uint256 claimedAssets = vault.claimCancelDepositRequest(0, self, self);
        assertEq(claimedAssets, FIXTURE_AMOUNT, "deposit cancellation claim amount mismatch");
        assertEq(
            erc20.balanceOf(self), FIXTURE_AMOUNT, "deposit cancellation refund not returned to investor"
        );
        assertEq(
            vault.claimableCancelDepositRequest(0, self), 0, "deposit cancellation claimable not cleared"
        );
        console2.log("REFOBS|deposit_cancel_claimed_assets|", claimedAssets);
        console2.log(
            "REFOBS|deposit_cancel_user_asset_balance_after_claim|", erc20.balanceOf(self)
        );
        console2.log(
            "REFOBS|deposit_cancel_claimable_assets_after_claim|",
            vault.claimableCancelDepositRequest(0, self)
        );
    }

    function testReferenceRedeemCancellationLifecycle() public {
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);
        IShareToken shareToken = IShareToken(address(vault.share()));
        deposit(vaultAddress, self, FIXTURE_AMOUNT);

        vault.requestRedeem(FIXTURE_AMOUNT, self, self);
        assertEq(vault.pendingRedeemRequest(0, self), FIXTURE_AMOUNT, "redeem request not pending");
        assertEq(
            shareToken.balanceOf(address(spoke.escrow(vault.poolId()))),
            FIXTURE_AMOUNT,
            "redeem shares not transferred to pool escrow"
        );
        console2.log(
            "REFOBS|redeem_cancel_pending_shares_before_cancel|",
            vault.pendingRedeemRequest(0, self)
        );
        console2.log(
            "REFOBS|redeem_cancel_escrow_shares_before_cancel|",
            shareToken.balanceOf(address(spoke.escrow(vault.poolId())))
        );

        vault.cancelRedeemRequest(0, self);
        assertTrue(vault.pendingCancelRedeemRequest(0, self), "redeem cancellation not pending");
        console2.log("REFOBS|redeem_cancel_cancel_pending_before_callback|", uint256(1));

        MessageLib.Request memory outbound = adapter1.values_bytes("send").deserializeRequest();
        assertEq(outbound.poolId, vault.poolId().raw(), "cancel-redeem pool id mismatch");
        assertEq(outbound.scId, vault.scId().raw(), "cancel-redeem share class mismatch");
        assertEq(outbound.assetId, assetId, "cancel-redeem asset id mismatch");
        RequestMessageLib.CancelRedeemRequest memory cancelMessage =
            RequestMessageLib.deserializeCancelRedeemRequest(outbound.payload);
        assertEq(cancelMessage.investor, bytes32(bytes20(self)), "cancel-redeem investor mismatch");
        console2.log("REFOBS|redeem_cancel_outbound_message_valid|", uint256(1));

        vm.expectRevert(IAsyncRequestManager.CancellationIsPending.selector);
        vault.cancelRedeemRequest(0, self);
        console2.log("REFOBS|redeem_cancel_duplicate_attempt_rejected|", uint256(1));

        // FulfilledRedeemRequest with zero fulfilled values and the full cancelled-share amount.
        centrifugeChain.isFulfilledRedeemRequest(
            vault.poolId().raw(),
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            0,
            0,
            FIXTURE_AMOUNT
        );

        assertEq(vault.pendingRedeemRequest(0, self), 0, "redeem pending amount not cleared");
        assertFalse(
            vault.pendingCancelRedeemRequest(0, self), "redeem cancellation flag not cleared"
        );
        assertEq(
            vault.claimableCancelRedeemRequest(0, self),
            FIXTURE_AMOUNT,
            "redeem cancellation shares not claimable"
        );
        console2.log(
            "REFOBS|redeem_cancel_pending_shares_after_callback|",
            vault.pendingRedeemRequest(0, self)
        );
        console2.log("REFOBS|redeem_cancel_cancel_pending_after_callback|", uint256(0));
        console2.log(
            "REFOBS|redeem_cancel_claimable_shares_before_claim|",
            vault.claimableCancelRedeemRequest(0, self)
        );

        uint256 claimedShares = vault.claimCancelRedeemRequest(0, self, self);
        assertEq(claimedShares, FIXTURE_AMOUNT, "redeem cancellation claim amount mismatch");
        assertEq(
            shareToken.balanceOf(self), FIXTURE_AMOUNT, "redeem cancellation shares not returned"
        );
        assertEq(
            shareToken.balanceOf(address(spoke.escrow(vault.poolId()))),
            0,
            "redeem cancellation shares remain escrowed"
        );
        assertEq(
            vault.claimableCancelRedeemRequest(0, self), 0, "redeem cancellation claimable not cleared"
        );
        console2.log("REFOBS|redeem_cancel_claimed_shares|", claimedShares);
        console2.log(
            "REFOBS|redeem_cancel_user_share_balance_after_claim|", shareToken.balanceOf(self)
        );
        console2.log(
            "REFOBS|redeem_cancel_escrow_shares_after_claim|",
            shareToken.balanceOf(address(spoke.escrow(vault.poolId())))
        );
        console2.log(
            "REFOBS|redeem_cancel_claimable_shares_after_claim|",
            vault.claimableCancelRedeemRequest(0, self)
        );
    }
}
