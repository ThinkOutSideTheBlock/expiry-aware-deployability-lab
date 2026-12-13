# Fixture Limits and Interpretation

## What this fixture establishes

- The pinned Centrifuge v3.3.0 Spoke-side contracts can execute one deterministic asynchronous deposit-to-redeem lifecycle in the repository's Foundry integration harness.
- The local EVM test can observe pending request state, escrowed shares, callback-fulfilled withdrawal capacity, reserved assets, and the final user claim.
- The exact observations can be exported with a source and environment manifest for later mapping to the project's independent event systems.

## What it does not establish

- It does not run a real Hub deployment or a second EVM chain.
- It does not exercise production adapters, quorum, finality, retry, bridge reorgs, or cross-chain message delivery.
- Hub-side batch approval and settlement are represented by `MockCentrifugeChainDirect`, which invokes the real spoke-side callback entrypoint directly.
- It uses one 1:1-price fixture and a fixed amount; it is not a parameter sweep or economic evaluation.
- It does not prove all asynchronous vault deployments or custom request managers behave identically.
- It does not connect a legal receivable maturity or expiry to Centrifuge's vault request lifecycle.

## Next v0.4 checkpoints

1. Spoke-side reference fixture (this checkpoint).
2. Capture and compare callback payloads and request identifiers, including cancellation.
3. Add a Hub-side BatchRequestManager execution fixture or a precisely documented adapter boundary if the local test harness cannot represent a second chain without mocks.
4. Convert observed calls / callbacks into a deterministic adapter trace consumed by the v0.3 event model.
5. Differential tests for state, ordering and failure boundaries.
