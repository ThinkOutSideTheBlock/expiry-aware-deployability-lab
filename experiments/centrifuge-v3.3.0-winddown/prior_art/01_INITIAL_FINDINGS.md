# Stage 1 — Initial Prior-Art Findings

Audit date: 2026-11-21
Status: Preliminary. No novelty claim is approved.

## 1. Rejected as standalone contributions

The following are not sufficient standalone contributions:

- Reimplementing ERC-7540 request lifecycle.
- Adding generic asynchronous cancellation/refund.
- Building a generic smart-contract shutdown or kill-switch mechanism.
- Publishing a generic safe wind-down checklist.
- Recreating a basic expiry-gated transfer or allowlist mechanism.
- Building a generic asynchronous request simulator without protocol-grounded validation.

Reasons:
- ERC-7540 is Final.
- ERC-7887 defines asynchronous cancellation as a Draft extension.
- Centrifuge implements cancellation and tests expiry-related claim behavior.
- ETSI GS PDL 033 includes graceful shutdown and processing of pending transactions before closure.
- Centrifuge's VDK documentation contains concrete retirement and incident-response procedures.

## 2. Direct Centrifuge findings

At source commit:
72a8acfdbb2510da72aba6045c054f6b9a8afe7e

HookClaimLifecycleTest covers:
- Deposit claim after membership expiry.
- Redeem claim after membership expiry.
- Deposit cancellation refund after membership expiry.
- Redeem cancellation refund after membership expiry.
- Different hook policies and alternate receivers.

AsyncRequestManager includes link checks in request, cancellation,
claim and withdrawal-related paths in the inspected source revision.

The current VDK documentation states that:
- Unlink stops new requests, flushes and settlement callbacks.
- Claims of settled amounts can continue after unlink.
- The vault's spoke manager role must remain active until claims are paid.
- Failed cross-chain messages are not automatically retried.

This creates an unresolved source/documentation/version discrepancy:
the inspected source revision checks whether the vault is linked in several
claim-related paths, while the current VDK documentation says settled claims
continue after unlink.

This is NOT yet evidence of a production bug. The exact deployed contract
version and corresponding source must be identified before drawing a conclusion.

## 3. Chainlink DTA findings

The documented manual lifecycle allows cancellation while a request is Pending.
Once the Transfer Agent moves it to Processing, it is locked.
Successful settlement becomes Processed; unsuccessful settlement becomes Failed
and moved assets are returned.

The automatic lifecycle with NAV TTL greater than zero bypasses Pending and
Canceled states.

The architecture separates public Request Management from private,
Transfer-Agent-controlled Request Settlement.

This is a useful comparative baseline, but the available audit so far is
documentation/SDK-level, not a full source-code audit.

## 4. Candidate research direction — not approved

Working candidate:
Obligation-Bound, Least-Privilege Continuation Authority.

Research question:
Can a protocol stop accepting new operations while retaining only the
time-bounded, obligation-specific permissions required to complete or recover
previously accepted asynchronous financial requests?

Potential comparison:
A. Immediate revocation of all operational authority.
B. Retention of the existing broad operational role.
C. A scoped continuation authority tied to outstanding obligations.

Potential measurements:
- Outstanding-obligation completion ratio.
- Time to resolution.
- Privileged capability exposure over time.
- Amount and duration of unresolved value.
- Recovery success under message, keeper and liquidity failures.
- Additional gas and operational complexity.

## 5. Current decision

NO-GO:
Generic safe wind-down as the novelty claim.

CONDITIONAL GO:
Investigate obligation-scoped, least-privilege continuation authority.

Do not implement the new mechanism before:
1. Resolving the Centrifuge code/documentation version discrepancy.
2. Auditing the actual permission surface of the relevant contracts.
3. Completing academic prior-art review for temporal and capability-based access control.
4. Comparing the approach with Chainlink DTA's role separation.
