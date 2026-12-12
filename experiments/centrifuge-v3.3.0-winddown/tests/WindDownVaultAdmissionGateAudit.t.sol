// SPDX-License-Identifier: BUSL-1.1
pragma solidity 0.8.28;

import {AsyncVault, VaultBaseTest} from "./VaultBaseTest.sol";
import {
    IDepositManager,
    IRedeemManager,
    IAsyncDepositManager,
    IAsyncRedeemManager,
    IAsyncRequestManager
} from "../../../src/vaults/interfaces/IVaultManagers.sol";

/// @dev Per-vault admission gate for an existing AsyncRequestManager.
///      It blocks only new deposit/redeem requests, while forwarding cancellation,
///      settlement claims, and read methods to the original manager.
///      This is an audit prototype, not production-ready code.
contract VaultScopedAdmissionGate {
    address public immutable vault;
    IAsyncRequestManager public immutable downstream;

    error OnlyVault();
    error VaultArgumentMismatch();
    error AdmissionClosed();
    error UnsupportedSelector(bytes4 selector);
    error UnexpectedValue();

    constructor(address vault_, IAsyncRequestManager downstream_) {
        require(vault_ != address(0), "zero vault");
        require(address(downstream_) != address(0), "zero manager");
        vault = vault_;
        downstream = downstream_;
    }

    receive() external payable {
        revert UnexpectedValue();
    }

    fallback() external payable {
        if (msg.sender != vault) revert OnlyVault();
        if (msg.value != 0) revert UnexpectedValue();
        if (msg.data.length < 36) revert VaultArgumentMismatch();

        address suppliedVault;
        assembly {
            suppliedVault := and(
                calldataload(4),
                0xffffffffffffffffffffffffffffffffffffffff
            )
        }
        if (suppliedVault != vault) revert VaultArgumentMismatch();

        bytes4 selector = msg.sig;
        if (
            selector == IAsyncDepositManager.requestDeposit.selector
                || selector == IAsyncRedeemManager.requestRedeem.selector
        ) revert AdmissionClosed();

        if (!_isForwardable(selector)) revert UnsupportedSelector(selector);

        (bool success, bytes memory returndata) = address(downstream).call(msg.data);
        assembly {
            switch success
            case 0 { revert(add(returndata, 0x20), mload(returndata)) }
            default { return(add(returndata, 0x20), mload(returndata)) }
        }
    }

    function _isForwardable(bytes4 selector) internal pure returns (bool) {
        return selector == IDepositManager.deposit.selector
            || selector == IDepositManager.mint.selector
            || selector == IDepositManager.maxDeposit.selector
            || selector == IDepositManager.maxMint.selector
            || selector == IAsyncDepositManager.cancelDepositRequest.selector
            || selector == IAsyncDepositManager.claimCancelDepositRequest.selector
            || selector == IAsyncDepositManager.pendingDepositRequest.selector
            || selector == IAsyncDepositManager.pendingCancelDepositRequest.selector
            || selector == IAsyncDepositManager.claimableCancelDepositRequest.selector
            || selector == IRedeemManager.redeem.selector
            || selector == IRedeemManager.withdraw.selector
            || selector == IRedeemManager.maxRedeem.selector
            || selector == IRedeemManager.maxWithdraw.selector
            || selector == IAsyncRedeemManager.cancelRedeemRequest.selector
            || selector == IAsyncRedeemManager.claimCancelRedeemRequest.selector
            || selector == IAsyncRedeemManager.pendingRedeemRequest.selector
            || selector == IAsyncRedeemManager.pendingCancelRedeemRequest.selector
            || selector == IAsyncRedeemManager.claimableCancelRedeemRequest.selector;
    }
}

contract WindDownVaultAdmissionGateAuditTest is VaultBaseTest {
    function _installGate(AsyncVault vault) internal returns (VaultScopedAdmissionGate gate) {
        gate = new VaultScopedAdmissionGate(address(vault), IAsyncRequestManager(address(asyncRequestManager)));

        // The forwarding gate must be an authorized caller of the original manager.
        asyncRequestManager.rely(address(gate));

        // Root is a ward on the vault and can change its async request/claim manager.
        vm.prank(address(root));
        vault.file(bytes32("asyncRedeemManager"), address(gate));
    }

    function testVaultGateBlocksNewDepositAndRedeemAdmissions() public {
        uint128 amount = 1_000_000;
        (, address vaultAddress,) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);

        // Establish a share balance so both admission paths can be attempted.
        deposit(vaultAddress, self, amount);
        erc20.mint(self, amount);
        erc20.approve(vaultAddress, amount);

        VaultScopedAdmissionGate gate = _installGate(vault);
        assertEq(address(vault.asyncRedeemManager()), address(gate));

        uint256 assetBalanceBefore = erc20.balanceOf(self);
        vm.expectRevert(VaultScopedAdmissionGate.AdmissionClosed.selector);
        vault.requestDeposit(amount, self, self);
        assertEq(erc20.balanceOf(self), assetBalanceBefore);
        assertEq(vault.pendingDepositRequest(0, self), 0);

        vm.expectRevert(VaultScopedAdmissionGate.AdmissionClosed.selector);
        vault.requestRedeem(amount, self, self);
        assertEq(shareTokenBalance(vault, self), amount);
        assertEq(vault.pendingRedeemRequest(0, self), 0);
    }

    function testGateForwardsExistingRedeemCancellationAndClaim() public {
        uint128 shares = 1_000_000;
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);
        deposit(vaultAddress, self, shares);
        vault.requestRedeem(shares, self, self);
        assertEq(vault.pendingRedeemRequest(0, self), shares);

        _installGate(vault);

        // Cancellation is a valid operation on an already-pending request.
        vault.cancelRedeemRequest(0, self);
        assertTrue(vault.pendingCancelRedeemRequest(0, self));

        uint64 poolId = vault.poolId().raw();
        bytes16 scId = vault.scId().raw();
        bytes32 investor = bytes32(bytes20(self));
        centrifugeChain.isFulfilledRedeemRequest(poolId, scId, investor, assetId, 0, 0, shares);

        assertEq(vault.pendingRedeemRequest(0, self), 0);
        assertFalse(vault.pendingCancelRedeemRequest(0, self));
        assertEq(vault.claimableCancelRedeemRequest(0, self), shares);

        uint256 sharesBefore = shareTokenBalance(vault, self);
        uint256 returnedShares = vault.claimCancelRedeemRequest(0, self, self);
        assertEq(returnedShares, shares);
        assertEq(shareTokenBalance(vault, self), sharesBefore + shares);
    }

    function testGateForwardsExistingDepositCancellationAndClaim() public {
        uint128 assets = 1_000_000;
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);

        erc20.mint(self, assets);

centrifugeChain.updateMember(
    vault.poolId().raw(),
    vault.scId().raw(),
    self,
    type(uint64).max
);

erc20.approve(vaultAddress, assets);
vault.requestDeposit(assets, self, self);
        assertEq(vault.pendingDepositRequest(0, self), assets);

        _installGate(vault);

        vault.cancelDepositRequest(0, self);
        assertTrue(vault.pendingCancelDepositRequest(0, self));

        uint64 poolId = vault.poolId().raw();
        bytes16 scId = vault.scId().raw();
        bytes32 investor = bytes32(bytes20(self));
        centrifugeChain.isFulfilledDepositRequest(poolId, scId, investor, assetId, 0, 0, assets);

        assertEq(vault.pendingDepositRequest(0, self), 0);
        assertFalse(vault.pendingCancelDepositRequest(0, self));
        assertEq(vault.claimableCancelDepositRequest(0, self), assets);

        uint256 assetsBefore = erc20.balanceOf(self);
        uint256 returnedAssets = vault.claimCancelDepositRequest(0, self, self);
        assertEq(returnedAssets, assets);
        assertEq(erc20.balanceOf(self), assetsBefore + assets);
    }

    function shareTokenBalance(AsyncVault vault, address account) internal view returns (uint256) {
        return IShareTokenBalance(vault.share()).balanceOf(account);
    }
}

interface IShareTokenBalance {
    function balanceOf(address account) external view returns (uint256);
}
