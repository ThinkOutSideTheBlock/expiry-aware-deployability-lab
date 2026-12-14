# Partial Fulfillment Reference Fixture

This experiment reproduces the pinned Centrifuge v3.3.0 partial deposit and partial redeem execution tests with additional intermediate-state observations.

## Run

From the project root:

```bash
python scripts/run_v040_partial_fulfillment.py --overwrite
python scripts/validate_v040_partial_fulfillment.py
```

The runner expects the separate Centrifuge checkout at `~/centrifuge-v3.3.0-admission-gate-audit`, unless `CENTRIFUGE_REPO_DIR` or `--reference-repo` points elsewhere. The checkout must remain at commit `051718ed55e3db59ed713596441e1dc837b8d461` and the fingerprinted upstream files must be unmodified.

## Tests

- `testReferencePartialDepositLifecycle`
- `testReferencePartialRedeemLifecycle`

The fixture is injected into the reference checkout only for the duration of the Foundry run and is removed afterwards. The Redeem test adds 50m of controlled liquidity to both the escrow token balance and holding ledger via `Spoke.noteDeposit`; this is required for the additional aggregate claim check and is not a production yield model.
