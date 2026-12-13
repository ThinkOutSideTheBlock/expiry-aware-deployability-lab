// SPDX-License-Identifier: BUSL-1.1
pragma solidity 0.8.28;

import {AsyncVault, VaultBaseTest as BaseTest, ERC20} from "./VaultBaseTest.sol";
import {D18} from "../../../src/misc/types/D18.sol";
import {IShareToken} from "../../../src/token/interfaces/IShareToken.sol";
import {console2} from "forge-std/console2.sol";

/// @notice Replays Centrifuge v3.3.0 partial deposit and redeem fulfillment callbacks.
/// @dev Uses Centrifuge's VaultBaseTest deployment and MockCentrifugeChainDirect. Callback
///      delivery reaches the real spoke/request-manager callback path, but the Hub and outbound
///      transport are simulated by the upstream test harness. This is not a live two-chain test.
contract V040ReferencePartialFulfillment is BaseTest {
    uint128 internal constant TOTAL_ASSETS = 100_000_000; // 100 units at 6 decimals.
    uint128 internal constant HALF_ASSETS = 50_000_000;
    uint128 internal constant TOTAL_SHARES = 100_000_000; // 100 units in the simple-vault fixture base units.
    uint128 internal constant HALF_SHARES = 50_000_000;

    uint128 internal constant FIRST_DEPOSIT_SHARES = 35_714_285_714_285_714_285;
    uint128 internal constant SECOND_DEPOSIT_SHARES = 41_666_666_666_666_666_666;
    uint128 internal constant TOTAL_DEPOSIT_SHARES =
        FIRST_DEPOSIT_SHARES + SECOND_DEPOSIT_SHARES;

    function testReferencePartialDepositLifecycle() public {
        uint8 shareTokenDecimals = 18;
        uint8 investmentCurrencyDecimals = 6;
        ERC20 asset = _newErc20("Currency", "CR", investmentCurrencyDecimals);

        (uint64 poolId, address vaultAddress, uint128 assetId) = deployVault(
            asyncVaultFactory,
            shareTokenDecimals,
            address(fullRestrictionsHook),
            bytes16(bytes("1")),
            address(asset),
            0
        );

        AsyncVault vault = AsyncVault(vaultAddress);
        IShareToken shareToken = IShareToken(address(vault.share()));
        address poolEscrow = address(spoke.escrow(vault.poolId()));

        centrifugeChain.updatePricePoolPerShare(
            poolId, vault.scId().raw(), 1e18, uint64(block.timestamp)
        );
        centrifugeChain.updateMember(poolId, vault.scId().raw(), self, type(uint64).max);

        asset.approve(vaultAddress, TOTAL_ASSETS);
        asset.mint(self, TOTAL_ASSETS);
        vault.requestDeposit(TOTAL_ASSETS, self, self);

        assertEq(vault.pendingDepositRequest(0, self), TOTAL_ASSETS, "initial deposit pending mismatch");
        assertEq(asset.balanceOf(self), 0, "investor retained deposit assets after request");
        _log("deposit_initial_pending_assets", vault.pendingDepositRequest(0, self));
        _log("deposit_initial_user_asset_balance", asset.balanceOf(self));

        // First 50% fulfillment: 50m assets at 1.4 asset/share.
        centrifugeChain.isFulfilledDepositRequest(
            poolId,
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            HALF_ASSETS,
            FIRST_DEPOSIT_SHARES,
            0
        );

        (,, D18 firstDepositPrice,,,,,,,) = asyncRequestManager.investments(vault, self);
        assertEq(firstDepositPrice.raw(), 1_400_000_000_000_000_000, "first deposit price mismatch");
        assertEq(vault.pendingDepositRequest(0, self), HALF_ASSETS, "first callback pending assets mismatch");
        assertEq(vault.maxMint(self), FIRST_DEPOSIT_SHARES, "first callback maxMint mismatch");
        assertApproxEqAbs(vault.maxDeposit(self), HALF_ASSETS, 2, "first callback maxDeposit mismatch");
        assertApproxEqAbs(
            vault.claimableDepositRequest(0, self), HALF_ASSETS, 2, "first callback claimable assets mismatch"
        );
        assertEq(
            shareToken.balanceOf(poolEscrow),
            FIRST_DEPOSIT_SHARES,
            "first callback escrow share balance mismatch"
        );
        assertEq(shareToken.balanceOf(self), 0, "shares became user-held before deposit claim");

        _log("deposit_first_pending_assets", vault.pendingDepositRequest(0, self));
        _log("deposit_first_max_mint_shares", vault.maxMint(self));
        _log("deposit_first_claimable_assets", vault.claimableDepositRequest(0, self));
        _log("deposit_first_weighted_price", firstDepositPrice.raw());
        _log("deposit_first_escrow_share_balance", shareToken.balanceOf(poolEscrow));
        _log("deposit_first_user_share_balance", shareToken.balanceOf(self));

        // Second 50% fulfillment: 50m assets at 1.2 asset/share.
        centrifugeChain.isFulfilledDepositRequest(
            poolId,
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            HALF_ASSETS,
            SECOND_DEPOSIT_SHARES,
            0
        );

        (,, D18 secondDepositPrice,,,,,,,) = asyncRequestManager.investments(vault, self);
        assertEq(
            secondDepositPrice.raw(),
            1_292_307_679_384_615_384,
            "weighted deposit price mismatch after second callback"
        );
        assertEq(vault.pendingDepositRequest(0, self), 0, "deposit pending assets not cleared");
        assertEq(vault.maxMint(self), TOTAL_DEPOSIT_SHARES, "aggregate deposit maxMint mismatch");
        assertApproxEqAbs(vault.maxDeposit(self), TOTAL_ASSETS, 2, "aggregate deposit maxDeposit mismatch");
        assertApproxEqAbs(
            vault.claimableDepositRequest(0, self), TOTAL_ASSETS, 2, "aggregate deposit claimable assets mismatch"
        );
        assertEq(
            shareToken.balanceOf(poolEscrow),
            TOTAL_DEPOSIT_SHARES,
            "aggregate deposit shares not held in claim escrow"
        );

        _log("deposit_second_pending_assets", vault.pendingDepositRequest(0, self));
        _log("deposit_second_max_mint_shares", vault.maxMint(self));
        _log("deposit_second_claimable_assets", vault.claimableDepositRequest(0, self));
        _log("deposit_second_weighted_price", secondDepositPrice.raw());
        _log("deposit_second_escrow_share_balance", shareToken.balanceOf(poolEscrow));

        // Claim the aggregate shares only after both partial callbacks.
        uint256 claimedAssets = vault.mint(TOTAL_DEPOSIT_SHARES, self);
        assertApproxEqAbs(claimedAssets, TOTAL_ASSETS, 2, "deposit mint claim asset equivalent mismatch");
        assertEq(shareToken.balanceOf(self), TOTAL_DEPOSIT_SHARES, "aggregate deposit shares not claimed");
        assertEq(shareToken.balanceOf(poolEscrow), 0, "deposit claim left shares in escrow");
        assertEq(vault.pendingDepositRequest(0, self), 0, "deposit pending reappeared after claim");
        assertEq(vault.maxMint(self), 0, "deposit maxMint not cleared after claim");
        assertEq(vault.claimableDepositRequest(0, self), 0, "deposit claimable assets not cleared");

        _log("deposit_mint_claimed_assets", claimedAssets);
        _log("deposit_final_user_share_balance", shareToken.balanceOf(self));
        _log("deposit_final_escrow_share_balance", shareToken.balanceOf(poolEscrow));
        _log("deposit_final_pending_assets", vault.pendingDepositRequest(0, self));
        _log("deposit_final_max_mint_shares", vault.maxMint(self));
        _log("deposit_final_claimable_assets", vault.claimableDepositRequest(0, self));
    }

    function testReferencePartialRedeemLifecycle() public {
        (, address vaultAddress, uint128 assetId) = deploySimpleVault(asyncVaultFactory);
        AsyncVault vault = AsyncVault(vaultAddress);
        IShareToken shareToken = IShareToken(address(vault.share()));
        ERC20 asset = ERC20(address(vault.asset()));
        address shareEscrow = address(spoke.escrow(vault.poolId()));
        address assetEscrow = address(escrowFactory.escrow(vault.poolId()));

        centrifugeChain.updatePricePoolPerShare(
            vault.poolId().raw(), vault.scId().raw(), 1e18, uint64(block.timestamp)
        );

        // Match the upstream reference setup: fully invest 100m assets for 100m shares.
        centrifugeChain.updateMember(vault.poolId().raw(), vault.scId().raw(), self, type(uint64).max);
        asset.approve(address(asyncRequestManager), TOTAL_ASSETS);
        asset.mint(self, TOTAL_ASSETS);
        asset.approve(vaultAddress, TOTAL_ASSETS);
        vault.requestDeposit(TOTAL_ASSETS, self, self);
        centrifugeChain.isFulfilledDepositRequest(
            vault.poolId().raw(), vault.scId().raw(), bytes32(bytes20(self)), assetId, TOTAL_ASSETS, TOTAL_SHARES, 0
        );
        vault.mint(TOTAL_SHARES, self);
        assertEq(shareToken.balanceOf(self), TOTAL_SHARES, "redeem fixture investor shares missing");

        vault.requestRedeem(TOTAL_SHARES, self, self);
        assertEq(vault.pendingRedeemRequest(0, self), TOTAL_SHARES, "initial redeem pending mismatch");
        assertEq(shareToken.balanceOf(self), 0, "redeem request did not escrow investor shares");
        assertEq(shareToken.balanceOf(shareEscrow), TOTAL_SHARES, "initial redeem escrow shares mismatch");
        _log("redeem_initial_pending_shares", vault.pendingRedeemRequest(0, self));
        _log("redeem_initial_escrow_share_balance", shareToken.balanceOf(shareEscrow));
        _log("redeem_initial_user_share_balance", shareToken.balanceOf(self));

        // Mirror the upstream test's additional 50m liquidity, but also update the Spoke's
        // escrow holding ledger so the later claim can withdraw 125m against 150m total assets.
        // A raw ERC20 mint changes token.balanceOf(escrow) only; it does not increase Escrow.holding.total.
        asset.mint(assetEscrow, 50_000_000);
        spokeRegistry.updateManager(vault.poolId(), address(this), true);
        spoke.noteDeposit(vault.poolId(), vault.scId(), address(asset), 0, 50_000_000);
        spokeRegistry.updateManager(vault.poolId(), address(this), false);

        uint256 initialAvailableAssets = spoke.availableBalanceOf(
            vault.poolId(), vault.scId(), address(asset), 0
        );
        assertEq(initialAvailableAssets, 150_000_000, "additional liquidity not reflected in escrow ledger");
        assertEq(asset.balanceOf(assetEscrow), 150_000_000, "additional liquidity not present as escrow tokens");
        _log("redeem_initial_available_asset_balance", initialAvailableAssets);

        // First 50% fulfillment: 50m shares produce 75m assets (price 1.5).
        centrifugeChain.isFulfilledRedeemRequest(
            vault.poolId().raw(),
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            75_000_000,
            HALF_SHARES,
            0
        );

        (,,, D18 firstRedeemPrice,,,,,,) = asyncRequestManager.investments(vault, self);
        assertEq(firstRedeemPrice.raw(), 1_500_000_000_000_000_000, "first redeem price mismatch");
        assertEq(vault.pendingRedeemRequest(0, self), HALF_SHARES, "first callback pending shares mismatch");
        assertEq(vault.maxWithdraw(self), 75_000_000, "first callback maxWithdraw mismatch");
        assertEq(vault.maxRedeem(self), HALF_SHARES, "first callback maxRedeem mismatch");
        assertEq(vault.claimableRedeemRequest(0, self), HALF_SHARES, "first callback claimable shares mismatch");
        assertEq(shareToken.balanceOf(shareEscrow), HALF_SHARES, "first callback escrow share balance mismatch");

        _log("redeem_first_pending_shares", vault.pendingRedeemRequest(0, self));
        _log("redeem_first_max_withdraw_assets", vault.maxWithdraw(self));
        _log("redeem_first_max_redeem_shares", vault.maxRedeem(self));
        _log("redeem_first_weighted_price", firstRedeemPrice.raw());
        _log("redeem_first_escrow_share_balance", shareToken.balanceOf(shareEscrow));
        _log("redeem_first_escrow_asset_token_balance", asset.balanceOf(assetEscrow));
        _log(
            "redeem_first_available_asset_balance",
            spoke.availableBalanceOf(vault.poolId(), vault.scId(), address(asset), 0)
        );

        // Second 50% fulfillment: remaining 50m shares produce 50m assets (price 1.0).
        centrifugeChain.isFulfilledRedeemRequest(
            vault.poolId().raw(),
            vault.scId().raw(),
            bytes32(bytes20(self)),
            assetId,
            50_000_000,
            HALF_SHARES,
            0
        );

        (,,, D18 secondRedeemPrice,,,,,,) = asyncRequestManager.investments(vault, self);
        assertEq(secondRedeemPrice.raw(), 1_250_000_000_000_000_000, "weighted redeem price mismatch");
        assertEq(vault.pendingRedeemRequest(0, self), 0, "redeem pending shares not cleared");
        assertEq(vault.maxWithdraw(self), 125_000_000, "aggregate redeem maxWithdraw mismatch");
        assertEq(vault.maxRedeem(self), TOTAL_SHARES, "aggregate redeem maxRedeem mismatch");
        assertEq(vault.claimableRedeemRequest(0, self), TOTAL_SHARES, "aggregate redeem claimable shares mismatch");
        assertEq(shareToken.balanceOf(shareEscrow), 0, "fulfilled redeem shares remain in escrow");

        _log("redeem_second_pending_shares", vault.pendingRedeemRequest(0, self));
        _log("redeem_second_max_withdraw_assets", vault.maxWithdraw(self));
        _log("redeem_second_max_redeem_shares", vault.maxRedeem(self));
        _log("redeem_second_weighted_price", secondRedeemPrice.raw());
        _log("redeem_second_escrow_share_balance", shareToken.balanceOf(shareEscrow));
        _log("redeem_second_escrow_asset_token_balance", asset.balanceOf(assetEscrow));
        _log(
            "redeem_second_available_asset_balance",
            spoke.availableBalanceOf(vault.poolId(), vault.scId(), address(asset), 0)
        );

        // Claim the full accumulated redeem entitlement after both callbacks.
        uint256 redeemedAssets = vault.redeem(TOTAL_SHARES, self, self);
        assertEq(redeemedAssets, 125_000_000, "aggregate redeem claim amount mismatch");
        assertEq(asset.balanceOf(self), 125_000_000, "redeemed assets not transferred to investor");
        assertEq(shareToken.balanceOf(self), 0, "redeemed shares remain with investor");
        assertEq(shareToken.balanceOf(shareEscrow), 0, "redeem claim left shares in escrow");
        assertEq(vault.maxWithdraw(self), 0, "redeem maxWithdraw not cleared after claim");
        assertEq(vault.maxRedeem(self), 0, "redeem maxRedeem not cleared after claim");

        _log("redeem_claimed_assets", redeemedAssets);
        _log("redeem_final_user_asset_balance", asset.balanceOf(self));
        _log("redeem_final_user_share_balance", shareToken.balanceOf(self));
        _log("redeem_final_max_withdraw_assets", vault.maxWithdraw(self));
        _log("redeem_final_max_redeem_shares", vault.maxRedeem(self));
        _log("redeem_final_escrow_share_balance", shareToken.balanceOf(shareEscrow));
        _log("redeem_final_escrow_asset_token_balance", asset.balanceOf(assetEscrow));
        _log(
            "redeem_final_available_asset_balance",
            spoke.availableBalanceOf(vault.poolId(), vault.scId(), address(asset), 0)
        );
    }

    function _log(string memory key, uint256 value) internal pure {
        console2.log(string.concat("REFOBS|", key, "|"), value);
    }
}
