# Wind-down Admission and Continuation — Design Note

Recorded: 2026-12-12

## Research question

Can an asynchronous tokenized-vault workflow stop accepting new requests while preserving a safe and usable path for obligations accepted before the shutdown boundary?

This is a protocol-grounded engineering question. It is not, by itself, a claim of research novelty. Generic admission control and graceful draining are established ideas; this experiment examines how those concerns interact with the specific permission and callback structure of Centrifuge v3.3.0.

## Source boundary

All custom Foundry tests were run against `centrifuge/protocol` release `v3.3.0`, pinned to commit:

`051718ed55e3db59ed713596441e1dc837b8d461`

Compiler and toolchain observed during the run: Solidity `0.8.28`, Foundry `1.8.1`.

The tests are integration tests against the upstream test harness. The test harness simulates parts of the cross-chain workflow; it is not a live deployment.

## Experiment A — pool-level request-manager replacement

### Mechanism tested

The first prototype replaces the per-pool Spoke `requestManager` pointer with a small callback-only adapter. The original `AsyncRequestManager` retains its Spoke balance-sheet Manager role and is authorized by the adapter for callback forwarding.

### Observed outcomes

- Removing the request-manager pointer prevents the tested pending-request callback from reaching the original manager.
- Replacing the pointer with the callback-only adapter permits the tested existing redemption to receive callbacks and complete its claim.
- The same adapter blocks a new redemption request.
- The minimal adapter also blocks a new cancellation request.
- Unlinking a Vault after a request becomes claimable prevents the tested claim until the Vault is linked again.

### Interpretation

The pool-level pointer is not merely an outbound admission switch: it is also used by the tested callback routing path. A callback-only replacement preserves one continuation path, but the minimal interface is insufficient for a full drain because it does not forward cancellation.

## Experiment B — Vault-scoped admission gate

### Mechanism tested

The second prototype installs a forwarding gate through the Vault's `asyncRedeemManager` setting. The gate checks that calls originate from the configured Vault and that the Vault argument matches. It rejects `requestDeposit` and `requestRedeem`, and forwards a defined allowlist of other selectors to the original `AsyncRequestManager`.

The Spoke-level `requestManager` pointer is not replaced in this experiment.

### Observed outcomes

- New asynchronous Deposit requests are rejected by the gate.
- New asynchronous Redeem requests are rejected by the gate.
- An already-pending Deposit request can be cancelled and its cancellation claim can return the tested assets.
- An already-pending Redeem request can be cancelled and its cancellation claim can return the tested shares.

### Interpretation

Within the exercised paths, the Vault-scoped design separates admission control from the pool-level callback route and preserves cancellation/claim for the tested pre-existing requests. This is a more suitable candidate for further examination than the minimal pool-level callback-only adapter.

It is still only a prototype. Its selector allowlist is explicit and limited; it must not be treated as a complete replacement manager or production policy without a broader interface and security review.

## Cross-cutting constraints and unresolved questions

1. **Vault linkage:** the earlier test shows that unlinking after a request becomes claimable blocks its claim in the tested path. A shutdown procedure cannot assume that unlinking is harmless before all claims are complete.
2. **Cancellation semantics:** the pool-level callback-only adapter does not preserve cancellation. The Vault-scoped prototype forwards cancellation through a defined allowlist, but broader request states and edge cases remain untested.
3. **Privilege scope:** the original manager retains its Spoke balance-sheet Manager role in the pool-level experiment. The experiments do not yet establish a least-privilege policy for every claim/settlement operation.
4. **Manager replacement authority:** the Vault-scoped test uses the test harness's Root authority to change `asyncRedeemManager`. Production governance, operational delays, and authorization policy were not evaluated.
5. **Cross-chain ordering:** real delivery delays, out-of-order messages, retries, and the timing of governance/configuration updates were not simulated comprehensively.
6. **Multi-vault effects:** the pool-level request-manager pointer applies at pool scope. The Vault-scoped experiment is narrower, but interactions among multiple Vaults sharing pool/share-class state require additional evaluation.
7. **Lifecycle completeness:** only selected deposit, redemption, cancellation, callback, and claim paths were exercised. This is not an exhaustive test of all manager functions or all ERC-7540 states.

## Test evidence

The unified runner completed 13 test functions successfully across four suites: one upstream redemption fuzz-test function with 100 runs, five upstream hook/claim tests, four pool-level custom tests, and three Vault-scoped custom tests. Individual test names and environment notes are in `TEST_RESULTS.md`.

## Go / no-go decision

**GO:** publish this as a reproducible, source-pinned protocol case study and engineering experiment, with the limitations above.

**NO-GO:** describe either prototype as production-ready, a protocol vulnerability, a complete shutdown mechanism, a general result for all tokenized funds, or a novel mechanism.

Further work on this case study should continue only when it contributes directly to the main Expiry-Aware Deployability roadmap. It should not displace the primary v0.2.0 work on scenario and benchmark specification.
