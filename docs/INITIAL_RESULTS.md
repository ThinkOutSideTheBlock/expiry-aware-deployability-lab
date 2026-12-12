# Initial simulation results — v0.1.0

**Status:** descriptive results from a synthetic model; not empirical findings,
forecasts, or estimates of real-world blockchain performance.

## Run design

The main experiment contains 480 policy/layer replications:

- 3 scenarios (`baseline`, `late_settlement`, `archive_stress`);
- 10 random seeds (20261119–20261128);
- 4 policy baselines;
- 4 enforcement layers;
- 5,000 synthetic claims per replication.

The Archive Stress retention sweep contains another 320 replications:
8 retention horizons × 10 seeds × 4 enforcement layers, using the
`contestable_recovery` policy. For each seed, the same generated portfolio is
reused across retention horizons and layers. Holder filing decisions respond
to the announced retention horizon, because expected evidence availability is
part of the agent's decision rule.

## Main policy comparison

The following values are means over the 10 seeds and four enforcement layers.
Costs are relative model units per claim, not money, gas, or observed resource
prices. The metric `recovery_path_rate` measures whether an authorised
operational route was opened for claims unpaid at expiry; it does not mean that
the underlying debt was recovered or paid.

| Scenario | Policy | Recovery-path rate | Late-payment operation success | Late-payment block rate | Evidence retrieval among filed disputes | Filed disputes upheld | Resource cost / claim | Value-exposure share |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | Permanent | 1.000 | 1.000 | 0.000 | — | — | 0.261 | 0.000 |
| Baseline | Hard Expiry | 0.000 | 0.504 | 0.496 | — | — | 0.115 | 0.084 |
| Baseline | Renewable | 0.524 | 0.744 | 0.256 | — | — | 0.261 | 0.028 |
| Baseline | Contestable Recovery | 0.670 | 0.775 | 0.225 | 0.990 | 0.644 | 0.377 | 0.021 |
| Late Settlement | Permanent | 1.000 | 1.000 | 0.000 | — | — | 0.672 | 0.000 |
| Late Settlement | Hard Expiry | 0.000 | 0.201 | 0.799 | — | — | 0.113 | 0.176 |
| Late Settlement | Renewable | 0.663 | 0.559 | 0.441 | — | — | 0.489 | 0.064 |
| Late Settlement | Contestable Recovery | 0.757 | 0.623 | 0.377 | 0.990 | 0.648 | 0.733 | 0.050 |
| Archive Stress | Permanent | 1.000 | 1.000 | 0.000 | — | — | 0.233 | 0.000 |
| Archive Stress | Hard Expiry | 0.000 | 0.504 | 0.496 | — | — | 0.113 | 0.084 |
| Archive Stress | Renewable | 0.524 | 0.744 | 0.256 | — | — | 0.252 | 0.028 |
| Archive Stress | Contestable Recovery | 0.564 | 0.753 | 0.247 | 0.447 | 0.289 | 0.302 | 0.026 |

`Permanent` achieves full late-operation completion by construction: it never
expires. This model does not price the unbounded state-persistence or security
consequences of that choice, so this result is not evidence that Permanent is
preferable in a deployed blockchain.

## Paired comparison: Contestable Recovery vs Renewable

Within each seed and enforcement layer, the paired difference is
`Contestable Recovery − Renewable`. Means across those paired observations are:

| Scenario | Δ recovery-path rate | Δ late-payment success | Δ resource cost / claim | Δ value-exposure share |
|---|---:|---:|---:|---:|
| Baseline | +0.1460 | +0.0314 | +0.1162 | −0.0070 |
| Late Settlement | +0.0938 | +0.0645 | +0.2449 | −0.0133 |
| Archive Stress | +0.0405 | +0.0092 | +0.0494 | −0.0021 |

The descriptive pattern is consistent with a trade-off in this model: the
contestable policy opens more operational paths and reduces the modelled
value-exposure proxy relative to Renewable, but increases resource costs. The
incremental late-payment success is small under Archive Stress, where only
44.7% of filed disputes retrieve evidence on average and 28.9% of filed disputes
are ultimately upheld. These are model outcomes conditional on synthetic
assumptions, not claims about any actual archive provider or receivables
market.

### Baseline cost composition

The resource-cost ledger decomposes baseline costs per synthetic claim as
follows. Amounts remain in relative model units.

| Cost component | Renewable | Contestable Recovery |
|---|---:|---:|
| Protocol setup and validation | 0.0702 | 0.0708 |
| Renewal requests | 0.0697 | 0.0697 |
| Holder contestation | 0.0000 | 0.0425 |
| Evidence storage | 0.0096 | 0.0292 |
| Evidence retrieval attempts | 0.0000 | 0.0057 |
| Adjudication | 0.0000 | 0.0395 |
| Payment delay | 0.1110 | 0.1194 |
| **Total resource cost** | **0.2606** | **0.3768** |

This makes the incremental burden traceable to the newly modelled contestation,
retention, retrieval, and adjudication components rather than presenting only
a single total-cost number. Value exposure is deliberately excluded from this
cost sum because it is a risk proxy, not a consumed resource.

## Retention sensitivity under Archive Stress

P3 was run with the archive-retention cap varied from 0 to 60 days. Values below
are means over layers and seeds.

| Retention cap (days) | Evidence retrieval rate | Upheld / filed dispute rate | Recovery-path rate | Upheld contestations within 7-day SLA / filed disputes | Resource cost / claim |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.000 | 0.000 | 0.524 | 0.000 | 0.264 |
| 5 | 0.144 | 0.097 | 0.533 | 0.019 | 0.274 |
| 10 | 0.273 | 0.180 | 0.544 | 0.042 | 0.286 |
| 15 | 0.447 | 0.289 | 0.564 | 0.065 | 0.302 |
| 20 | 0.592 | 0.383 | 0.587 | 0.083 | 0.316 |
| 30 | 0.887 | 0.573 | 0.643 | 0.126 | 0.346 |
| 45 | 0.887 | 0.573 | 0.643 | 0.126 | 0.347 |
| 60 | 0.887 | 0.573 | 0.643 | 0.126 | 0.348 |

The curve plateaus at 30 days in this particular design because the
contestation window accepts filings only through day 30 after expiry. Filing
delays are drawn up to day 45, but days 31–45 are outside the permitted window;
retention beyond 30 days therefore cannot make those filings eligible. This is
a structural feature of the current assumptions, not a universal retention
optimum.

## Enforcement-layer observation

For Contestable Recovery in the Baseline scenario, the observed mean
unauthorised-acceptance rate among direct alternate-path attempts was:

| Layer | Model input bypass probability | Direct attempts (pooled) | Accepted bypasses | Pooled observed rate |
|---|---:|---:|---:|---:|
| System | 0.001 | 620 | 1 | 0.0016 |
| Contract | 0.008 | 620 | 5 | 0.0081 |
| Wallet | 0.055 | 620 | 20 | 0.0323 |
| Service | 0.140 | 620 | 80 | 0.1290 |

The denominator is the number of simulated direct alternate-path attempts, not
all claims. Since P3 blocks fewer operations than Hard Expiry, its attempt
counts are smaller. In particular, only 20 wallet bypasses were observed in
620 attempts, so the realised rate is visibly noisy relative to its input.
The replication file retains attempt and bypass counts so this uncertainty is
inspectable. The intended ranking is an experiment parameter, not an empirical
security ranking. The layer only changes bypass acceptance and layer costs; it
does not change policy eligibility or the underlying recovery-path semantics.

## Interpretation limits

1. All data are synthetic; all probabilities, fees, costs, and enforcement
   parameters are illustrative assumptions.
2. There are only 10 seeds in the reported experiment. Results are descriptive;
   no p-values, confidence claims, causal estimates, or out-of-sample forecasts
   are reported.
3. Recovery-path availability is not actual debt recovery. Defaulted claims
   can have an operational path without producing a payment in this model.
4. `late_payment_success` only uses claims classified as late. Default cases
   are not part of that denominator.
5. Delay is averaged only over successful late-payment operations.
6. Exposure is a modelled value-risk proxy, not a resource cost, and is not
   added to total resource costs.
7. The model excludes legal enforceability, insolvency, fraud, collateral,
   production chain behaviour, cryptographic evidence, and measured storage
   savings.

The run artefacts and exact parameters are in [`../outputs/default/`](../outputs/default/),
including the [`run manifest`](../outputs/default/run_manifest.json). See
[`SCENARIO_BENCHMARK_SPEC.md`](SCENARIO_BENCHMARK_SPEC.md) for the frozen
parameter values, metric denominators, replication design, and interpretation limits.
