# Test Results

Recorded: 2026-12-12

## Pinned source and toolchain

- Upstream repository: `centrifuge/protocol`
- Release tag: `v3.3.0`
- Exact source commit: `051718ed55e3db59ed713596441e1dc837b8d461`
- Solidity compiler: `0.8.28`
- Foundry: `1.8.1`
- Required IR-profile build: successful

## Reproduction outcome

The unified `run_audit.sh` runner completed all five stages successfully.

| Suite | Test functions | Outcome |
|---|---:|---|
| Upstream `Redeem.t.sol::testRedeem` | 1 | PASS; 100 fuzz runs |
| Upstream `HookClaimLifecycle.t.sol` | 5 | 5 PASS |
| Custom `WindDownContinuationAudit.t.sol` | 4 | 4 PASS |
| Custom `WindDownVaultAdmissionGateAudit.t.sol` | 3 | 3 PASS |
| **Total** | **13** | **13 PASS** |

The upstream redemption suite contains one fuzz test function configured for 100 runs; it is not 100 separate test functions.

## Custom test cases

### Pool-level request-manager experiment

- `testUnlinkAfterClaimableBlocksClaimUntilRelink`
- `testRemovingRequestManagerBlocksCallbacksForPendingRequest`
- `testCallbackOnlyGateBlocksNewRedeemButSettlesExistingRequest`
- `testCallbackOnlyGateAlsoBlocksNewCancellationRequests`

### Vault-scoped admission-gate experiment

- `testVaultGateBlocksNewDepositAndRedeemAdmissions`
- `testGateForwardsExistingRedeemCancellationAndClaim`
- `testGateForwardsExistingDepositCancellationAndClaim`

## Interpretation

The pool-level experiment shows that the configured Spoke request-manager pointer is involved in both outbound request authorization and callback routing. Removing that pointer interrupts callbacks for a pending request. Replacing it with the minimal callback-only adapter allows the tested existing redemption to receive callbacks and be claimed while blocking a new redemption request, but the same minimal adapter also blocks cancellation requests.

The vault-scoped prototype changes the Vault's `asyncRedeemManager` to an allowlisting forwarding gate. In the tested paths, it rejects new asynchronous Deposit and Redeem admissions while preserving cancellation and claim for already-pending Deposit and Redeem requests. The Spoke request-manager pointer remains unchanged in this second experiment.

These findings apply only to the tested code paths in the pinned integration harness. They do not establish production safety, complete ERC-7540 compatibility, or universal behaviour across Centrifuge deployments.

## Environment notes

- The optional `certora` submodule was not initialized in the checkout. It was not required by these Foundry test suites.
- The IR build emitted upstream lint warnings in `src-ir/OnchainPM.sol` relating to an ETH transfer/reentrancy warning, a user-controlled ETH destination, and `abi.encodePacked` collision analysis. The IR build and test suites nevertheless completed successfully. These are recorded as upstream tool warnings, not findings produced by this experiment.

## Limitations

The tests use the repository's integration-test infrastructure, including mock/direct message handling. They do not exercise live cross-chain delivery, real finality, governance execution delays, arbitrary message reordering, all manager/policy configurations, concurrent multi-vault activity, or every possible pending/claimable state. The prototypes are not production-ready contracts and this experiment is not a security audit.
