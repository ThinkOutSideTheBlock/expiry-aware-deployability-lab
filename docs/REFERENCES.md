# Project references and provenance

This prototype uses the following public project materials to define its
application context. The simulator does not reproduce these systems or claim
that they validate the model's assumptions.

1. **CIRCULA — PhD positions.** Université de Neuchâtel. The position description
   motivates the deployability-oriented focus on operational scenarios,
   evaluation, economic incentives, and socio-technical validation.
   <https://circula.unine.ch/en/positions/> (accessed 2026-11-19).
2. **CIRCULA — Project description.** Université de Neuchâtel. Used to understand
   the project's expiry-conditioned ledger operations, renewal, auditability,
   recovery, enforcement placement, and evaluation questions.
   <https://circula.unine.ch/en/project/> (accessed 2026-11-19).
3. **Factora team project.** ThinkOutSideTheBlock and collaborators. Used only as
   a motivating tokenized-receivables lifecycle: issuance, investor settlement,
   maturity payment scheduling, default handling, and audit trail. Factora is a
   team project; this simulator is a separate independent prototype and does
   not imply sole authorship of Factora's code.
   <https://github.com/ThinkOutSideTheBlock/Factora> (accessed 2026-11-19).

## Provenance rules

- CIRCULA and Factora are contextual references, not evidence that the
  simulation's parameter values are realistic.
- No default probability, cost, retention horizon, or bypass probability is
  sourced from the above projects. All such values are synthetic assumptions
  recorded in [`SCENARIO_BENCHMARK_SPEC.md`](SCENARIO_BENCHMARK_SPEC.md) and in each run manifest.
- The prototype is not an official CIRCULA deliverable, is not integrated with
  Factora or Hedera, and does not claim protocol novelty or production readiness.
