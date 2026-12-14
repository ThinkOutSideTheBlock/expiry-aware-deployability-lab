# Reference-to-Model Mapping — Limits

- This is a static audit of the supplied v0.3 model source and the 81 observation contracts from v0.4 checkpoints 1–3.
- It does not execute Centrifuge or rerun Foundry fixtures.
- It does not imply that the receivables simulator is a Centrifuge vault simulator.
- No observed Deposit, Redeem, Cancellation, claimable-balance, share-custody or escrow-accounting fact has a current business-state equivalent.
- Generic `EventEnvelope` fields are not protocol-specific message codecs or state handlers.
- An `idempotency_key` field is metadata; it does not by itself prove duplicate rejection behavior.
- `reconcile_claim` is not a vault-accounting reconciliation routine.
- Asset base units, share base units, fixed-point prices and float receivable amounts are not interchangeable.
- The test catalog validates complete and unique mapping coverage, explicit limitations and absence of unsupported `DIRECT` mappings. It does not validate a behavioral implementation that does not exist.
