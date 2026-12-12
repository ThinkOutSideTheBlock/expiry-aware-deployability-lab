# Centrifuge v3.3 — Exact-Call Authorization Audit

Audit date: 2026-11-21
Source commit: `72a8acfdbb2510da72aba6045c054f6b9a8afe7e`
Status: source-level description; not a vulnerability report.

## 1. A relevant primitive already exists

Centrifuge has a Spoke-side policy interface (`ISpokePolicy`) and an
authorization ledger in `SpokeRegistry`. A custom policy receives the full
`bytes calldata data` for a guarded Spoke call. It can decide whether the call
is in policy or must consume a pre-authorized record.

The registry authorization identifier is derived from:

`keccak256(abi.encodePacked(poolId, policyAddress, policyNonce, fullCalldata))`

The registry stores a counter for that exact key:

- `authorize(poolId, data)` increments it;
- `consumeAuthorization(poolId, caller, data)` decrements it, and only the
  currently installed policy may call the consume function;
- `unauthorize(poolId, data)` decrements it through the authorized handler;
- changing the installed policy increments a nonce, making prior authorizations
  under the old policy namespace unreachable.

This is more precise than a selector-only allowlist: the ledger key includes
full calldata, so encoded parameters such as the target asset, amount, receiver,
reserver and reason can be part of the authorised call.

It is still not automatically an obligation capability. The registry does not
itself verify that the calldata corresponds to a particular previously
accepted request, nor that the requested transfer is the remaining amount of
that request. That kind of relation would have to be enforced by the policy or
another contract.

## 2. Cross-chain authorization flow

At a high level the source path is:

1. A Hub manager calls `Hub.authorizeSpokeCall(poolId, chainId, data, refund)`.
2. The Hub policy classifies this action; the standard Hub policy treats
   `authorizeSpokeCall` as out-of-policy and subjects it to its configured
   delay and sentinel process.
3. The Hub sends an `AuthorizeSpokeCall` message to the target Spoke.
4. `MessageProcessor` routes the message to `SpokeHandler.authorize`.
5. `SpokeHandler` calls `SpokeRegistry.authorize(poolId, data)`.
6. Later, when a manager executes the exact matching Spoke calldata, the
   installed Spoke policy can consume the matching authorization.

The E2E test contains a minimal `MockSpokePolicy` that gates a chosen selector
and consumes the authorization against the complete call data. It is a test
mock, not evidence that a universal production `StdSpokePolicy` is shipped.

Sources:

- `Hub.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/hub/Hub.sol
- `SpokeHandler.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/SpokeHandler.sol
- `SpokeRegistry.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/SpokeRegistry.sol
- `MessageProcessor.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/messaging/MessageProcessor.sol
- `MockSpokePolicy` in `EndToEnd.t.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/test/integration/EndToEnd.t.sol
- `StdHubPolicy.sol`:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/policies/hub/StdHubPolicy.sol

## 3. Important limitations visible in the existing primitive

### 3.1 Spoke-side registry records have no built-in expiry

The `SpokeRegistry` authorization ledger is a count keyed by exact call data.
The `consumeAuthorization` interface has no `expiry` argument and the
registry does not store a `validUntil` value for the authorization.

This differs from the Hub-side authorization schedule in `HubRegistry`, which
stores `authorizedAfter` and checks a maturity plus expiry window when the Hub
consumes its own authorizations. Do not conflate the two ledgers.

### 3.2 Revoke is a separate operation and may itself be policy-constrained

The public v3.3 Cantina bug-bounty out-of-scope list explicitly records that
Spoke-side authorizations carry no expiry, and that revocation is itself a
policy-classified manager call. Under a policy that blocks the relevant revoke
path for every manager, a stale authorization can remain until the policy
nonce is changed or Root clears the pool policy.

This list is a statement of the bounty's accepted/out-of-scope assumptions for
v3.3, not a finding that the feature has been exploited or a claim that every
configuration is vulnerable.

Source:
https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/docs/audits/out-of-scope/cantina-bug-bounty.md

### 3.3 Exact call is not the same as a verified financial obligation

The registry hashes the call bytes, not the business meaning behind them. It
does not know:

- which original request created the obligation;
- whether that request is still outstanding;
- how much value remains payable;
- whether the receiver is the entitled beneficiary;
- whether the relevant escrow reservation belongs to this request;
- whether another call has already paid/refunded the same obligation;
- whether the authorization remains economically justified after a dispute,
  freeze, or changed settlement state.

A custom policy can potentially maintain additional state and enforce these
relations, but this would be new policy logic built on existing primitives,
not a novel one-shot authorization primitive.

### 3.4 Exact call authorization does not bypass the manager role

`Spoke._enforce` first checks the `manager` mapping and only then invokes the
policy. A one-shot authorization is an additional condition; it is not a
standalone capability that permits an otherwise unregistered actor to call
Spoke balance-sheet functions.

### 3.5 It does not itself solve asynchronous message ordering

A Hub-originated authorization is delivered as a message. The protocol's
out-of-scope list explicitly recognizes late, reordered and racing cross-chain
messages as assumptions outside the bounty scope. An authorization can
therefore be present or absent at a different time than an operator expects.
The actual liveness and revocation semantics need to be modelled, not inferred
from the local counter alone.

## 4. Implication for our proposed project

Rejected as novelty:

- exact-calldata authorization;
- one-shot authorization counters;
- timelocked Hub-side authorization;
- role-specific policies in general;
- generic manager allowlisting.

Potentially investigable, but not yet proven novel:

- obligation-indexed authorization where a call is checked against an
  outstanding request's current state, exact asset, remaining amount,
  beneficiary and permitted terminal transition;
- bounded continuation authority where the actor and permission are
  automatically invalidated once the identified obligation is discharged,
  cancelled, disputed or reaches its deadline;
- a cross-chain lifecycle protocol for granting, using, revoking and
  reconciling such authorizations under message delay, duplication, reordering
  and recovery;
- quantitative comparison against broad-role retention, immediate revocation
  and exact-calldata one-shot authorization without obligation-state binding.

These are research hypotheses, not approved contributions. They require a
further review of workflow authorization, capability systems, payment
settlement, cross-chain temporal logic and deployed implementations.
