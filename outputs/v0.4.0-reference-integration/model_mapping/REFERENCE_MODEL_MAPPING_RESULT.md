# v0.4.0 Reference-to-Model Mapping Result

Protocol: Centrifuge v3.3.0 (`051718ed55e3db59ed713596441e1dc837b8d461`)
Model baseline: v0.3.0 multi-system receivables lifecycle simulator

## Result

- Reference observations: **81**
- Direct business-state mappings: **0**
- Partial business-state mappings: **0**
- No business-state equivalent: **81**
- Partial architectural correspondences: **5**

No reference observation has a direct business-state equivalent in the audited v0.3 model. The five partial correspondences are generic event/reconciliation architecture only; they are not behavioural conformance.

## Why the domains differ

The v0.3 simulator models receivable claims across servicing, payment, token enforcement, evidence archiving and adjudication. The Centrifuge fixtures observe asynchronous vault deposits/redemptions, share custody, escrow accounting, partial fulfilment, cancellation and claims.

A receivable `claim_id` is not an investor vault request. A payment settlement is not a vault redemption. A token operation gate is not share mint/burn or custody. The current reconciliation report does not reconcile vault balances.

## Architectural correspondences (partial only)

| ID | Reference concept | Model target | Limitation |
|---|---|---|---|
| ARCH-001 | Cross-system request/callback message envelope | expiry_lab.event_engine.event.EventEnvelope | No Centrifuge-specific request/callback schema, protocol codec, vault state handler, or adapter is implemented in the v0.3 model. |
| ARCH-002 | Causal linkage and idempotency-labelled messages | EventEnvelope.causation_id / correlation_id / idempotency_key; SystemAdapter._emit | The presence of an idempotency key does not establish that the event queue or a domain handler rejects a duplicate cancellation request in the same way as Centrifuge. |
| ARCH-003 | Source occurrence time versus scheduled delivery time | EventEnvelope.occurred_at / scheduled_at and SimTime | The supplied Centrifuge fixtures invoke callbacks synchronously through a test helper; they do not provide measured chain timestamps, block heights, bridge latency, or a direct SimTime calibration. |
| ARCH-004 | Independent subsystem state ownership | MultiSystemRuntime and independent servicing/payment/token_enforcement adapters | The v0.3 state owners represent receivable servicing, payment, token enforcement, evidence, and adjudication. They are not Centrifuge's AsyncRequestManager, Spoke, ShareToken, or escrow. |
| ARCH-005 | Read-only reconciliation across independent projections | expiry_lab.systems.reconciliation.reconcile_claim | The current checks compare payment status/timing, operational expiry, and evidence identity. They do not reconcile vault assets, share balances, escrow holdings, reserves, or claimable amounts. |

## Observation classification

| Checkpoint | Count | Status |
|---|---:|---|
| Async redeem lifecycle | 14 | NO_EQUIVALENT for business state |
| Cancellation callbacks | 22 | NO_EQUIVALENT for business state |
| Partial fulfilment | 45 | NO_EQUIVALENT for business state |

## Critical caveat on earlier metadata

The existing `OBSERVATION_MAP.project_fact` and `project_system` fields are retained in the JSON/CSV as **unverified legacy hints**. The source audit did not find corresponding vault deposit/redeem state or handlers in those model systems. They must not be cited as proven mapping or conformance.

## Required model capabilities for behavioural conformance

- **GAP-001 — Asynchronous vault request state:** Per-vault, per-investor Deposit/Redeem requests and pending quantities. The reference observations expose pending assets/shares and request-specific transitions.
- **GAP-002 — Asset/share custody and escrow accounting:** Share balances, asset balances, escrow holdings, reserved and available amounts. Raw ERC20 balances and protocol-accounted available balances are distinct facts.
- **GAP-003 — Partial fulfilment accumulators:** Cumulative fulfilled quantities, remaining pending amounts, weighted prices and claimable values. Two or more callbacks update request state incrementally; v0.3 has no corresponding state machine.
- **GAP-004 — Cancellation lifecycle and refund claims:** Cancellation-pending flags, cancellation callbacks, refundable asset/share quantities and refund claims. A cancellation request is not the same as a receivable contestation, expiry, or recovery.
- **GAP-005 — Unit-safe financial quantities:** Explicit asset/share decimal scales, fixed-point prices, and unit-typed amounts. The fixtures distinguish asset base units, share base units, and 1e18 fixed-point prices; v0.3 uses float amounts for receivables.
- **GAP-006 — Vault-specific identity dimensions:** Pool, share class, asset, investor, vault and request identifiers as first-class state keys. The model is keyed primarily by claim_id, which denotes a receivable claim and is not an investor vault request.
- **GAP-007 — Centrifuge protocol adapter and callback semantics:** Centrifuge-specific request encoding/decoding, callback routing, and protocol state transitions. A generic EventEnvelope is not a protocol adapter and does not implement the source contract's behavior.
- **GAP-008 — Vault accounting reconciliation:** Cross-checks over investor balances, pending requests, share escrow, asset escrow, reserves and claimables. Current reconcile_claim only checks receivable payment, expiry and evidence projections.

## Decision

Do not modify the v0.3 receivable state machines by overloading existing fields. If behavioural conformance is required, scope a separate asynchronous-vault domain model with explicit asset/share units, request identity, partial fulfilment, escrow/reserve accounting and cancellation claims.

This mapping is a static source-and-observation-contract audit. It does not claim a live two-chain test, production adapter validation, or behavioural equivalence.
