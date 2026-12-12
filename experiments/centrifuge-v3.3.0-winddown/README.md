# Centrifuge v3.3.0 Wind-down Audit

A source-pinned Foundry integration experiment on asynchronous vault wind-down behaviour in Centrifuge protocol v3.3.0.

This is an independent research experiment. It is not an official Centrifuge artefact, a production implementation, or a security audit.

## Research question

Can new asynchronous vault requests be stopped while preserving the ability to process, cancel, settle, and claim obligations accepted earlier?

## Source pin

- Tag: v3.3.0
- Commit: `051718ed55e3db59ed713596441e1dc837b8d461`
- Solidity: 0.8.28
- Foundry observed: 1.8.1

## Experiments

### Pool-level request-manager replacement

The first prototype replaces the pool's request-manager pointer with a callback-only adapter.

It demonstrates:
- Removing the request-manager pointer prevents callbacks from reaching the original manager.
- A callback-only adapter can preserve callback settlement and claims for an existing redemption while blocking a new redemption.
- The minimal adapter also blocks new cancellation requests.
- Unlinking a vault after a request becomes claimable prevents its claim until the vault is linked again.

### Vault-scoped admission gate

The second prototype uses the vault's `asyncRedeemManager` setting and forwards an allowlisted set of calls to the original manager.

It demonstrates:
- New `requestDeposit` and `requestRedeem` calls are rejected.
- An already-pending redemption can be cancelled and its shares claimed.
- An already-pending deposit can be cancelled and its assets claimed.
- The pool-level Spoke request-manager pointer is not replaced.

## Reproduction

The runner expects a local checkout at:

`$HOME/centrifuge-v3.3.0-admission-gate-audit`

From the repository root:

```bash
./experiments/centrifuge-v3.3.0-winddown/run_audit.sh
```

The runner builds the required IR artifact, installs the two test files into the upstream test tree, runs the upstream tests, and then runs both custom suites.

## Files

- `DESIGN_NOTE.md` — architecture, hypotheses and limitations
- `TEST_RESULTS.md` — recorded execution results
- `tests/` — custom Foundry integration tests
- `prior_art/` — source register and prior-art assessment
- `run_audit.sh` — reproducible runner

## Scope limitations

The tests use Centrifuge's integration test harness and mock/direct cross-chain message handling. They do not demonstrate live-chain finality, production governance procedures, real cross-chain timing, or safety under every possible asynchronous interleaving.

The prototypes are not production-ready. No protocol vulnerability or research novelty claim is made.
