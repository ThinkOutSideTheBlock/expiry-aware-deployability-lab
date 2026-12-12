# Centrifuge v3.3 — Permission-Surface Audit

Audit date: 2026-11-21
Source commit: `72a8acfdbb2510da72aba6045c054f6b9a8afe7e`
Commit message: `sync: v3.3 from protocol-internal live-v3.3 (d51bbf2)`
Audit status: source inspection; not a deployment audit or security review.

## 1. Scope and version pin

This audit inspects public Solidity source at the pinned commit, not an arbitrary
moving `main` branch and not a deployed bytecode reconstruction.

Primary source files:

| File | Blob SHA | Why inspected |
|---|---|---|
| `src/core/spoke/Spoke.sol` | `2e8702ce2e32b708b60518b367182290505e6571` | Guarded balance-sheet actions and role enforcement |
| `src/core/spoke/SpokeRegistry.sol` | `b68eaab0abcc795883e4631110d78897cdcffb10` | Spoke roles, request-manager slot, policy and authorizations, vault link state |
| `src/core/spoke/Escrow.sol` | `7e3b2870b38e3f0eb0b8aa6de83410d5d8293848` | Asset accounting, reserves and actual escrow transfers |
| `src/vaults/AsyncRequestManager.sol` | `ec246fcfecebe24215909d9c67e998f6369ba22a` | Asynchronous requests, callbacks, claim and refund paths |
| `src/vaults/BaseVaults.sol` | `4dd9a3dda413b9ae7b44546fdf2cecece332b6fa` | Public ERC-7540 / ERC-7887 vault entry points |
| `src/core/spoke/SpokeHandler.sol` | `35ffe826e564659b0b9713efa88ab1fb7c7e4985` | Hub-delivered manager, policy, request-manager and vault updates |
| `src/vaults/BatchRequestManager.sol` | `8779c9feec7c2823df031afd10e798b05b1c0a89` | Hub-side request fulfillment and callbacks |
| `test/integration/spoke/HookClaimLifecycle.t.sol` | `a68fcf39421044b378d22efe7926e2754e150697` | Membership-expiry claims and cancellation refunds |

The `v3.3.0` release tag points to `051718ed55e3db59ed713596441e1dc837b8d461`,
not to the inspected `72a8acf...` commit. The latter is the newer public sync of
`live-v3.3`; do not describe it as the tag's exact source snapshot.

## 2. Authority model: role checks happen before policy checks

`Spoke` applies `enforced(poolId)` to guarded balance-sheet methods. Its
`_enforce` function first requires `spokeRegistry.manager(poolId, msgSender())`
to be true, then calls the pool's installed policy (if any) with the complete
call data.

Consequences:

1. A policy does not itself grant the caller the Spoke Manager role.
2. A custom continuation executor would still need to be registered as a
   manager before it could call guarded Spoke operations.
3. The policy can further restrict what that manager may do, but it operates
   after the manager-membership check.
4. Without a policy, the manager role is a broad operational permission set.

Relevant source:

- `Spoke.sol`, `enforced` and `_enforce` (around lines 61–65 and 412–418):
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/Spoke.sol
- `SpokeRegistry.sol`, `updateManager`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/SpokeRegistry.sol

## 3. Spoke Manager capability surface

In the inspected v3.3 source, guarded methods include the following operational
families. This list is scoped to the source functions inspected and is not a
complete ABI inventory.

| Operation | Source method | Operational effect |
|---|---|---|
| Deposit assets | `Spoke.deposit` | Deposits assets into the pool/share-class escrow and queues accounting deltas |
| Record deposit | `Spoke.noteDeposit` | Credits assets already in escrow and queues accounting deltas |
| Withdraw unreserved assets | `Spoke.withdraw` | Reduces escrow accounting, queues the decrease and transfers assets to a caller-selected receiver |
| Withdraw reserved assets | `Spoke.withdrawReserved` | Unreserves, decreases escrow accounting and transfers the assets to a caller-selected receiver |
| Reserve / unreserve | `Spoke.reserve`, `Spoke.unreserve` | Changes reserve buckets and hub-accounted holding deltas |
| Issue / revoke shares | `Spoke.issue`, `Spoke.revoke` | Mints or burns share tokens through the registrar |
| Withdraw escrowed shares | `Spoke.withdrawShares` | Transfers shares from pool escrow to a receiver |
| Submit accounting queues | `Spoke.submitQueuedAssets`, `Spoke.submitQueuedShares` | Flushes queued balance-sheet deltas to the Hub |

`Spoke.withdraw` is not intrinsically scoped to a particular request ID. It can
withdraw any amount that is available outside the reserved balance, subject to
the pool/share-class/asset holdings and installed policy.

`Spoke.withdrawReserved` is especially relevant. It receives `reserver` and
`reason` as parameters, calls `Escrow.unreserve` for that bucket, then performs
an escrow withdrawal and token transfer. `ISpoke` documents these reserve
identifiers as accounting keys, not authenticated identities. The actual
`Escrow.unreserve` check is whether the selected bucket has at least the
requested amount; it does not establish that the caller is the original
business obligation's owner.

This does not mean a random address can withdraw: the Spoke Manager guard and
any installed policy still apply. It does mean that a Spoke Manager is a
high-impact custody/balance-sheet actor rather than a claim-only actor.

Relevant source:

- `Spoke.sol` (asset and share operations):
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/Spoke.sol
- `Escrow.sol` (withdraw, reserve, unreserve and auth transfer):
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/Escrow.sol
- `ISpoke.sol` (reserve/reason parameter semantics):
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/interfaces/ISpoke.sol
- `IEscrow.sol` (available balance and reserve accounting comments):
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/interfaces/IEscrow.sol

## 4. Request Manager is a separate slot, but not necessarily a separate contract

`Spoke.request` checks that `msg.sender` equals the pool's registered
`spokeRegistry.requestManager(poolId)`. This address is the outbound request
conduit. It is distinct from the `manager[poolId][who]` boolean used by the
Spoke's balance-sheet guard.

The protocol documentation describes the Request Manager role as having no
custody rights by itself. It forwards investor requests and carries request
callbacks. Asset movement and share issuance/revocation require the separate
balance-sheet manager role. The default deployment uses the same
`AsyncRequestManager` contract for both roles, so that contract is both the
request conduit and a Spoke Manager.

This distinction is directly relevant to any proposal: splitting the role
slots is already supported. Merely proposing “separate request and asset
permissions” is not a contribution.

Relevant source and docs:

- `Spoke.sol`, `request`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/Spoke.sol
- `SpokeRegistry.sol`, `setRequestManager`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/SpokeRegistry.sol
- Centrifuge Pool Access Levels:
  https://docs.centrifuge.io/developer/security/pool-access-levels/

## 5. Claim paths in the pinned current-vault source

`BaseVaults.sol` exposes user-facing `withdraw`, `redeem`,
`claimCancelRedeemRequest` and related functions, forwarding to
`AsyncRequestManager`.

The inspected `AsyncRequestManager` checks `_checkIsLinked(vault_)` in the
request, cancellation, payout and cancellation-refund paths. `_checkIsLinked`
requires `spokeRegistry.isLinked(vault)`.

The payout path then calls Spoke balance-sheet operations (for example,
`withdrawReserved` for assets or `withdrawShares` for shares), which also
require the manager role through `Spoke.enforced`.

Therefore, in this pinned current-vault implementation:

- keeping the Spoke Manager role alone is not enough to claim after unlink;
- keeping the vault linked is also required by these manager paths;
- unlinking is not a “new requests only” switch in this specific source path;
- any design that assumes post-unlink claims must use a different version or
  an alternative claim path, and must prove that behaviour against its own
  source/deployed bytecode.

This source observation should not be generalized to VDK Preview, which is a
separate architecture described in the next audit file.

Relevant source:

- `AsyncRequestManager.sol`, `_checkIsLinked`, request/cancel/claim methods:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/vaults/AsyncRequestManager.sol
- `BaseVaults.sol`, public ERC-7540 / ERC-7887 entry points:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/vaults/BaseVaults.sol
- `Redeem.t.sol`, test coverage that new redeem requests fail after unlink:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/test/integration/vaults/Redeem.t.sol

## 6. Role/policy implications

The candidate “continuation executor” would need at least:

- a per-pool Spoke Manager assignment to pass `_enforce`;
- a custom Spoke policy that blocks ordinary manager activity for this actor
  and permits only the exact continuation calls that are authorised;
- a safe way to revoke the actor's manager role after outstanding obligations
  are completed;
- an explicit treatment of outstanding call authorizations and policy-nonce
  changes;
- a workflow for request-manager callbacks and all required cross-chain roles.

Centrifuge already provides much of the primitive surface: manager membership,
custom calldata-aware policy enforcement, and exact-call authorization records.
The research problem cannot be “invent a temporary manager role” without
showing a materially new state binding or evaluation result.

## 7. Open questions left for Stage 1

1. Which exact current-vault deployment and source commit correspond to the
   network(s) used in any chosen experiment?
2. Can a custom Spoke policy distinguish a continuation actor from the normal
   manager and require exact, state-dependent authorization for every method?
3. Which operations must remain available for a single redemption claim, and
   which are broader than necessary?
4. Does a manager-role revocation message race with already dispatched request
   callbacks or queued accounting updates?
5. Does a pool-specific policy permit a safe revocation path, or can a denied
   `unauthorizeSpokeCall` leave an authorization live?
6. What assumptions about adapter quorum, failed-message retries, ordering and
   finality are required to prove liveness?

No exploit or production bug is asserted by this audit.
