# Research design note

## Working title

**Expiry-Aware Deployability Lab for Tokenized Receivables**

This is an independent, exploratory scenario simulation. It is not an official
CIRCULA artefact, does not claim protocol novelty, and does not implement a
ledger expiry primitive.

## Motivation and research boundary

Tokenized receivables provide a concrete lifecycle with issuance, a payment due
date, late payment or default, evidence, and possible recovery. The motivating
engineering context is the receivables lifecycle explored in the Factora team
project. The present simulator abstracts away Hedera/ATS transaction details
and studies the consequences of expiry and recovery policies at the deployment
and economic level.

A critical modelling distinction is maintained throughout:

- **Payment maturity** is when the underlying payment obligation falls due.
- **Operational expiry** is when a defined ledger operation or token status
  ceases to be valid under the model's rules.
- Operational expiry does **not** imply that the underlying debt or legal claim
  is extinguished. The simulator does not model legal enforceability.

## Research questions

**RQ1 — Operational outcomes.** How do non-expiring, hard-expiry, renewable,
and contestable-recovery policies affect late-settlement success and blocking,
recovery-path availability, evidence retrieval, and upheld contestations?

**RQ2 — Enforcement placement.** How do system-, contract-, wallet-, and
service-level checks trade off implementation cost against the probability
that a prohibited post-expiry operation is accepted through an alternate path?

**RQ3 — Cost accounting.** How do renewal, contestation, archival,
adjudication, and delay components contribute to total resource cost, and how
do the modelled issuer, holder, and archive-operator burden proxies vary across
scenarios? The current version reports adjudication as a separate cost
component; it does not model an adjudicator's private payoff or a complete
stakeholder cost-incidence equilibrium.

**RQ4 — Stress and robustness.** How sensitive are policy rankings to higher
late-payment rates, weaker archive availability/retention, and longer dispute
resolution times?

## Hypotheses to test, not conclusions

- **H1:** More permissive recovery paths can increase operational recoverability
  but add renewal, evidence, and adjudication costs.
- **H2:** Higher-level enforcement may lower integration cost while increasing
  the chance of bypass through direct interactions outside the controlling
  wallet or service.
- **H3:** Contestation has value only when evidence remains retrievable and
  adjudication resolves within an economically meaningful time window.
- **H4:** Policy rankings are scenario-dependent; a single aggregate score may
  conceal unacceptable trade-offs for one stakeholder.

## Experimental design

The experiment compares four policy baselines across four enforcement layers
and three synthetic operating scenarios. Every policy/layer combination in a
replication uses the same generated portfolio (common random numbers), so
contrasts are less affected by unrelated variation in claim sizes, payment
outcomes, agent heterogeneity, and adjudication delays.

| Dimension | Levels |
|---|---|
| Policy | Permanent, Hard Expiry, Renewable, Contestable Recovery |
| Enforcement | System, Contract, Wallet, Service |
| Scenario | Baseline, Late Settlement, Archive Stress |
| Replication | Configurable random seeds |

The default run uses 5,000 claims per replication and 10 paired seeds per
scenario. These are compute defaults, not sample-size claims about a real
market.

## Agent roles and decision rules

- **Issuer/servicer:** requests renewal when its modelled expected option value
  exceeds the fee, with a logistic choice function to represent heterogeneous
  private incentives.
- **Holder/investor:** files a contestation when its expected recoverable value,
  adjusted for evidence availability, expected merit, dispute fee, and delay,
  exceeds its modelled cost.
- **Archive operator:** supplies historical evidence subject to a retention
  horizon and an availability parameter.
- **Adjudicator:** begins adjudication only after evidence retrieval succeeds;
  resolution then takes a stochastic delay. A dispute succeeds only when the
  evidence is available and the merits draw passes the scenario's assumed
  threshold. Failed evidence retrieval incurs a failed-attempt cost but is not
  counted as a completed arbitration.
- **Protocol/application boundary:** applies the selected enforcement layer;
  alternate-path attempts may bypass wallet/service gates according to an
  explicit scenario parameter.

The agents are probabilistic utility proxies, not strategic equilibrium agents.
A later version can replace these decision rules with explicit best responses
or agent-based learning once the baseline mechanics have been validated.

## Outcome measures

### Operational

- late-settlement success and block rates;
- recovery-path availability among claims unpaid at operational expiry;
- dispute filing, evidence retrieval, and upheld-dispute rates;
- adjudication resolution time, adjudication within the configured
  service-level target, and upheld contestations within that target;
- settlement completion and delay;
- unauthorised acceptance after direct-path attempts.

### Economic

- protocol integration and validation cost;
- issuer renewal cost;
- holder contestation cost;
- archive storage and retrieval cost;
- adjudication cost;
- delay cost and value exposure from unpaid claims without a modelled recovery path or late operations actually blocked.

These are reported separately. Value exposure is not added to resource cost because it represents an economic
exposure proxy rather than a measured resource consumed by the system.

## Relation to the CIRCULA research agenda

The CIRCULA project describes a fixed technical context of native ledger-level
operations with expiry-conditioned validity and renewal. Its project page also
sets out comparisons across system, contract, wallet, and service enforcement,
and a controlled evaluation of persistence, verification, recovery, and
operator costs. This prototype takes a **PhD 2 / deployability** angle: scenario
construction, economic trade-offs, operational assumptions, and reproducible
comparisons. It intentionally does not claim to reproduce CIRCULA's formal
semantic reference or bounded ledger prototype.

## Limitations

- All probability, cost, retention, and enforcement parameters are illustrative
  and not empirically calibrated; the frozen defaults are catalogued in
  [`SCENARIO_BENCHMARK_SPEC.md`](SCENARIO_BENCHMARK_SPEC.md).
- The model abstracts away jurisdiction-specific law, insolvency priority,
  debtor identity, fraud, collateral, KYC/AML, custody, and actual settlement
  rails.
- The model's evidence retrieval abstraction does not implement cryptographic
  proofs, archive protocols, or data availability sampling.
- Layer bypass probabilities are stylised assumptions, not measured security
  rates for any particular blockchain, wallet, or service.
- A successful modelled contestation restores an operational window
  prospectively from the adjudication decision; it does not retroactively
  validate earlier operations, reverse finalised transfers, or adjudicate legal
  rights. A post-decision retry mechanism is not yet modelled.
- Correlation between claim risk, agent behaviour, archive failure, and
  adjudicator workload is only partially represented in this first version.
- The cost ledger is not a full welfare or stakeholder-incidence model. Archive
  storage is charged over the full configured horizon for all claims; issuer,
  holder, and archive-operator fields are partial burden proxies; adjudication
  is a separate resource-cost component rather than an adjudicator payoff.

## Completed in v0.1

1. Implemented deterministic policy/event semantics with boundary and
   prospective-reinstatement tests.
2. Implemented the initial one-factor evidence-retention sweep under Archive
   Stress with common random portfolios across retention horizons.
3. Added paired within-seed policy contrasts, run manifests, and a decomposed
   relative-unit cost ledger.

## Planned next research increments

1. Run independent one-factor sweeps for archive uptime, renewal fees,
   contestation fees, and adjudication delay; avoid changing several parameters
   in one experiment.
2. Replace stylised enforcement and economic costs with measured values from a
   selected implementation stack, documenting measurement procedures and
   separating observed from assumed inputs.
3. Add a compact contract-level benchmark only if it answers a distinct
   deployment question; do not present it as native ledger-level expiry.
4. Expand the model to concurrent disputes, retry/resubmission after
   reinstatement, and correlated archive/adjudicator stress.
5. Document negative results and parameter regions where no policy dominates.
