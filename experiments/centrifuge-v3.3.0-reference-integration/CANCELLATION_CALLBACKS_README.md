# Cancellation & Callback Reference Fixture

This fixture complements the first v0.4.0 redeem lifecycle fixture by covering both asynchronous cancellation paths supported by the pinned Centrifuge v3.3.0 vault implementation:

- Deposit cancellation: outbound cancel request, cancellation callback, refund becoming claimable, and refund claim.
- Redeem cancellation: outbound cancel request, cancellation callback, returned shares becoming claimable, and share claim.

Both tests decode and validate the outbound cancellation payload from the upstream `MockAdapter` test harness. The callback is delivered through `MockCentrifugeChainDirect`, which invokes the real `SpokeHandler.requestCallback` entrypoint and the deployed `AsyncRequestManager` callback implementation.

Run using `bash run_v040_cancellation_callbacks_checks.txt` from the project root. The runner pins the upstream commit, temporarily injects the fixture, executes two Foundry tests, removes the temporary fixture, and writes a separate artifact set under `outputs/v0.4.0-reference-integration/cancellation/`.

See `docs/V0.4.0_CANCELLATION_CALLBACKS_DESIGN.md` and `CANCELLATION_CALLBACKS_LIMITS.md` for the exact scope and limitations.
