# Expiry-Aware Deployability Lab for Tokenized Receivables

**Version:** 0.1.0 · **Status:** independent exploratory simulation prototype

A reproducible, scenario-based simulator for studying how operational expiry,
renewal, contestation, evidence retention, and enforcement placement affect the
deployability of tokenized receivables.

> This is an independent prototype, not an official CIRCULA artefact. It does
> not claim protocol novelty, legal validity, or measured performance on a live
> blockchain. All default probabilities and economic costs are illustrative.

## Why this problem

A tokenized receivable has more than one relevant clock:

1. **Payment maturity:** when the debtor is expected to pay.
2. **Operational validity:** how long a defined token/ledger operation remains
   valid.
3. **Evidence availability:** how long the information needed to audit or
   recover an operation remains retrievable.

The simulator keeps these concepts separate. Operational expiry does not,
within this model, extinguish the underlying debt or legal claim.

The use case is motivated by tokenized receivables workflows such as issuance,
investor settlement, maturity payment scheduling, default handling, and audit
trails. The model intentionally abstracts away the specifics of any one chain
or security-token framework.

## Research questions

- **RQ1 — Operational outcomes:** how do four expiry policies affect late
  settlement success and blocking, recovery-path availability, evidence
  retrieval, and upheld contestations? Recovery-path availability is reported
  separately from eventual payment completion.
- **RQ2 — Enforcement placement:** how do system, contract, wallet, and service
  checks trade off assumed bypass exposure against implementation cost?
- **RQ3 — Cost accounting:** how do renewal, contestation, archival,
  adjudication, and delay components contribute to total resource cost, and
  how do the modelled issuer, holder, and archive-operator burden proxies vary?
- **RQ4 — Robustness:** how do conclusions change under late-settlement and
  archive stress scenarios?

See [`docs/RESEARCH_DESIGN.md`](docs/RESEARCH_DESIGN.md) for the research
framing and hypotheses. The frozen scenario, parameter, metric, and benchmark
protocol is documented in [`docs/SCENARIO_BENCHMARK_SPEC.md`](docs/SCENARIO_BENCHMARK_SPEC.md).
The v0.2.0 exit gate is in [`docs/V0.2.0_ACCEPTANCE_CHECKLIST.md`](docs/V0.2.0_ACCEPTANCE_CHECKLIST.md).
The initial synthetic run is documented in [`docs/INITIAL_RESULTS.md`](docs/INITIAL_RESULTS.md),
and source provenance is recorded in [`docs/REFERENCES.md`](docs/REFERENCES.md).

## Model matrix

### Policy baselines

| ID | Policy | Rule |
|---|---|---|
| P0 | Permanent | No operational expiry |
| P1 | Hard Expiry | Operations are rejected after expiry |
| P2 | Renewable | An authorised renewal may extend operational validity |
| P3 | Contestable Recovery | Renewal plus bounded, evidence-backed contestation and recovery |

These are comparison baselines, not proposed novel mechanisms.

### Enforcement placement

| Layer | Modelled boundary | Stylised trade-off |
|---|---|---|
| System | Native ledger/system validation | Highest assumed integration cost, lowest bypass exposure |
| Contract | Smart-contract validation | Medium cost and low bypass exposure |
| Wallet | Wallet-side validation | Lower cost, alternate wallets/direct calls may bypass |
| Service | API/application validation | Lowest assumed cost, weakest boundary |

The bypass ordering is a sensitivity assumption, not a measured security
ranking for any specific chain or product.

### Scenarios

- `baseline`: reference payment mix, high archive availability, longer evidence
  retention.
- `late_settlement`: more late payments and longer payment delays.
- `archive_stress`: weaker archive availability, a 15-day post-expiry evidence-retention cap, and slower
  adjudication.

## Run locally

Python 3.10 or newer is required.

```bash
python scripts/validate_v020_spec.py  # Validate the frozen v0.2.0 benchmark artefacts
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\\Scripts\\activate
python -m pip install -e ".[dev]"

pytest
expiry-lab --claims 5000 --seeds 10 --output outputs/default
```

Without installing the console script:

```bash
PYTHONPATH=src python -m expiry_lab.cli --claims 5000 --seeds 10 --output outputs/default
```

A quick smoke run:

```bash
expiry-lab --claims 1000 --seeds 2 --scenarios baseline --skip-retention-sensitivity --output outputs/smoke
```

## Outputs

The runner writes:

- `outputs/default/replications.csv` — one row per scenario × seed × policy × layer;
- `outputs/default/summary.csv` — means and Monte Carlo standard deviations;
- `outputs/default/paired_contrasts.csv` — within-seed differences for pre-specified policy contrasts;
- `outputs/default/run_manifest.json` — exact run seeds, model parameters, scenario assumptions, layer assumptions, and library versions;
- `outputs/default/cost_recovery_tradeoff.png` — baseline cost/recovery trade-off;
- `outputs/default/bypass_by_layer.png` — baseline alternate-path acceptance rates;
- `outputs/default/retention_sensitivity_replications.csv` and
  `outputs/default/retention_sensitivity_summary.csv` — P3-only one-factor sweep under
  Archive Stress, with the same generated portfolio reused across retention
  horizons for each seed;
- `outputs/default/retention_sensitivity_recovery.png` and
  `outputs/default/retention_sensitivity_evidence.png` — recovery-path and evidence-
  retrieval response to the retention horizon;
- `outputs/default/retention_sensitivity_late_settlement.png` — late-settlement response
  by enforcement layer during the same retention sweep.

The replication CSV retains scenario, policy, enforcement layer, and random
seed. The manifest records the exact assumptions and software versions. Paired
contrasts reuse the same scenario/seed/layer observations rather than treating
independent policy runs as unrelated samples; they report mean, standard
deviation, minimum, and maximum paired differences, but no significance
claims.

## Reproducibility choices

- NumPy's `default_rng` is seeded for each replication.
- The same synthetic portfolio is reused across all policy/layer combinations
  within a scenario/seed pair (common random numbers).
- Scenario parameters, layer assumptions, and economic units are centralised in
  `src/expiry_lab/config.py`.
- The tests check seed reproducibility, prospective reinstatement, and selected
  semantic invariants.
- The retention sweep varies only the archive-retention cap in the Archive
  Stress scenario; holder decisions can respond to the announced horizon.

## Why Python-first (and no Solidity contract in v0.1)

The current research question is about deployment scenarios, incentive
responses, evidence availability, and economic trade-offs. A Solidity-only
state machine would shift the demonstration toward formal contract semantics
and overlap more with the system/WP2-WP3 side of the research agenda. A future
contract fixture should be added only to validate a clearly defined
contract-level assumption or obtain measured execution costs; it should not be
presented as a ledger-level expiry implementation.

## Important limitations

1. This is a stylised stochastic model, not a calibrated forecast.
2. It does not model jurisdiction-specific law, creditor priority, insolvency,
   fraud, KYC/AML, custody, or production settlement rails.
3. It does not implement cryptographic evidence, an archive protocol, a ledger
   node, or a smart contract.
4. The layer bypass values are illustrative parameters requiring a concrete
   threat model and measurements.
5. Agent decisions are logistic utility proxies, not equilibrium strategies.
6. One renewal extension is modelled; repeated renewals and concurrent disputes
   are future work.

Read [`docs/SCENARIO_BENCHMARK_SPEC.md`](docs/SCENARIO_BENCHMARK_SPEC.md) before interpreting any result; it records the default assumptions, denominators, and uncertainty limits.

## Project structure

```text
.
├── docs/
│   ├── INITIAL_RESULTS.md
│   ├── REFERENCES.md
│   ├── RESEARCH_DESIGN.md
│   ├── SCENARIO_BENCHMARK_SPEC.md
│   └── V0.2.0_ACCEPTANCE_CHECKLIST.md
├── outputs/
├── scripts/
│   └── validate_v020_spec.py
├── src/expiry_lab/
│   ├── config.py
│   ├── experiment.py
│   ├── population.py
│   ├── reporting.py
│   ├── sensitivity.py
│   └── simulation.py
└── tests/
```

## Research integrity

Do not claim scientific novelty, production readiness, real storage savings,
regulatory compliance, or a measured security ranking from this prototype.
Its purpose is to make assumptions explicit, compare controlled scenarios,
expose trade-offs, and create a defensible base for further empirical work.
