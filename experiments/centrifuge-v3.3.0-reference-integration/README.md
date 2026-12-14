# Centrifuge v3.3.0 Reference Integration Fixture

This experiment is the first v0.4.0 reference-execution checkpoint for the **Expiry-Aware Deployability Lab**.

It executes one deterministic asynchronous vault lifecycle against the actual Centrifuge v3.3.0 Spoke-side contracts: deposit request and claim, redeem request, callback fulfillment, and asset withdrawal claim. It records machine-readable observations from the EVM test as `REFOBS` console lines and converts them into a JSON/CSV evidence bundle for later adapter work.

## Pinned reference

- Repository: `https://github.com/centrifuge/protocol`
- Release: `v3.3.0`
- Required commit: `051718ed55e3db59ed713596441e1dc837b8d461`
- Solidity: `0.8.28`
- Local Foundry checkout expected by default: `~/centrifuge-v3.3.0-admission-gate-audit`

The runner checks the checkout's exact `HEAD`; it does not fetch, pull, checkout, reset, or modify Git history.

## What the fixture exercises

1. `AsyncVault.requestDeposit` and the existing `VaultBaseTest.deposit` helper.
2. `AsyncRequestManager.requestDeposit`, request forwarding, Spoke accounting reservation, callback fulfillment, and deposit claim.
3. `BaseAsyncRedeemVault.requestRedeem` and `AsyncRequestManager.requestRedeem`.
4. `AsyncRequestManager.callback` receiving the encoded redemption callbacks through `SpokeHandler.requestCallback`.
5. `fulfillRedeemRequest` state transition, reserved asset availability, and final `AsyncVault.withdraw` claim.

## Important test boundary

This is a **local spoke-side EVM integration fixture**, not a two-chain fork and not a full production bridge test. Centrifuge's `VaultBaseTest` deploys the real spoke-side contracts and routes outbound requests through mock adapters. Its `MockCentrifugeChainDirect` helper simulates the remote side by delivering hub-originated callback messages directly to `SpokeHandler`. The fixture therefore validates the real vault / request-manager / Spoke / SpokeHandler callback path and the observable state transitions, but it does not validate live adapters, bridge finality, a real Hub deployment, or production chain behavior.

## Run

From the project repository root:

```bash
bash run_v040_reference_fixture_checks.txt
```

The runner temporarily copies `fixtures/V040ReferenceAsyncRedeemLifecycle.t.sol` into the pinned Centrifuge checkout, runs the deterministic Foundry test, then removes the temporary file even if Forge fails. It writes its evidence to:

`outputs/v0.4.0-reference-integration/`

The runner refuses to overwrite an existing temporary Solidity test and refuses to run against a different Centrifuge commit.

## Expected observation contract

The fixture emits these `REFOBS` values:

- Deposit claim: issued share balance and remaining pending deposit assets.
- Redeem request: pending shares, pool-escrow shares, and pre-fulfillment max withdrawal.
- Redeem fulfillment: remaining pending shares, max withdrawal, max redeem, remaining escrow shares, and reserved asset balance.
- Withdrawal claim: investor asset balance and remaining max-withdraw / max-redeem / share balances.

For the current deterministic fixture amount and 1:1 price, the expected transitions are 100,000,000 units in the relevant asset/share fields, then zero for the pending / remaining fields after each completed phase. These are fixture values, not a statement about live pool prices or deployed vaults.

## Relationship to the earlier wind-down experiment

The earlier Centrifuge wind-down study remains a separate case study. This fixture does not implement an admission gate and does not claim that an ERC-7540 vault's expiry is legally equivalent to a receivable's maturity. It provides a real-protocol reference trace for the request / fulfill / claim mechanics that the v0.3 event simulator will later adapt.
