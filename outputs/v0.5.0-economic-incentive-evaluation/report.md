# v0.5.0 — Economic Incentive Evaluation

## Run profile and design

- Run profile: `full_main_factorial`
- Claims per replication: **5,000**
- Seeds: **30**
- Scenarios: `baseline`, `late_settlement`, `archive_stress`
- Policies: `permanent`, `hard_expiry`, `renewable`, `contestable_recovery`
- Enforcement layers: `system`, `contract`, `wallet`, `service`
- Main treatments: `legacy_v04_reference`, `M1`, `M2`, `M3`
- Sensitivity policy: `contestable_recovery`
- Issuer sponsorship grid: 0.0, 0.25, 0.5, 0.75, 1.0

M1 is activity-attributed, M2 is issuer-sponsored, and M3 uses equal sharing under
the specified v0.5 payer matrices. The legacy v0.4 reference is a descriptive bridge;
its historical decision path and historical outputs are not rewritten.

## Output dimensions

| Artifact | Expected rows | Actual rows |
|---|---:|---:|
| Main replications | 5760 | 5760 |
| Main summary | 192 | 192 |
| Paired contrasts | 768 | 768 |
| Sponsorship sensitivity replications | 1800 | 1800 |
| Sponsorship sensitivity summary | 60 | 60 |

## Primary metric coverage

The following ranges are the minimum and maximum of **cell-level means** across
the M1/M2/M3 scenario-policy-layer cells. They are descriptive ranges, not pooled
estimates and not a ranking.

| Metric | Interpretation | Cell-mean range |
|---|---|---:|
| `v050_renewal_request_rate_eligible` | Renewal request rate among eligible claims | 0.577858 to 0.83873 |
| `v050_contestation_filing_rate_eligible` | Contestation filing rate among eligible claims | 0.413934 to 0.864292 |
| `v050_evidence_retrieval_rate_filed` | Evidence retrieval rate among filed disputes | 0.431731 to 0.990429 |
| `v050_dispute_upheld_rate_filed` | Disputes upheld among filed disputes | 0.280698 to 0.642272 |
| `v050_recovery_path_rate_unpaid_at_original_expiry` | Recovery-path availability among claims unpaid at original expiry | 0 to 1 |
| `v050_operating_resource_cost_per_claim_units` | Operating resource cost per claim | 0.0249209 to 0.265286 |
| `v050_issuer_total_allocated_burden_units` | Issuer allocated burden | 62.3022 to 2614.86 |
| `v050_holder_total_allocated_burden_including_delay_units` | Holder allocated burden including realised payment delay | 158.139 to 3303.51 |

The complete stratified values, Monte Carlo standard errors, and intervals are in
`main_summary.csv`. Paired M2−M1 and M3−M1 contrasts for the eight pre-specified
metrics are in `main_paired_contrasts.csv`.

## Sponsorship sensitivity

The P3-only sponsorship sweep varies theta over the specified grid. Theta is the
issuer-paid share of dispute fees, evidence retrieval resources, and adjudication
resources. Protocol and storage resources and the renewal fee remain issuer-paid.
Payment-delay burden remains assigned to the holder. The residual share of the
theta-allocated recovery costs is borne by the holder.

All sensitivity outputs remain stratified by scenario and enforcement layer.
The sensitivity summary includes means, sample SDs, MCSEs, and Monte Carlo
intervals. No scenario or layer is collapsed into a single score.

## Accounting and interpretation

- Operating resource consumption and fee transfers are separate ledgers.
- Issuer and holder allocated burdens are shown separately.
- Realised payment-delay burden is kept separate from operating resources and
  fee transfers.
- Expected adjudication-wait disutility is a decision input; it is not added to
  the ex-post resource-cost ledger.
- Value exposure is reported separately from resource cost and fee transfers.
- `recovery_path_rate_unpaid_at_original_expiry` measures modelled path
  availability, not actual debt recovery.
- `operating_resource_cost_per_opened_recovery_path_units` is null when no path
  is opened; it is not cost per actual recovery.
- Legacy cost and burden fields are prefixed with `legacy_`.
- Cost values are illustrative relative synthetic units, not currency amounts.

## Monte Carlo uncertainty

The reported MCSE is the sample standard deviation across seed replications
divided by the square root of the number of valid replications. The 95% Monte
Carlo intervals use the normal approximation, mean ± 1.96 × MCSE. These describe
simulation uncertainty conditional on the specified synthetic model and
scenarios; they are not real-world confidence intervals.

## Validation

- Validation status: **PASS**
- Maximum absolute resource-allocation balance error:
  `2.27374e-13`
  (main) and
  `2.27374e-13`
  (sensitivity).
- Maximum absolute fee-transfer balance error:
  `0`
  (main) and
  `2.27374e-13`
  (sensitivity).
- Zero-denominator rate and zero-opened-path checks passed.
- All expected design cells and paired-contrast keys were present.

## Figures

- `figures/main_p3_payer_burdens_by_treatment.png`
- `figures/sensitivity_p3_payer_burdens_by_theta.png`
- `figures/sensitivity_p3_contestation_filing_rate_by_theta.png`
- `figures/sensitivity_p3_recovery_path_rate_by_theta.png`

The main payer-burden plot shows the P3 policy slice for M1/M2/M3. The sensitivity
plots show the P3 theta sweep. The CSV files retain the full factorial across
all policies and layers.

## Limitations

This is a synthetic scenario benchmark using logistic decision proxies. It does
not estimate mechanism adoption, Nash bargaining, equilibrium selection,
incentive compatibility, or causal effects in an observed population. No weighted cross-policy score or single aggregate winner is declared.

## Machine-readable artifacts

- `validation_summary.json`
- `run_manifest.json` — source fingerprints, configuration, environment, Git
  metadata, and SHA-256 hashes for all output artifacts other than the manifest
  itself.

## Results interpretation

### Paired treatment contrasts

The contrasts are target treatment minus M1 (activity-attributed). Each
estimable cell uses 30 matched seeds. For this analysis, zero-pair cells remain undefined; they
are not treated as zero effects and are not counted as intervals containing
zero.

| contrast | metric | estimable_cells | zero_pair_cells | interval_above_zero | interval_below_zero | valid_interval_includes_zero |
| --- | --- | --- | --- | --- | --- | --- |
| equal_shared_minus_activity_attributed | v050_contestation_filing_rate_eligible | 12 | 36 | 12 | 0 | 0 |
| equal_shared_minus_activity_attributed | v050_dispute_upheld_rate_filed | 12 | 36 | 0 | 0 | 12 |
| equal_shared_minus_activity_attributed | v050_evidence_retrieval_rate_filed | 12 | 36 | 0 | 0 | 12 |
| equal_shared_minus_activity_attributed | v050_holder_total_allocated_burden_including_delay_units | 48 | 0 | 48 | 0 | 0 |
| equal_shared_minus_activity_attributed | v050_issuer_total_allocated_burden_units | 48 | 0 | 0 | 48 | 0 |
| equal_shared_minus_activity_attributed | v050_operating_resource_cost_per_claim_units | 48 | 0 | 12 | 0 | 36 |
| equal_shared_minus_activity_attributed | v050_recovery_path_rate_unpaid_at_original_expiry | 48 | 0 | 24 | 0 | 24 |
| equal_shared_minus_activity_attributed | v050_renewal_request_rate_eligible | 24 | 24 | 24 | 0 | 0 |
| issuer_sponsored_minus_activity_attributed | v050_contestation_filing_rate_eligible | 12 | 36 | 12 | 0 | 0 |
| issuer_sponsored_minus_activity_attributed | v050_dispute_upheld_rate_filed | 12 | 36 | 0 | 0 | 12 |
| issuer_sponsored_minus_activity_attributed | v050_evidence_retrieval_rate_filed | 12 | 36 | 0 | 0 | 12 |
| issuer_sponsored_minus_activity_attributed | v050_holder_total_allocated_burden_including_delay_units | 48 | 0 | 0 | 12 | 36 |
| issuer_sponsored_minus_activity_attributed | v050_issuer_total_allocated_burden_units | 48 | 0 | 12 | 0 | 36 |
| issuer_sponsored_minus_activity_attributed | v050_operating_resource_cost_per_claim_units | 48 | 0 | 12 | 0 | 36 |
| issuer_sponsored_minus_activity_attributed | v050_recovery_path_rate_unpaid_at_original_expiry | 48 | 0 | 12 | 0 | 36 |
| issuer_sponsored_minus_activity_attributed | v050_renewal_request_rate_eligible | 24 | 24 | 0 | 0 | 24 |

For rate metrics, zero-pair cells arise where the underlying eligibility or
filing denominator is zero. In particular, filing, evidence-retrieval, and
upheld-dispute rates are only estimable in the `contestable_recovery` policy
cells. Renewal-request rates are undefined in policies without renewal
eligibility. The raw contrast file retains all 768 specified cells and their
valid-pair counts.

### Descriptive Pareto check

The check compares recovery-path availability (maximised), operating resource
cost per claim (minimised), issuer allocated burden (minimised), and holder
allocated burden including realised delay (minimised). It uses cell means,
without weights or a composite score.

- Cells assessed: **48**
- Cells with no treatment dominating both alternatives: **48**
- Pairwise dominance counts: `M1_dominates_M2` = 0, `M1_dominates_M3` = 0, `M2_dominates_M1` = 0, `M2_dominates_M3` = 0, `M3_dominates_M1` = 0, `M3_dominates_M2` = 0

This is an exploratory descriptive dominance check, not an inferential test.
It does not establish that the treatments are statistically equivalent.

### Treatment-level descriptive ranges

The averages below are unweighted averages of 48 scenario-policy-layer cell
means per treatment. They are not pooled claim-level estimates and should not
be interpreted as a ranking.

| allocation_treatment | metric | n_cells | cell_mean_min | cell_mean_max | unweighted_average_of_cell_means |
| --- | --- | --- | --- | --- | --- |
| M1 | v050_renewal_request_rate_eligible | 24 | 0.577858 | 0.741583 | 0.632433 |
| M1 | v050_contestation_filing_rate_eligible | 12 | 0.413934 | 0.597202 | 0.535188 |
| M1 | v050_evidence_retrieval_rate_filed | 12 | 0.432893 | 0.990429 | 0.803952 |
| M1 | v050_dispute_upheld_rate_filed | 12 | 0.281507 | 0.640342 | 0.519457 |
| M1 | v050_recovery_path_rate_unpaid_at_original_expiry | 48 | 0 | 1 | 0.550776 |
| M1 | v050_operating_resource_cost_per_claim_units | 48 | 0.0249209 | 0.233714 | 0.093189 |
| M1 | v050_issuer_total_allocated_burden_units | 48 | 124.605 | 1651.33 | 669.105 |
| M1 | v050_holder_total_allocated_burden_including_delay_units | 48 | 158.139 | 2892.92 | 945.422 |
| M2 | v050_renewal_request_rate_eligible | 24 | 0.577858 | 0.741583 | 0.632433 |
| M2 | v050_contestation_filing_rate_eligible | 12 | 0.725868 | 0.864292 | 0.818041 |
| M2 | v050_evidence_retrieval_rate_filed | 12 | 0.435245 | 0.990236 | 0.804404 |
| M2 | v050_dispute_upheld_rate_filed | 12 | 0.282073 | 0.642272 | 0.520563 |
| M2 | v050_recovery_path_rate_unpaid_at_original_expiry | 48 | 0 | 1 | 0.562862 |
| M2 | v050_operating_resource_cost_per_claim_units | 48 | 0.0249209 | 0.265286 | 0.0981362 |
| M2 | v050_issuer_total_allocated_burden_units | 48 | 124.605 | 2614.86 | 819.762 |
| M2 | v050_holder_total_allocated_burden_including_delay_units | 48 | 158.139 | 2892.92 | 851.098 |
| M3 | v050_renewal_request_rate_eligible | 24 | 0.717121 | 0.83873 | 0.757657 |
| M3 | v050_contestation_filing_rate_eligible | 12 | 0.581377 | 0.751859 | 0.694711 |
| M3 | v050_evidence_retrieval_rate_filed | 12 | 0.431731 | 0.990062 | 0.803283 |
| M3 | v050_dispute_upheld_rate_filed | 12 | 0.280698 | 0.641572 | 0.519417 |
| M3 | v050_recovery_path_rate_unpaid_at_original_expiry | 48 | 0 | 1 | 0.607816 |
| M3 | v050_operating_resource_cost_per_claim_units | 48 | 0.0249209 | 0.247312 | 0.095227 |
| M3 | v050_issuer_total_allocated_burden_units | 48 | 62.3023 | 1275.09 | 417.945 |
| M3 | v050_holder_total_allocated_burden_including_delay_units | 48 | 281.081 | 3303.51 | 1288.6 |

### Recovery-sponsorship sensitivity

The P3-only theta sweep changes the issuer-paid share of dispute fees, retrieval
resources, and adjudication resources. Protocol/storage and renewal payments
remain issuer-paid, while payment-delay burden remains assigned to the holder.

| metric | cells | monotone_increasing | monotone_decreasing | flat | non_monotone | endpoint_delta_min | endpoint_delta_max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v050_contestation_filing_rate_eligible | 12 | 12 | 0 | 0 | 0 | 0.266762 | 0.311934 |
| v050_holder_total_allocated_burden_including_delay_units | 12 | 0 | 12 | 0 | 0 | -608.808 | -186.298 |
| v050_issuer_total_allocated_burden_units | 12 | 12 | 0 | 0 | 0 | 339.295 | 963.528 |
| v050_operating_resource_cost_per_claim_units | 12 | 12 | 0 | 0 | 0 | 0.0116698 | 0.0315717 |
| v050_recovery_path_rate_unpaid_at_original_expiry | 12 | 12 | 0 | 0 | 0 | 0.0293974 | 0.066131 |

In this run all five monitored metrics are monotonic across the five theta
points in every scenario-layer cell. Increasing theta is associated with
higher holder contestation filing, higher modelled recovery-path availability,
higher operating resource cost, and higher issuer allocated burden, while
holder burden including delay falls. This is a model-conditional cost-incidence
and decision-response trade-off, not an empirical behavioural claim.

### Statistical and scope qualifications

- Monte Carlo intervals are conditional simulation-uncertainty summaries, not
  real-world confidence intervals.
- A zero-pair contrast is undefined, not evidence of no difference.
- The Pareto check uses raw cell means and does not incorporate interval
  uncertainty.
- The recovery-path metric measures modelled path availability, not actual
  debt recovery.
- All costs are illustrative relative synthetic units, not currency.
- No weighted cross-policy score or single aggregate winner is declared.

### Machine-readable interpretation artifacts

- `paired_contrast_diagnostics.csv`
- `pareto_cell_diagnostics.csv`
- `sponsorship_theta_monotonicity.csv`
- `treatment_metric_ranges.csv`
- `results_interpretation.json`
