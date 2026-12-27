# Changelog

## 1.0.1 — 2026-12-27

Recipient-scoped evidence issuance.

- Send evidence content and retention metadata only to the evidence archive during claim issuance.
- Send evidence identity, version, and the independently recorded SHA-256 commitment to adjudication without sending artifact bytes.
- Keep servicing, payment, and token-enforcement issuance payloads limited to their local state requirements.
- Add a regression test that inspects outbound issuance envelopes and verifies the evidence-byte boundary.
- Preserve the v1.0.0 tag and all historical benchmark outputs.

## 1.0.0 — 2026-12-25

Integrated research software release.

- Consolidated package metadata, version identifiers, citation metadata, documentation, and release instructions.
- Preserved the v0.1–v0.5 benchmark definitions, tags, manifests, and outputs.
- Included v0.6 evidence identity/version checks, exact-byte SHA-256 verification, bounded retrieval attempts, stale-response protection, and read-only integrity reconciliation.
- Included v0.7 deterministic latency, duplication, independent-failure, correlated-outage, and combined-stress scenarios with raw matrix outputs and stage manifests.
- Added historical Git-blob validation for the v0.3 source snapshot and a temporary-output option for the v0.4 model-mapping validator.
- Added release CI checks for tests, lint, historical validators, stage runners, and stage-manifest verification.
- Documented the conditional decision to skip v0.8.0 because no specific testable privacy gap was established.

## 0.7.0 — 2026-12-25

Adversarial delivery and lifecycle resilience.

- Added inclusive logical-day correlated outage windows to the deterministic transport configuration.
- Kept correlated outages separate from per-attempt independent delivery failure probability.
- Added tests for recovery after an outage, sustained-outage exhaustion, seed reproducibility, duplicate suppression, and evidence verification under transport stress.
- Added a six-scenario, 192-message adversarial matrix and its validator.
- Recorded 235 failed transport attempts and 23 duplicate deliveries dropped in the committed matrix; all scenarios were repeatable and satisfied handler at-most-once checks.

## 0.6.0 — 2026-12-25

Evidence integrity and retrieval recovery.

- Added evidence versioning and SHA-256 commitments over exact artifact bytes at claim issuance.
- Added archive-side byte storage and requester-side independent digest verification.
- Distinguished archive availability from verified evidence; only verified evidence can authorize evidence-dependent adjudication.
- Added stable logical request IDs, unique application attempt IDs, bounded timeouts/backoff, and protection against stale failure responses.
- Extended read-only reconciliation to compare identity, version, commitment, stored-content digest, and verified retrieval state.
- Added eight retrieval scenarios with expected outcomes and a stage manifest.

## 0.5.0 — 2026-12-14

Economic cost incidence and incentive-response evaluation.

- Added activity-attributed, issuer-sponsored, and equal-shared cost allocation treatments.
- Separated resource costs, fee transfers, payment-delay burden, wait disutility, and risk exposure.
- Added a 30-seed main factorial and a five-point P3 sponsorship sensitivity analysis.
- Added paired contrasts, payer diagnostics, monotonicity checks, result interpretation, and output hashes.
- Kept incentive responses as logistic utility proxies; no equilibrium or incentive-compatibility claim is made.

## 0.4.0 — 2026-12-05

Reference integration and lifecycle fixtures.

- Added pinned Centrifuge v3.3.0 reference fixtures for cancellation callbacks and partial fulfilment.
- Added normalized observation contracts, source hashes, and run manifests.
- Added a reference-to-model mapping audit that reports partial architectural correspondences only; no direct business-state equivalence is claimed.

## 0.3.0 — 2026-11-29

Multi-system event simulator.

- Added servicing, payment, token-enforcement, evidence-archive, and adjudication adapters with separate local state.
- Added deterministic event ordering, delayed/duplicate/out-of-order transport, and bounded transport retries.
- Added expiry, renewal, evidence-backed prospective recovery, and read-only reconciliation lifecycle behavior.
- Added a 3,840-trace matched replay benchmark.

## 0.2.0 — 2026-11-24

Scenario benchmark specification.

- Formalized policy, scenario, parameter, metric, denominator, and output contracts.
- Added benchmark and retention-sensitivity validators.
- Preserved the v0.1 baseline and its original outputs.

## 0.1.0 — 2026-11-19

Initial independent exploratory prototype.

- Added four expiry-policy baselines and four enforcement placements.
- Added baseline, late-settlement, and archive-stress scenarios.
- Added seeded Monte Carlo replications, paired policy contrasts, and a one-factor evidence-retention sensitivity analysis.
