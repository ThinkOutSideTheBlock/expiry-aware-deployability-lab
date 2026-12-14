# Source Pin and Audited Surface

## Immutable reference

- Repository: `centrifuge/protocol`
- Release tag: `v3.3.0`
- Commit: `051718ed55e3db59ed713596441e1dc837b8d461`
- Compiler declared by `foundry.toml`: Solidity `0.8.28`

## Relevant source files at the pinned commit

| File | Relevant surface | Role in this fixture |
|---|---|---|
| `src/vaults/AsyncVault.sol` | `requestDeposit`, `deposit`, `mint`, `maxDeposit`, `maxMint` | ERC-7540 deposit request and claim interface |
| `src/vaults/BaseVaults.sol` | `BaseAsyncRedeemVault.asyncRedeemManager`, `requestRedeem`, `withdraw`, `redeem`, `maxWithdraw`, `maxRedeem` | ERC-7540 redeem request and claim interface; manager pointer is vault-scoped |
| `src/vaults/AsyncRequestManager.sol` | `requestDeposit`, `requestRedeem`, `_sendRequest`, `callback`, `fulfillDepositRequest`, `fulfillRedeemRequest`, `_processRedeem` | Pending state, outbound request, callback decoding, fulfillment and claim accounting |
| `src/core/spoke/Spoke.sol` | `request`, `noteDeposit`, `reserve`, `withdrawReserved`, `transferSharesFrom`, `revoke`, `withdrawShares` | Spoke-side message and balance-sheet actions |
| `src/core/spoke/SpokeHandler.sol` | `requestCallback` | Inbound callback entrypoint exercised by the test helper |
| `src/core/spoke/SpokeRegistry.sol` | `requestManager`, `isLinked`, vault details | Pool request-manager and vault linkage state |
| `src/vaults/libraries/RequestCallbackMessageLib.sol` | `RequestCallbackType` and callback encoders/decoders | Callback message schema |
| `test/integration/vaults/VaultBaseTest.sol` | `VaultBaseTest`, `MockCentrifugeChainDirect`, `deposit`, `isFulfilledRedeemRequest` | Pinned upstream integration test harness |

## Function-level observations established from the pinned source

### Deposit request

`AsyncVault.requestDeposit` checks owner/operator authority and the owner's asset balance, calls the configured async manager, transfers the assets into `baseManager.globalEscrow()`, and emits `DepositRequest`. In `AsyncRequestManager.requestDeposit`, the vault must be linked, the amount non-zero, the transfer restriction must pass, and a cancellation must not already be pending. It increments the local pending deposit amount, calls `_sendRequest`, then invokes `Spoke.noteDeposit` and `Spoke.reserve`.

### Redeem request

`BaseAsyncRedeemVault.requestRedeem` checks share balance, derives the request sender for operator calls, invokes `asyncRedeemManager.requestRedeem`, and emits `RedeemRequest`. `AsyncRequestManager.requestRedeem` checks vault linkage, non-zero shares, transfer restrictions, and the cancellation flag; increments pending redeem shares; sends the request; and moves shares to the pool escrow through `Spoke.transferSharesFrom`.

### Callback and fulfillment

`AsyncRequestManager.callback` is auth-protected and decodes callback kinds including `ApprovedDeposits`, `IssuedShares`, `RevokedShares`, `FulfilledDepositRequest`, and `FulfilledRedeemRequest`. For redeem fulfillment, `fulfillRedeemRequest` updates the stored redeem price, `maxWithdraw`, and pending request amount, clears the cancellation flag when no pending amount remains, and emits the vault's redeem-claimable notification. The preceding `revokedShares` path reserves assets and revokes the fulfilled shares.

### Withdrawal claim

`AsyncVault.withdraw` delegates to `AsyncRequestManager.withdraw`. `_processRedeem` checks claimability and transfer restrictions, decrements `maxWithdraw`, and calls `Spoke.withdrawReserved` to send reserved assets to the receiver.

## Scope discipline

These facts describe the pinned source and its local test harness. They do not establish behavior for other Centrifuge releases, VDK vaults, arbitrary request managers, live adapter configurations, or legal assignment / maturity of an underlying receivable.

## Pinned source links

All links below address the immutable v3.3.0 commit, not a moving branch:

- [`AsyncVault.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/src/vaults/AsyncVault.sol)
- [`BaseVaults.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/src/vaults/BaseVaults.sol)
- [`AsyncRequestManager.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/src/vaults/AsyncRequestManager.sol)
- [`Spoke.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/src/core/spoke/Spoke.sol)
- [`SpokeHandler.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/src/core/spoke/SpokeHandler.sol)
- [`SpokeRegistry.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/src/core/spoke/SpokeRegistry.sol)
- [`RequestCallbackMessageLib.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/src/vaults/libraries/RequestCallbackMessageLib.sol)
- [`VaultBaseTest.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/test/integration/vaults/VaultBaseTest.sol)
- [`Redeem.t.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/test/integration/vaults/Redeem.t.sol)
- [`HookClaimLifecycle.t.sol`](https://github.com/centrifuge/protocol/blob/051718ed55e3db59ed713596441e1dc837b8d461/test/integration/spoke/HookClaimLifecycle.t.sol)

The runner additionally checks the byte-level source files listed in `SOURCE_PATHS` have no local modifications before running. It records hashes of those files and of the temporary fixture. Local checkout paths are intentionally excluded from the manifest.
