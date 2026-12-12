// SPDX-License-Identifier: BUSL-1.1
pragma solidity 0.8.28;

import {AsyncVault, VaultBaseTest} from "./VaultBaseTest.sol";
import {
    IAsyncRequestManager
} from "../../../src/vaults/interfaces/IVaultManagers.sol";
import {
    ISpokeRequestManager
} from "../../../src/core/spoke/interfaces/ISpokeRequestManager.sol";
import {PoolId} from "../../../src/core/types/PoolId.sol";
import {ShareClassId} from "../../../src/core/types/ShareClassId.sol";
import {AssetId} from "../../../src/core/types/AssetId.sol";
import {IAuth} from "../../../src/misc/interfaces/IAuth.sol";

/// @dev Minimal drain-mode adapter: it accepts authenticated Hub callbacks and forwards
///      them to the existing AsyncRequestManager, but deliberately exposes no outbound
///      request path. This is an audit prototype, not production-ready code.
contract CallbackOnlySpokeRequestManager is ISpokeRequestManager {
    ISpokeRequestManager public immutable downstream;
    address public immutable callbackSource;

    error NotCallbackSource();

    constructor(address callbackSource_, ISpokeRequestManager downstream_) {
        callbackSource = callbackSource_;
        downstream = downstream_;
    }

    function callback(
        PoolId poolId,
        ShareClassId scId,
        AssetId assetId,
        bytes calldata payload
    ) external override {
        if (msg.sender != callbackSource) revert NotCallbackSource();
        downstream.callback(poolId, scId, assetId, payload);
    }
}

contract WindDownContinuationAuditTest is VaultBaseTest {
    function testUnlinkAfterClaimableBlocksClaimUntilRelink() public {
        uint128 shares = 1_000_000;
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(
            asyncVaultFactory
        );
        AsyncVault vault = AsyncVault(vaultAddress);
        deposit(vaultAddress, self, shares);
        vault.requestRedeem(shares, self, self);

        centrifugeChain.isFulfilledRedeemRequest(
            vault.poolId().raw(),
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            shares,
            shares,
            0
        );
        assertEq(vault.claimableRedeemRequest(0, self), shares);

        centrifugeChain.unlinkVault(
            vault.poolId().raw(),
            vault.scId().raw(),
            address(vault)
        );
        // The view still reports a claimable amount, but the state-changing claim
        // path in AsyncRequestManager is guarded by _checkIsLinked.
        assertEq(vault.claimableRedeemRequest(0, self), shares);
        vm.expectRevert(IAsyncRequestManager.VaultNotLinked.selector);
        vault.redeem(shares, self, self);

        centrifugeChain.linkVault(
            vault.poolId().raw(),
            vault.scId().raw(),
            address(vault)
        );
        uint256 assetsBefore = erc20.balanceOf(self);
        vault.redeem(shares, self, self);
        assertEq(erc20.balanceOf(self) - assetsBefore, shares);
    }

    function testRemovingRequestManagerBlocksCallbacksForPendingRequest()
        public
    {
        uint128 shares = 1_000_000;
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(
            asyncVaultFactory
        );
        AsyncVault vault = AsyncVault(vaultAddress);
        deposit(vaultAddress, self, shares);
        vault.requestRedeem(shares, self, self);
        assertEq(vault.pendingRedeemRequest(0, self), shares);

        // Resolve all external view values before expectRevert. Foundry applies
        // expectRevert to the next external call, including argument evaluation
        // calls made after expectRevert has been armed.
        uint64 poolId = vault.poolId().raw();
        bytes16 scId = vault.scId().raw();
        bytes32 investor = bytes32(bytes20(self));

        // Removing the request-manager slot does not merely close admission:
        // SpokeHandler also uses this same slot to route settlement callbacks.
        spokeRegistry.setRequestManager(
            POOL_A,
            ISpokeRequestManager(address(0))
        );
        vm.expectRevert(bytes4(keccak256("InvalidRequestManager()")));
        centrifugeChain.isFulfilledRedeemRequest(
            poolId,
            scId,
            investor,
            assetId,
            shares,
            shares,
            0
        );
        assertEq(vault.pendingRedeemRequest(0, self), shares);
        assertEq(vault.claimableRedeemRequest(0, self), 0);
    }

    function testCallbackOnlyGateBlocksNewRedeemButSettlesExistingRequest()
        public
    {
        uint128 shares = 1_000_000;
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(
            asyncVaultFactory
        );
        AsyncVault vault = AsyncVault(vaultAddress);

        // Two units are acquired. One is committed to an asynchronous redemption;
        // the other remains available to prove that new admission is blocked.
        deposit(vaultAddress, self, uint256(shares) * 2);
        vault.requestRedeem(shares, self, self);
        assertEq(vault.pendingRedeemRequest(0, self), shares);
        assertEq(shareTokenBalance(vault, self), shares);

        // Replace only the Spoke request-manager slot. Keep AsyncRequestManager as
        // the Spoke balance-sheet manager so it can complete the existing claim.
        CallbackOnlySpokeRequestManager gate = new CallbackOnlySpokeRequestManager(
                address(spokeHandler),
                ISpokeRequestManager(address(asyncRequestManager))
            );
        asyncRequestManager.rely(address(gate));
        spokeRegistry.setRequestManager(
            POOL_A,
            ISpokeRequestManager(address(gate))
        );

        // A second redemption attempts to leave AsyncRequestManager via Spoke.request.
        // Spoke rejects it because the caller is no longer the configured request manager.
        vm.expectRevert(IAuth.NotAuthorized.selector);
        vault.requestRedeem(shares, self, self);
        assertEq(vault.pendingRedeemRequest(0, self), shares);
        assertEq(shareTokenBalance(vault, self), shares);

        // The already-accepted redemption still receives Hub callbacks through the
        // callback-only adapter and can be claimed using the retained balance-sheet role.
        centrifugeChain.isFulfilledRedeemRequest(
            vault.poolId().raw(),
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            shares,
            shares,
            0
        );
        assertEq(vault.claimableRedeemRequest(0, self), shares);

        uint256 assetsBefore = erc20.balanceOf(self);
        vault.redeem(shares, self, self);
        assertEq(erc20.balanceOf(self) - assetsBefore, shares);
        assertEq(vault.maxWithdraw(self), 0);
    }

    function testCallbackOnlyGateAlsoBlocksNewCancellationRequests() public {
        uint128 shares = 1_000_000;
        (, address vaultAddress, ) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);
        deposit(vaultAddress, self, shares * 2);
        vault.requestRedeem(shares, self, self);

        CallbackOnlySpokeRequestManager gate = new CallbackOnlySpokeRequestManager(
                address(spokeHandler),
                ISpokeRequestManager(address(asyncRequestManager))
            );
        asyncRequestManager.rely(address(gate));
        spokeRegistry.setRequestManager(
            POOL_A,
            ISpokeRequestManager(address(gate))
        );

        // This limitation is intentional and must be addressed by any complete drain policy:
        // the simple callback-only adapter cannot send a cancellation for an existing request.
        vm.expectRevert(IAuth.NotAuthorized.selector);
        vault.cancelRedeemRequest(0, self);
        assertFalse(vault.pendingCancelRedeemRequest(0, self));
        assertEq(vault.pendingRedeemRequest(0, self), shares);
    }

    function shareTokenBalance(
        AsyncVault vault,
        address account
    ) internal view returns (uint256) {
        return IShareTokenBalance(vault.share()).balanceOf(account);
    }
}

interface IShareTokenBalance {
    function balanceOf(address account) external view returns (uint256);
}
