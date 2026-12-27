# Project Roadmap and Release State

## Research scope

The project is a reproducible scenario simulator for expiry-aware deployability in tokenized receivables. The versions are additive research increments; earlier tagged artifacts are not rewritten when later system behavior is added.

| Version | Scope | State in this release sequence |
|---|---|---|
| v0.1.0 | Initial stochastic expiry/deployability model | Released; frozen baseline |
| v0.2.0 | Scenario, parameter, metric, and benchmark protocol | Released; frozen specification and outputs |
| v0.3.0 | Five-system event simulator, transport, lifecycle, reconciliation | Released; frozen historical outputs |
| v0.4.0 | Reference fixtures, cancellation callbacks, partial fulfilment, mapping | Released; frozen reference outputs |
| v0.5.0 | Economic cost incidence and incentive-response proxies | Released; 30-seed main and sponsorship-sensitivity outputs |
| v0.6.0 | Evidence identity, byte integrity, bounded retrieval retry, reconciliation | Released; stage manifest and scenario outputs verified |
| v0.7.0 | Adversarial delivery matrix, correlated outage, repeatability | Released; six-scenario matrix and manifest verified |
| v0.8.0 | Conditional privacy increment | Skipped: no specific testable privacy gap established |
| v1.0.0 | Integrated package, documentation, regression, and release artifacts | Published on main; original tag preserved. The tag's initial CI lint failure was corrected in the subsequent main commit. |
| v1.0.1 | Recipient-scoped evidence issuance patch | Prepared on `fix/v1.0.1-claim-issuance-data-scope`; release awaits full verification and publication |

## Stage sequence and Git policy

Each feature stage starts from the then-accepted `main`; the integrated release branch starts from the accepted v0.7.0 main. A version is tagged only after its complete acceptance gate and merge. The separate `research/winddown-prior-art` branch is not part of this release sequence unless a future, explicit scope decision accepts it.

Actual branch names used:

- `feature/v0.5.0-economic-incentive-evaluation` — the implementation branch used for v0.5.0. The v0.2 roadmap table originally recorded a shorter, incorrect branch name; that historical typo is noted here.
- `feature/v0.6.0-evidence-recovery`
- `feature/v0.7.0-adversarial-resilience`
- `release/v1.0.0`
- `fix/v1.0.1-claim-issuance-data-scope`

The repository owner performs GitHub push, merge, and publication operations. A generated Git bundle preserves local refs and history for import/review; it does not itself publish to GitHub.

## Research and interpretation boundaries

- Default stochastic probabilities and economic values are illustrative, not calibrated forecasts.
- Decision probabilities are logistic utility proxies, not equilibrium strategies.
- SHA-256 verification checks exact byte equality against an issuance commitment; it is not proof of authenticity, authorship, legal admissibility, or production security.
- Correlated outages are deterministic logical-day windows, not empirical reliability distributions.
- No v0.8 privacy mechanism or privacy-preserving claim is included.
- The model does not establish protocol novelty, regulatory compliance, production readiness, or a measured security ranking.

## Current release acceptance

The authoritative stage gates are maintained in the versioned documents:

- [`v0.5.0 acceptance`](V0.5.0_ACCEPTANCE_CHECKLIST.md)
- [`v0.6.0 specification`](V0.6.0_EVIDENCE_INTEGRITY_SPEC.md) and [`acceptance`](V0.6.0_ACCEPTANCE_CHECKLIST.md)
- [`v0.7.0 design`](V0.7.0_ADVERSARIAL_RESILIENCE_DESIGN.md) and [`acceptance`](V0.7.0_ACCEPTANCE_CHECKLIST.md)
- [`v0.8.0 decision`](V0.8.0_STAGE_DECISION.md)
- [`v1.0.0 release checklist`](V1.0.0_RELEASE_CHECKLIST.md)
- [`release and bundle instructions`](RELEASE.md)

The historical current-position paragraph in the v0.2 checklist refers only to the initial v0.2 checkpoint; it is not a description of the current repository state.
