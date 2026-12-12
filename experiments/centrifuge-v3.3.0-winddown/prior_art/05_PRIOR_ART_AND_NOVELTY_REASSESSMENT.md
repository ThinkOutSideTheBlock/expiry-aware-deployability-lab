# Prior-Art and Novelty Reassessment — Stage 1

Audit date: 2026-11-21
Decision status: The candidate remains conditional; novelty is unproven.

## 1. Contributions rejected as standalone novelty

| Candidate claim | Assessment | Evidence / prior art |
|---|---|---|
| Generic graceful smart-contract shutdown | Reject | ETSI GS PDL 033 contains graceful-shutdown guidance, including completing pending transactions and allowing users to finish ongoing operations |
| Generic staged wind-down runbook | Reject | Centrifuge VDK Preview publishes a detailed retire/replace sequence |
| Generic separation of request and asset-movement roles | Reject | Centrifuge has separate Request Manager and Spoke/Balance Sheet Manager role slots; default manager contract may hold both |
| Generic exact-calldata one-shot authorization | Reject | Centrifuge v3.3 Spoke policy + exact-data authorization ledger already support this pattern |
| Generic workflow-aware least-privilege authorization | Reject | Workflow-aware authorization optimisation has been studied; event-driven blockchain access-control policies exist |
| Generic bounded script/capability execution | Reject | Centrifuge documents Onchain PM strategist policies based on Merkle roots of approved scripts, with pinned sensitive parameters and guards |
| Generic async request/cancellation state machine | Reject | ERC-7540, ERC-7887, Centrifuge and Chainlink DTA cover these elements |

Key sources:

- ETSI GS PDL 033 V1.1.1, 2025-06:
  https://www.etsi.org/deliver/etsi_gs/PDL/001_099/033/01.01.01_60/gs_PDL033v010101p.pdf
- Centrifuge pool access levels:
  https://docs.centrifuge.io/developer/security/pool-access-levels/
- Centrifuge VDK retiring a vault:
  https://developer.centrifuge.io/developer/vault-development-kit/operations/changing-terms/
- Centrifuge v3.3 source authorization ledger:
  https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/core/spoke/SpokeRegistry.sol
- ERC-7540:
  https://eips.ethereum.org/EIPS/eip-7540
- ERC-7887:
  https://eips.ethereum.org/EIPS/eip-7887
- Chainlink DTA request lifecycle:
  https://docs.chain.link/dta-technical-standard/concepts/request-lifecycle
- Chainlink DTA architecture:
  https://docs.chain.link/dta-technical-standard/how-it-works
- Basin, Burri and Karjoth, “Optimal Workflow-Aware Authorizations”, SACMAT 2012:
  https://people.inf.ethz.ch/basin/pubs/sacmat12.pdf
- “Blockchain Based Auditable Access Control For Business Processes With Event Driven Policies”, IEEE TDSC, 2024, DOI 10.1109/TDSC.2024.3356811:
  https://doi.org/10.1109/TDSC.2024.3356811

## 2. What the current protocol already provides

The source and product documents show several primitives we must not rebuild:

- a per-pool Spoke Manager role for guarded asset/share operations;
- a separate Request Manager slot for request forwarding and callbacks;
- a custom Spoke policy receiving full call data;
- a one-shot exact-call authorization counter keyed by pool, policy, policy
  nonce and complete calldata;
- an authorization grant/revoke path delivered across chains;
- timelocked Hub-side authorizations and sentinels;
- an existing Onchain PM concept that bounds a strategist to approved scripts
  represented by a Merkle root and pinned parameters;
- current-vault and VDK operational procedures for dealing with pending orders,
  callbacks, unlinking and claims.

This is substantial prior art. A new `ContinuationManager` that merely wraps
these mechanisms would be a weak contribution.

## 3. Narrow research question still worth investigating

A more defensible candidate is not “how to shut a fund down” or “how to issue
a one-shot capability”. It is:

> For asynchronous tokenized-fund workflows, can authority to discharge an
> outstanding financial obligation be bound to that obligation's identity,
> current lifecycle state, remaining amount, asset, beneficiary and terminal
> condition, and how does that design compare with broad-role retention and
> existing exact-calldata authorization under cross-chain delay and failure?

Potential research unit: a **continuation authorization** is valid only for a
particular previously accepted obligation and only for the next permitted
transition(s) needed to discharge, cancel or recover it. It must not authorize
unrelated withdrawals, new requests, arbitrary escrow reserve changes or
unrelated share issuance/revocation.

This is a hypothesis, not a novelty claim. Exact calldata is already supported;
what remains to check is whether obligation-state binding plus temporal and
cross-chain lifecycle enforcement has already been studied or implemented in
financial systems.

## 4. The candidate mechanism must answer harder questions

1. How is the obligation created and assigned a stable ID across chains?
2. Which on-chain state is authoritative for its remaining amount and terminal
   state?
3. How are replay, duplicate callbacks and reordered messages handled?
4. How can a continuation permission be revoked without revoking the only
   ability to complete the obligation?
5. Does the authorization expire by time, state transition, role removal, or
   all three?
6. What happens if the beneficiary is frozen, legally restricted or changes
   eligibility while the obligation is open?
7. Can a permission be safely migrated if the request manager, vault or policy
   is replaced?
8. What is the minimum set of functions and storage permissions required to
   execute a payout/refund without granting the full Spoke Manager surface?
9. Can this be implemented with Centrifuge's existing custom policy and exact
   calldata ledger, or does a new primitive truly add something material?

## 5. Preliminary decision

**NO-GO** for implementing a new generic wind-down, role-splitting, capability
or exact-call authorization mechanism.

**CONDITIONAL GO** for a protocol-grounded comparative experiment focused on
obligation-state-bound continuation authority, but only after the remaining
academic and implementation audit passes the gates in
`06_STAGE1_REPRODUCIBLE_TEST_PLAN.md`.

The contribution could ultimately be one or more of:

- a formal obligation/authority state model that is more precise than generic
  role-based lifecycle descriptions;
- an EVM harness and test suite proving whether a restricted continuation actor
  can discharge only the obligations it is bound to;
- a comparative, reproducible evaluation of authority exposure vs stranded
  value and recovery latency under realistic cross-chain faults;
- a measured design envelope showing when broad role retention, exact-call
  authorization or obligation-bound continuation is operationally preferable.

An implementation-only wrapper or generic benchmark alone is not sufficient
for an academic novelty claim. If prior art already covers the same binding and
evaluation, pivot or report this as an engineering artefact, not a novel
research contribution.
