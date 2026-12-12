# Scenario & Benchmark Specification

**Target milestone:** `v0.2.0` — Scenario & Benchmark Specification
**Project:** Expiry-Aware Deployability Lab for Tokenized Receivables
**Specification status:** baseline-derived specification; implementation changes are out of scope
**Baseline source commit:** `07bb7a7f065c51b058fcbe0b4b2680d6ee45d41c`
**Baseline release:** `v0.1.0` at `b9d759722d43ce51facb4a4fd060db839e949dd7`
**Input snapshot SHA-256:** `12c99b67cb71ddf0a675d323848dfa88e8f510375931ace5f8670fb50fb7cb10`

This document formalises the experiment already implemented in `v0.1.0`. It freezes the benchmark dimensions, default parameter values, measurement definitions, replication design, and interpretation rules for subsequent work. It does not change simulator behaviour or claim that the assumptions are empirically calibrated.

## 1. Research purpose and boundary

The lab studies how operational-expiry and recovery policies affect the deployability of tokenized receivables across different enforcement locations. The model keeps three clocks separate:

1. **Payment maturity:** when the underlying payment obligation is due.
2. **Operational validity:** the period in which a modelled ledger/token operation is accepted under a policy.
3. **Evidence availability:** the period in which evidence needed for a modelled contestation can be retrieved.

Operational expiry does not extinguish the underlying debt or legal claim. A modelled recovery path is not proof that a claim was paid, legally enforceable, assigned, or recovered in practice.

The benchmark is an independent, synthetic scenario model. It is not an official CIRCULA artefact, does not implement a native ledger expiry primitive, and does not measure a production blockchain, archive provider, wallet, service, or market.

### In scope

- Comparing the four policy baselines defined in Section 3.
- Comparing four stylised enforcement placements defined in Section 4.
- Evaluating three synthetic operating scenarios defined in Section 5.
- Measuring operational outcomes, recovery-path availability, evidence/adjudication outcomes, relative resource costs, and modelled value exposure.
- Repeating comparisons with common random portfolios and recording run provenance.

### Out of scope

- Jurisdiction-specific legal enforceability, assignment, creditor priority, insolvency, collateral, fraud, KYC/AML, custody, or debtor identity.
- Actual token transfer, ledger execution, consensus, gas, storage savings, or production security measurements.
- Cryptographic evidence proofs, archive protocol implementation, data availability sampling, or an adjudicator's strategic/private payoff.
- Market calibration, equilibrium strategies, agent learning, causal inference, forecasts, or a single weighted policy score.

## 2. Research questions and comparison logic

**RQ1 — Operational outcomes.** How do Permanent, Hard Expiry, Renewable, and Contestable Recovery affect late-settlement success and blocking, recovery-path availability, evidence retrieval, and upheld contestations?

**RQ2 — Enforcement placement.** How do system-, contract-, wallet-, and service-level checks trade off modelled integration/validation cost against acceptance through a direct alternate path?

**RQ3 — Cost accounting.** How do protocol, renewal, contestation, evidence storage/retrieval, adjudication, and payment-delay components contribute to total relative resource cost? How do the modelled issuer, holder, and archive-operator burden proxies vary?

**RQ4 — Stress and robustness.** How do the comparisons change under a higher late-payment mix, a weaker/shorter evidence archive, and slower adjudication?

### Pre-specified comparison priority

The primary incremental comparison is **Contestable Recovery (P3) minus Renewable (P2)**. It asks whether the contestation/evidence path adds operational or recovery value beyond renewal alone, and what additional resource cost it incurs.

Secondary comparisons are:

- Contestable Recovery (P3) versus Hard Expiry (P1): value and cost of adding renewal plus contestation to a strict expiry baseline.
- Renewable (P2) versus Hard Expiry (P1): value and cost of adding renewal alone.
- Permanent (P0) versus Contestable Recovery (P3): a non-expiring reference versus bounded recovery, with the important caveat that persistence/security costs of P0 are not modelled.

Comparisons are reported separately by scenario and enforcement layer. Averages across layers may be shown descriptively, but must not replace the layer-stratified results. No overall winner or weighted composite score is specified.

## 3. Policy baselines

| ID | Code value | Policy | Model rule | Main interpretation limit |
|---|---|---|---|---|
| P0 | `permanent` | Permanent | No operational expiry blocks a late operation; an unpaid claim is treated as having an operational path. | Unbounded persistence/security consequences are not priced. |
| P1 | `hard_expiry` | Hard Expiry | A late operation after the original expiry is denied; no renewal or contestation path exists. | The underlying debt/claim is not extinguished by the modelled block. |
| P2 | `renewable` | Renewable | An issuer/servicer may request one renewal; an accepted renewal can extend the operational window once. | One renewal is modelled; repeated renewal and concurrent disputes are not. |
| P3 | `contestable_recovery` | Contestable Recovery | P2 renewal plus a bounded, evidence-backed contestation; a successful decision may restore an operational window prospectively. | No retroactive validity or post-decision retry/resubmission is modelled. |

The retention horizon assigned to a policy is not itself an operational-validity rule. Evidence retention is calculated separately as the minimum of the policy horizon and the selected scenario's archive-retention cap (Section 6.2).

## 4. Enforcement-layer baselines

The enforcement layer changes the chance that a policy-denied late operation is accepted through a simulated direct alternate path. It does not change policy eligibility, renewal logic, or recovery-path semantics.

| Layer | Code value | Modelled boundary | Bypass probability | Setup cost / claim | Validation cost / operation |
|---|---|---|---:|---:|---:|
| System | `system` | Native ledger/system validation | 0.001 | 0.120 | 0.010 |
| Contract | `contract` | Smart-contract validation | 0.008 | 0.075 | 0.008 |
| Wallet | `wallet` | Wallet-side validation; another wallet/direct call may bypass | 0.055 | 0.035 | 0.004 |
| Service | `service` | Application/API validation | 0.140 | 0.020 | 0.003 |

All values are illustrative parameters. The ordering is a scenario assumption, not an observed or universal security ranking. A direct attempt is first sampled for a policy-denied late operation using the global attempt probability of `0.25`; the layer-specific bypass draw is then applied to that attempt.

## 5. Scenario baselines

The scenario payment probabilities are mutually exclusive and must sum to one. `late_payment_gamma_shape` and `late_payment_gamma_scale_days` parameterise the late-payment delay draw.

| Parameter | `baseline` | `late_settlement` | `archive_stress` |
|---|---:|---:|---:|
| On-time probability | 0.65 | 0.42 | 0.65 |
| Late probability | 0.22 | 0.40 | 0.22 |
| Default probability | 0.13 | 0.18 | 0.13 |
| Archive uptime | 0.99 | 0.99 | 0.88 |
| Scenario evidence-retention cap (days) | 365 | 365 | 15 |
| Median adjudicator delay (days) | 7.0 | 7.0 | 12.0 |
| Lognormal adjudicator-delay sigma | 0.55 | 0.55 | 0.70 |
| Dispute merit probability | 0.65 | 0.65 | 0.65 |
| Late-payment Gamma shape | 2.0 | 2.3 | 2.0 |
| Late-payment Gamma scale (days) | 18.0 | 30.0 | 18.0 |

Interpretation:

- `baseline` is the reference payment mix with high archive uptime and a long retention cap.
- `late_settlement` changes the payment-state mix and lengthens the late-payment delay distribution; archive and adjudication settings remain at baseline values.
- `archive_stress` retains the baseline payment mix, but lowers archive uptime, caps evidence retention at 15 days, and increases both the median and dispersion of adjudicator delay.

These scenarios are designed stress cases, not probability distributions estimated from a receivables market.

## 6. Fixed model configuration

Unless a run manifest explicitly records an approved alternative, the benchmark uses the following shared configuration.

### 6.1 Lifecycle and time parameters

| Parameter | Default | Meaning |
|---|---:|---|
| Claims per replication | 5,000 | Synthetic claims in each scenario/seed/policy/layer replication. |
| Maturity range | 30–90 days, inclusive | Maturity day is sampled as a discrete uniform integer. |
| Operational validity after maturity | 30 days | Original expiry is maturity day + 30. |
| Renewal lead time | 14 days | Renewal decision/request is made this many days before original expiry. |
| Renewal extension | 60 days | One accepted renewal or successful prospective reinstatement adds this window. |
| Contestation window | 30 days | A filing is eligible only when its delay from the applicable expiry is at most 30 days. |
| Recovery SLA | 7 days | Threshold for the reported adjudication/upheld-within-SLA metrics. |
| Renewal success probability | 0.90 | Probability that a submitted renewal is accepted in the model. |
| Default expected-recovery weight | 0.35 | Weight applied to the default share in the issuer's expected-recovery proxy. |
| Direct-operation attempt probability | 0.25 | Probability of a direct alternate-path attempt after a policy denial. |
| Dispute filing delay | 1–45 days, inclusive | Discrete uniform delay after the applicable expiry; only delays up to 30 days are eligible. |

### 6.2 Policy evidence-retention horizons

| Policy | Policy horizon (days) |
|---|---:|
| Permanent | 730 |
| Hard Expiry | 45 |
| Renewable | 120 |
| Contestable Recovery | 365 |

For a given policy and scenario:

`effective_evidence_retention_days = min(policy_horizon_days, scenario_evidence_retention_cap_days)`

Evidence age is measured from the relevant operational-expiry transition (original expiry or renewed expiry), not from issuance or payment maturity.

### 6.3 Economic parameters

All amounts below are **relative model units**. They are not USD, gas, quoted prices, calibrated market amounts, or measured resource consumption.

| Parameter | Default | Meaning |
|---|---:|---|
| Median claim value | 10.0 | Median of the lognormal synthetic claim-value distribution. |
| Claim-value lognormal sigma | 0.80 | Dispersion of synthetic claim values. |
| Issuer value-capture share | 0.18 | Share used in the issuer renewal decision proxy. |
| Holder value-capture share | 0.20 | Share used in the holder contestation decision proxy. |
| Renewal fee | 0.40 | Relative cost of a submitted renewal request. |
| Renewal decision temperature | 0.25 | Logistic choice-proxy temperature for renewal. |
| Dispute fee | 0.45 | Relative cost of a filed contestation. |
| Dispute decision temperature | 0.50 | Logistic choice-proxy temperature for contestation. |
| Archive storage cost / claim / day | 0.00008 | Relative archive cost rate. |
| Evidence retrieval-attempt cost | 0.06 | Charged per filed retrieval request, including failed retrieval. |
| Adjudication fixed cost | 0.30 | Relative cost per adjudication that begins after successful retrieval. |
| Adjudication cost / day | 0.015 | Relative cost per adjudication-delay day. |
| Payment-delay cost / value-unit / day | 0.0015 | Relative delay cost for completed late payments. |
| Blocked-value exposure fraction | 0.35 | Fraction of face value used in the exposure proxy. |
| Issuer protocol-cost share | 0.60 | Share of protocol cost assigned to the issuer burden proxy. |

The claim-value draw is lognormal with median 10.0 and sigma 0.80. The issuer and holder decision rules are logistic utility proxies, not strategic equilibrium models.

## 7. Lifecycle and event semantics

The specification preserves the semantics implemented in `src/expiry_lab/simulation.py`:

1. A claim's payment state is sampled as on-time, late, or default. A default has no finite payment day in the current model.
2. On-time payment occurs on the maturity day. Late payment occurs on maturity day plus a positive integer delay derived from the scenario's Gamma draw.
3. The original operational expiry is maturity day + 30.
4. **Boundary convention:** an operation on the stated expiry day remains valid. Expiry blocks only operations strictly after that day.
5. A renewal decision is made 14 days before original expiry. The issuer/servicer sees only whether payment is outstanding at the request time; it is not allowed to condition on the future realised payment state.
6. A renewal request can be accepted with probability 0.90. An accepted renewal is effective only if the claim remains unpaid at the original expiry. It extends the operational window by 60 days once.
7. P3 contestation begins after the applicable expiry: the original expiry if no renewal became effective, otherwise the renewed expiry. Filing delay is drawn from days 1–45, but a filing is eligible only through day 30.
8. Filing propensity responds to expected evidence availability, expected merit, contestation fee, and expected delay cost. It is a logistic utility proxy.
9. Evidence is retrieved only if the filing age is within effective retention and the archive-uptime draw succeeds.
10. A dispute is upheld only after evidence retrieval and a successful merits draw. Adjudication starts only after successful retrieval; unavailable evidence incurs retrieval-attempt cost but is not counted as a completed adjudication.
11. A successful contestation restores an operational window prospectively from the adjudication decision for 60 days. It does not retroactively validate an earlier operation, reverse a finalised transfer, or create an automatic retry/resubmission.
12. A late operation denied by the policy may be accepted through a direct alternate path if an attempt occurs and the layer-specific bypass draw succeeds.

## 8. Benchmark run protocol

### 8.1 Main factorial experiment

| Dimension | Frozen benchmark levels |
|---|---|
| Scenario | 3: `baseline`, `late_settlement`, `archive_stress` |
| Policy | 4: P0–P3 in Section 3 |
| Enforcement layer | 4: system, contract, wallet, service |
| Seeds | 10: `20261119` through `20261128`, inclusive |
| Claims per replication | 5,000 |

Expected replication count: `3 × 4 × 4 × 10 = 480` rows in `outputs/default/replications.csv`.

The portfolio is generated once per scenario/seed and reused across every policy and enforcement-layer combination for that scenario/seed. This common-random-number design supports paired comparisons by reducing unrelated variation in claim values, payment states, agent heterogeneity, merits, archive uptime draws, and adjudication delays.

### 8.2 Archive-retention sensitivity experiment

| Dimension | Frozen benchmark levels |
|---|---|
| Scenario | `archive_stress` only |
| Policy | `contestable_recovery` (P3) only |
| Enforcement layer | 4: system, contract, wallet, service |
| Seeds | Same 10 seeds as the main experiment |
| Retention horizons | 0, 5, 10, 15, 20, 30, 45, 60 days |

Expected replication count: `8 × 4 × 10 = 320` rows in `outputs/default/retention_sensitivity_replications.csv`.

For each seed, the same synthetic portfolio is reused across every retention horizon and layer. Holder filing decisions may respond to the announced retention horizon; this is part of the model, not an accidental change in the portfolio.

The existing design admits filings only through day 30. Consequently, horizons above 30 days cannot increase filing eligibility or evidence retrieval in this design, although the archive-storage cost continues to rise. This is a structural feature of the current contestation window, not evidence of a universal 30-day optimum.

### 8.3 Smoke run

The stored smoke profile uses 1,000 claims, seeds `20261119` and `20261120`, the `baseline` scenario, all four policies and all four layers, and no retention sensitivity. It produces 32 replication rows. It is a quick execution check only and must not be used as the substantive benchmark or substituted for the default profile.

### 8.4 Randomness and provenance

- Population generation uses `numpy.random.default_rng(seed)`.
- The default benchmark uses the exact seed values listed above.
- The same generated portfolio is reused across policy/layer cells within each scenario/seed and across the retention sweep within each seed.
- Every benchmark run must preserve a `run_manifest.json` recording the claim count, seed values, scenario/policy/layer names, retention-sensitivity settings, complete model configuration, scenario assumptions, enforcement assumptions, Python version, and numerical-library versions.
- The supplied default manifest records Python `3.13.5`, NumPy `2.5.5`, pandas `3.1.1`, and Matplotlib `3.11.2`. `pyproject.toml` specifies lower bounds rather than a lockfile; therefore the manifest is required provenance, but the current project does not yet provide a fully locked environment.

## 9. Output contract

| Output | Expected rows | Unit of observation / contents |
|---|---:|---|
| `outputs/default/replications.csv` | 480 | One scenario × seed × policy × layer observation. |
| `outputs/default/summary.csv` | 48 | Mean and Monte Carlo sample SD by scenario × policy × layer. |
| `outputs/default/paired_contrasts.csv` | 288 | 3 scenarios × 4 layers × 4 policy contrasts × 6 metrics. |
| `outputs/default/retention_sensitivity_replications.csv` | 320 | One retention horizon × seed × layer observation for P3 in Archive Stress. |
| `outputs/default/retention_sensitivity_summary.csv` | 32 | Mean and sample SD by retention horizon × layer. |
| `outputs/default/run_manifest.json` | 1 manifest | Complete run configuration and software provenance. |
| `outputs/smoke/replications.csv` | 32 | Smoke-profile observations only. |
| `outputs/smoke/summary.csv` | 16 | Smoke-profile summaries only. |

The default output package also includes baseline cost/recovery and bypass plots, plus retention-sensitivity plots. Plots are descriptive views of the CSV outputs; they do not replace the tabular data or denominator definitions.

## 10. Metric dictionary

The following definitions govern interpretation. Unless otherwise stated, a rate is a ratio of the stated numerator and denominator. The implementation currently returns `0.0` when a denominator is zero; such a value means **no eligible observations**, not evidence of a zero event rate. Future result tables should expose denominator counts so that zero-denominator cases can be distinguished from observed zero rates.

### 10.1 Portfolio and payment-state metrics

| Metric | Numerator | Denominator | Interpretation |
|---|---|---|---|
| `on_time_payment_rate` | On-time claims | All claims | Share assigned the on-time payment state. |
| `late_payment_rate` | Late claims | All claims | Share assigned the late payment state. |
| `default_rate` | Default claims | All claims | Share assigned the default state. |
| `unpaid_at_expiry_rate` | Claims with payment day strictly after original expiry | All claims | Includes defaults and payments later than original expiry. |
| `settlement_completion_rate_all_claims` | On-time claims plus successful late settlements | All claims | Default claims are not completed in the current model. |

### 10.2 Renewal and recovery metrics

| Metric | Numerator | Denominator | Interpretation |
|---|---|---|---|
| `renewal_request_rate_at_window` | Renewal requests | Claims unpaid at the renewal-request day | Renewal take-up among claims eligible at the decision point. |
| `renewal_acceptance_rate_requests` | Accepted renewal requests | Renewal requests | Acceptance conditional on a request. |
| `renewal_effectiveness_rate_accepted` | Accepted renewals still effective at original expiry | Accepted renewal requests | Accepted requests that remain relevant because the claim is still unpaid at original expiry. |
| `recovery_path_rate_unpaid_at_original_expiry` | Claims with a modelled operational recovery path | Claims unpaid at original expiry | Path availability only; not debt recovery or payment. P0 counts an available path by construction. |
| `unpaid_without_recovery_path_rate` | Claims unpaid at original expiry and without a modelled path | Claims unpaid at original expiry | Complement of recovery-path availability under the same denominator. |

### 10.3 Contestation and evidence metrics

| Metric | Numerator | Denominator | Interpretation |
|---|---|---|---|
| `dispute_filing_rate_unpaid_at_relevant_expiry` | Filed disputes | Claims unpaid at the applicable expiry (original or renewed) | Filing propensity among claims that reach the relevant unpaid expiry. The current CSV does not separately export this denominator count. |
| `evidence_retrieval_rate_disputes` | Disputes with evidence retrieved | Filed disputes | Retrieval conditional on filing. |
| `dispute_upheld_rate_filed` | Disputes upheld after retrieval | Filed disputes | Upheld share of all filed disputes, including those without retrieved evidence in the denominator. |
| `adjudication_within_sla_rate_adjudicated` | Retrieved-evidence adjudications within 7 days | Adjudications that started after evidence retrieval | Timeliness conditional on adjudication starting. |
| `upheld_contestation_within_sla_rate_filed` | Upheld disputes resolved within 7 days of adjudication start | Filed disputes | Joint success-and-timeliness share among filings; not the SLA pass rate among adjudications. |
| `median_adjudication_latency_days` | Median sampled adjudicator delay | Retrieved-evidence adjudications | Median delay conditional on evidence retrieval. |

### 10.4 Late-operation and enforcement metrics

| Metric | Numerator | Denominator | Interpretation |
|---|---|---|---|
| `late_settlement_success_rate` | Successful late settlements, including late payments that occur on/before original expiry | All claims assigned the late-payment state | Not limited to post-expiry operations. |
| `policy_denied_late_operation_rate` | Late operations denied by policy before bypass | All late-payment claims | Denial share before applying alternate-path acceptance. |
| `late_settlement_block_rate` | Post-expiry late operations still blocked after bypass attempts | All late-payment claims | Actual block share after the modelled bypass mechanism. |
| `unauthorised_bypass_rate_direct_attempts` | Accepted bypass operations | Direct alternate-path attempts | Denominator is attempts, not all claims or all policy denials. |
| `mean_late_settlement_delay_days` | Sum of delay days for successful late settlements | Successful late settlements | Conditional mean; blocked late payments are excluded. |

For the current model and a non-empty late-payment group, successful late settlements plus actually blocked late operations partition the late-payment claims. A check of their rates should therefore sum to approximately 1.0, subject only to floating-point representation.

### 10.5 Exposure and cost metrics

| Metric | Definition | Interpretation |
|---|---|---|
| `blocked_late_payment_value_exposure_units` | Face value of actually blocked late operations × 0.35 | Exposure proxy, not realised loss or consumed resources. |
| `unpaid_without_path_value_exposure_units` | Face value of claims unpaid at original expiry with no modelled recovery path × 0.35 | Exposure proxy. |
| `combined_value_exposure_units` | Same exposure factor applied to the union of blocked-late and unpaid-without-path claim sets | The union prevents double-counting a claim present in both sets. |
| `combined_value_exposure_share_of_portfolio` | Combined exposure units ÷ total portfolio face value | Portfolio-normalised exposure proxy. |
| `resource_cost_per_claim_units` | Sum of modelled resource-cost components ÷ claim count | Relative units per synthetic claim, not money or actual protocol cost. |
| `issuer_private_cost_proxy_units` | Renewal cost + 0.60 × protocol cost | Partial issuer burden proxy. |
| `holder_private_burden_proxy_units` | Holder contestation cost + delay cost + combined value exposure | Mixed burden/exposure proxy, not a complete welfare or private-payoff model. |
| `archive_operator_cost_proxy_units` | Archive storage cost + evidence retrieval-attempt cost | Partial archive-operator cost proxy. |

### 10.6 Resource-cost ledger

The current implementation uses the following accounting rules:

- **Protocol cost:** `claims × setup_cost_per_claim + validation_count × validation_cost_per_operation`, where validation count is `claims + claims_unpaid_at_original_expiry + disputes_filed`.
- **Renewal cost:** number of renewal requests × renewal fee. The fee is charged per request, not only per accepted renewal.
- **Holder contestation cost:** number of filed disputes × dispute fee.
- **Archive storage cost:** `claims × effective_retention_days × storage_cost_per_claim_day`. The current model charges the full configured horizon for all claims, not observed bytes or only disputed claims.
- **Evidence retrieval cost:** number of filed disputes × retrieval-attempt cost. Failed retrieval attempts still incur this cost.
- **Adjudication cost:** fixed cost per successfully retrieved dispute plus adjudicator delay days × per-day adjudication cost. A dispute with unavailable evidence does not start adjudication.
- **Delay cost:** successful late-payment delay days × claim face value × delay-cost rate. Blocked payments are not included in this realised-completion delay component.

Value exposure is deliberately excluded from total resource cost. It is an exposure proxy and must not be added to the resource-cost total or described as a measured loss.

## 11. Summary statistics and uncertainty protocol

1. The default benchmark has 10 seed-level replications in every scenario/policy/layer cell.
2. `summary.csv` reports the arithmetic mean and sample standard deviation (`ddof=1`) across the 10 seeds for each scenario/policy/layer group. The seed column is not averaged as an outcome.
3. `paired_contrasts.csv` calculates each contrast within the same seed and enforcement layer. For each contrast metric it reports the number of seed pairs, mean paired difference, sample SD of paired differences, minimum, and maximum.
4. A paired difference is always `first_policy_metric - second_policy_metric`. A positive sign is favourable to the first policy only for metrics where higher is desirable. For resource cost and exposure, a negative sign is generally favourable.
5. The current benchmark reports no confidence intervals, p-values, significance tests, causal estimates, or out-of-sample forecasts. Ten seeds support descriptive Monte Carlo comparison only; they do not establish market-level uncertainty or broad external validity.
6. Monte Carlo variation across seeds is distinct from parameter uncertainty and structural uncertainty. The current one-factor retention sweep explores only a specified parameter range; it does not assign a probability distribution to that range.
7. Policy ranking must be discussed as a scenario- and layer-specific trade-off. No policy is declared optimal from the v0.1 results.

For any future confirmatory claim, seed count and stopping/precision criteria must be set before inspecting the corresponding results. A larger seed count must be recorded in the run manifest and presented as a separate benchmark profile; it must not silently overwrite the frozen v0.1 baseline.

## 12. Assumption provenance and change control

| Input class | Current status | Required treatment |
|---|---|---|
| Lifecycle rules and boundary semantics | Implemented model rules | Describe exactly; do not imply they are universal protocol or legal rules. |
| Scenario payment probabilities | Illustrative | Keep labelled synthetic until supported by a documented empirical source. |
| Archive uptime/retention | Illustrative | Do not attribute to a named provider or real archive. |
| Enforcement bypass probabilities | Illustrative threat-model parameters | Do not call them measured security rates or general layer rankings. |
| Relative costs and value-capture shares | Illustrative | Keep in relative units; do not convert to money without a defensible calibration method. |
| Agent decision functions | Logistic utility proxies | Do not call them rational equilibria or observed behaviour. |
| Random seeds and run settings | Recorded computational choices | Preserve in manifests and output files. |

Any change to a scenario, policy, layer, metric definition, denominator, random-number design, seed profile, or cost formula must be recorded as a benchmark change. Do not silently alter the v0.1 defaults while presenting the resulting run as the same benchmark.

## 13. Known limitations and items for later milestones

The following issues are explicit and must not be hidden by the specification:

- The model does not calibrate probabilities, costs, retention, layer bypass, or agent behaviour against observed data.
- The archive retrieval abstraction has no cryptographic integrity or data-availability mechanism.
- Claim risk, archive failure, agent behaviour, and adjudicator workload are not fully correlated.
- The cost ledger is not a complete welfare or stakeholder-incidence model; adjudicator payoff is not modelled.
- Policy evidence horizons, scenario caps, and the 30-day contestation window jointly determine whether retention changes can affect results.
- The model exports several event counts, but does not export every metric denominator as a separate field. In particular, the number of claims unpaid at the applicable (possibly renewed) expiry is not independently written to the replication CSV.
- A zero-denominator rate is currently encoded as `0.0`; consumers must not interpret it as an observed zero event rate.
- `pyproject.toml` sets minimum dependency versions but does not lock the complete environment. The run manifest records the environment used for the supplied results.
- The source snapshot supplied for this specification does not include the `tests/` directory. The existing local test suite must therefore be run on the working branch before the v0.2.0 stage is accepted; this document does not claim that tests passed.

Planned, separate research increments already identified in the research design include one-factor sweeps for archive uptime, renewal fees, contestation fees, and adjudication delay; measured implementation-stack costs; concurrent disputes and retry/resubmission; and correlated archive/adjudicator stress. These are not part of the v0.2.0 implementation scope.

## 14. v0.2.0 acceptance criteria

The specification stage is complete only when all of the following are true:

- [x] Every scenario, policy, layer, lifecycle default, and economic parameter in this document has been cross-checked against `src/expiry_lab/config.py` and the supplied run manifest.
- [x] The benchmark design reproduces the expected cardinalities: 480 main replications, 48 main summaries, 288 paired-contrast rows, 320 retention-sensitivity replications, and 32 retention-sensitivity summaries.
- [x] The output validator in `scripts/validate_v020_spec.py` passes against the checked-in outputs.
- [x] All relative Markdown links in the README and core research documents resolve.
- [x] The current local test suite is run on the v0.2.0 work branch and its actual result is recorded. No test result is inferred from this source snapshot.
- [x] Any discrepancy discovered during review is resolved explicitly or recorded as an open limitation; no baseline assumption is silently changed.
- [x] The simulator, `v0.1.0` tag, and existing baseline output files remain unchanged in this specification-only stage.

Passing this gate produces a reviewed specification milestone. It does not establish empirical validity, protocol security, or scientific novelty.
