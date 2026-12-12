# Version and Workflow Boundaries — Current Vaults vs VDK Preview

Audit date: 2026-11-21

## 1. The earlier unlink/claim discrepancy was a version-boundary error

Two different Centrifuge architectures were mixed in the initial audit:

1. **Current/legacy vault implementation** represented in the pinned public
   v3.3 Solidity source `72a8acfdbb2510da72aba6045c054f6b9a8afe7e`.
2. **Vault Development Kit (VDK) Preview**, described by a separate, newer
   documentation set.

The official VDK overview labels it Preview, says it is still being audited,
warns that its contracts and interfaces may change before release, and states
that pools live today use the current vaults. It is therefore incorrect to use
VDK Preview documentation as if it described the pinned current-vault code.

Source:
https://docs.centrifuge.io/developer/vault-development-kit/overview/

## 2. Current-vault v3.3 source behaviour observed

In the pinned Solidity source:

- `SpokeRegistry.unlinkVault` flips the vault's `isLinked` flag to false.
- `AsyncRequestManager._checkIsLinked` requires the flag to be true.
- the inspected request, cancellation, payout and cancellation-refund manager
  paths call `_checkIsLinked`.
- the user-facing vault wrappers forward to those manager methods.

Thus, for these paths in this precise source snapshot, unlinking blocks more
than new requests: it also blocks the manager methods used to complete claims
or cancellation refunds. The exact behaviour must still be checked against a
chosen deployed network's verified bytecode before making deployment-specific
claims.

The current-vault source tests include a regression test showing that a new
redeem request fails with `VaultNotLinked` after unlink. The test does not
itself demonstrate post-unlink claim semantics; the relevant claim-path
conclusion comes from the explicit `_checkIsLinked` calls in the source.

Sources:

- `SpokeRegistry.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/SpokeRegistry.sol
- `AsyncRequestManager.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/vaults/AsyncRequestManager.sol
- `Redeem.t.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/test/integration/vaults/Redeem.t.sol

## 3. VDK Preview documented behaviour

The VDK Preview retirement runbook describes a different sequence:

1. Close the old vault's instant lane.
2. Stop new requests by unlinking the vault.
3. Before unlinking, flush the last windows, fill or cancel every open order,
   and check that no failed message is outstanding.
4. After unlink, investors may claim settled amounts if the vault still has
   its Spoke Manager role.
5. Revoke that role only after the last claim has been paid.

The VDK request-manager docs also explain that replacing a request manager
while old orders remain open can strand them: old orders cannot be filled or
cancelled through the new manager, and callbacks in flight reach the new spoke
manager, which must understand them.

These are useful operational facts for the VDK design, but they are Preview
documentation rather than source-level findings from the pinned current-vault
implementation.

Sources:

- VDK Preview overview:
  https://docs.centrifuge.io/developer/vault-development-kit/overview/
- VDK changing terms and retiring:
  https://developer.centrifuge.io/developer/vault-development-kit/operations/changing-terms/
- VDK request managers:
  https://docs.centrifuge.io/developer/vault-development-kit/plugins/request-managers/
- VDK roles and control:
  https://docs.centrifuge.io/developer/vault-development-kit/operations/roles-and-control/

## 4. Do not merge the two state machines

A source-grounded experiment must choose one of these boundaries:

### Option A — Current-vault v3.3 source

Use the pinned Solidity source and, later, identify a verified deployment that
matches it. Model unlink as a gate that also blocks the inspected claim/refund
manager paths. A valid wind-down procedure must complete or otherwise safely
migrate outstanding claim paths before unlink/replacement.

### Option B — VDK Preview

Use the VDK docs only as a documentation-based design reference until the
relevant released source and audited interfaces are public and pinned. Model
post-unlink claim as a documented Preview behaviour, not as a verified current
production property.

Do not create one blended model in which unlink simultaneously blocks all
claims and allows all claims after unlink. Those are distinct versioned
behaviours.
