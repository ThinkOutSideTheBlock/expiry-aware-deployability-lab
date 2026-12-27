# Expiry-Aware Deployability Lab for Tokenized Receivables

**Version:** 1.0.1 | **Status:** independent research simulation software

A reproducible research simulator for expiry-aware deployability in tokenized receivables. The project combines a seeded Monte Carlo model with a deterministic, event-driven model of servicing, payment, token enforcement, evidence archiving, adjudication, economic cost incidence, and evidence-retrieval failure handling.

This is an independent research prototype. It is not an official CIRCULA artefact, a production service, a legal decision system, or a live blockchain integration. The default probabilities, utility functions, costs, and network conditions are illustrative unless a source fixture is explicitly identified.

## Model scope

The model keeps three clocks separate:

1. **Payment maturity:** when the debtor is expected to pay.
2. **Operational validity:** the period in which a modeled token or ledger operation is permitted.
3. **Evidence availability:** the period in which supporting evidence remains retrievable from the modeled archive.

Operational expiry does not, within this model, extinguish the underlying debt or legal claim.

### Policy baselines

| ID | Policy | Rule |
|---|---|---|
| P0 | Permanent | No operational expiry. |
| P1 | Hard Expiry | Operations are rejected after expiry. |
| P2 | Renewable | An authorised renewal may extend operational validity. |
| P3 | Contestable Recovery | Renewal plus bounded, evidence-backed contestation and prospective recovery. |

These are comparison baselines, not claims of mechanism novelty.

### Enforcement placement

The stochastic benchmark compares system, contract, wallet, and service enforcement. Its bypass and cost values are assumptions for scenario analysis, not measured security rankings for a particular chain or product.

### Event-driven systems

The simulator keeps state ownership separate across five adapters:

- **Servicing** — operational lifecycle and contestation intake.
- **Payment** — payment requests and settlement facts.
- **Token enforcement** — operational permission, expiry, and prospective recovery.
- **Evidence archive** — evidence identity, version, stored bytes, and retention.
- **Adjudication** — evidence retrieval, verification, and modeled case outcomes.

A deterministic logical-day event queue and message transport model delayed, reordered, duplicated, and failed deliveries. `SCHEDULED` means a message was inserted into the queue; it does not mean the target handler has executed.

### Evidence integrity and retrieval

At claim issuance, the runtime records an evidence identity `(claim_id, evidence_id, evidence_version)` and a SHA-256 commitment over the exact supplied bytes. Adjudication recomputes the digest from returned bytes and checks the identity, version, and commitment before treating evidence as verified. Application retries use a stable logical request ID and a unique attempt ID for each attempt; transport retries remain separate.

Claim-issuance messages are recipient-scoped. Servicing, payment, and token enforcement receive only the fields needed for their local projections. The archive receives the evidence bytes and retention metadata; adjudication receives the evidence identity, version, and commitment, but not the artifact bytes. During retrieval, the archive returns the bytes only to adjudication for requester-side verification. This is a simulator data-flow boundary, not a production access-control guarantee.

Only verified evidence can authorize an evidence-dependent adjudication or prospective recovery. The default application retry policy is three attempts, a two-logical-day timeout, and backoffs of one and two days. The policy is configurable and recorded in the stage manifest.

SHA-256 equality demonstrates byte equality to a separately recorded commitment. It does **not** prove artifact authenticity, authorship, source identity, legal admissibility, or production security.

### Adversarial transport

The v0.7 matrix adds inclusive correlated outage windows alongside latency, duplication, independent delivery failures, and bounded transport retries. These are deterministic logical-day stress cases, not empirical network reliability estimates.

## Version history

| Version | Scope | Included evidence |
|---|---|---|
| v0.1.0 | Initial stochastic expiry/deployability model | Policy and enforcement comparisons, scenarios, and synthetic outputs. |
| v0.2.0 | Scenario and benchmark protocol | Frozen parameters, metrics, output schema, validator, and smoke profile. |
| v0.3.0 | Multi-system event simulator | Five system adapters, lifecycle/recovery semantics, reconciliation, and 3,840 matched claim traces. |
| v0.4.0 | Reference integration | Pinned Centrifuge v3.3.0 source fixtures, cancellation callbacks, partial fulfilment, and a source-to-model mapping audit. The mapping reports no direct business-state equivalence. |
| v0.5.0 | Economic cost incidence | Main factorial and sponsorship sensitivity; resource costs, fee transfers, payment-delay burden, wait disutility, and exposure remain separate. Agent decisions are logistic proxies, not equilibrium strategies. |
| v0.6.0 | Evidence integrity and retrieval recovery | Exact-byte commitments, version checks, bounded application retries, stale-response protection, and read-only reconciliation. |
| v0.7.0 | Adversarial delivery resilience | Six deterministic stress scenarios covering latency, duplicates, independent failures, correlated outages, and combined stress. |
| v0.8.0 | Conditional privacy stage | Skipped: no specific, testable privacy gap and defensible design were established. No privacy-preserving claim is made. |
| v1.0.0 | Integrated research software release | Consolidated package metadata, documentation, release checks, historical validation, stage manifests, and reproducible outputs. |
| v1.0.1 | Recipient-scoped evidence issuance patch | Recipient-specific claim payloads; evidence bytes sent only to the archive at issuance; regression coverage. |

The detailed scope and acceptance records are in [`docs/ROADMAP.md`](docs/ROADMAP.md) and the versioned documents under [`docs/`](docs/).

## Installation and quick start

Python 3.10 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Run the test suite and a benchmark:

```bash
pytest -q
expiry-lab --claims 5000 --seeds 10 --output outputs/default
```

Without installing the console script:

```bash
PYTHONPATH=src python -m expiry_lab.cli --claims 5000 --seeds 10 --output outputs/default
```

A smaller smoke profile is available:

```bash
expiry-lab --claims 1000 --seeds 2 --scenarios baseline \
  --skip-retention-sensitivity --output outputs/smoke
```

## Reproduce the v0.6 and v0.7 evidence

Run the evidence-retrieval scenarios and their validator:

```bash
python scripts/run_v060_evidence_recovery.py
python scripts/validate_v060_evidence_recovery.py
python scripts/validate_stage_manifest.py --stage v0.6.0
```

Run the adversarial transport matrix and its validator:

```bash
python scripts/run_v070_adversarial_matrix.py
python scripts/validate_v070_adversarial_matrix.py
python scripts/validate_stage_manifest.py --stage v0.7.0
```

The checked-in `run_manifest.json` files record the source commit, clean-tree state, Python environment, stage summary, and SHA-256 hashes of the raw CSV/JSON outputs. The validator checks the output byte counts, digests, and source-commit ancestry.

## Historical validation

The historical outputs are retained as versioned evidence. The validators below are intentionally run with the historical source assumptions appropriate to each stage.

```bash
# Generate the ignored local smoke profile required by the v0.2 validator.
expiry-lab --claims 1000 --seeds 2 --scenarios baseline \
  --skip-retention-sensitivity --output outputs/smoke
python scripts/validate_v020_spec.py

# Compare the v0.3 manifest's source hashes with the original Git blobs,
# rather than with shared files changed in later releases.
python scripts/validate_v030_matched_benchmark.py --historical-git

python scripts/validate_v040_cancellation_callbacks.py
python scripts/validate_v040_partial_fulfillment.py

# Generate and validate the mapping in a temporary directory so the
# committed historical v0.4 mapping outputs are not overwritten.
python scripts/validate_v040_reference_model_mapping.py \
  --output-dir /tmp/expiry-lab-v040-model-mapping
```

The v0.3 historical check requires the relevant Git history. The supplied Git bundle retains the required commits and tags.

## Outputs

- `outputs/default/` — stochastic benchmark replications, summaries, paired contrasts, sensitivity tables, charts, and run manifest.
- `outputs/v0.3.0-matched-benchmark/` — frozen multi-system matched trace set and manifest.
- `outputs/v0.4.0-reference-integration/` — pinned reference observations, fixture logs, traces, and mapping evidence.
- `outputs/v0.5.0-economic-incentive-evaluation/` — full economic factorial, paired contrasts, sponsorship sensitivity, diagnostics, report, and manifest.
- `outputs/v0.6.0/` — evidence retrieval scenario table, summary, and hashed stage manifest.
- `outputs/v0.7.0/` — adversarial transport matrix, summary, and hashed stage manifest.

`outputs/smoke/` is a local, ignored convenience output; it is not part of the frozen release evidence.

## Reproducibility and interpretation

- The stochastic benchmark uses seeded NumPy generators and common random numbers within declared scenario/seed/treatment groups.
- Scenario parameters, policies, and enforcement assumptions are centralized in the model configuration.
- The event simulator uses integer logical days and deterministic event ordering; it does not model sub-day or block-level timing.
- Transport outcomes and correlated outages are deterministic under the recorded seed and configuration.
- Economic decision probabilities are logistic utility proxies, not estimated preferences or equilibrium strategies.
- Reconciliation is diagnostic and read-only; it does not choose a canonical writer or repair divergent projections.

## Important limitations

1. The stochastic model is stylised and not an empirically calibrated forecast.
2. It does not model jurisdiction-specific law, creditor priority, insolvency, fraud, KYC/AML, custody, or production settlement rails.
3. It does not implement a production archive, live ledger node, smart contract, cryptographic signature, PKI, trusted timestamp, or key-management system.
4. SHA-256 verification is an integrity comparison against an issuance commitment, not proof of authenticity or admissibility.
5. The v0.4 reference work is a pinned source/observation audit. It does not establish behavioural conformance or live two-chain integration.
6. Correlated outages are deterministic time windows, not measured network availability or reliability distributions.
7. No privacy mechanism, zero-knowledge proof, consensus protocol, production security guarantee, regulatory-compliance claim, or protocol-novelty claim is included.

## Research documentation

- [`docs/RESEARCH_DESIGN.md`](docs/RESEARCH_DESIGN.md) — research framing and hypotheses.
- [`docs/SCENARIO_BENCHMARK_SPEC.md`](docs/SCENARIO_BENCHMARK_SPEC.md) — frozen scenario, parameter, and metric definitions.
- [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md) — model assumptions and units.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — system boundaries and event architecture.
- [`docs/REFERENCES.md`](docs/REFERENCES.md) — source provenance.
- [`docs/RELEASE.md`](docs/RELEASE.md) — build, verification, and bundle import instructions.

## Project structure

```text
.
├── docs/                 # Design, assumptions, acceptance, and release records
├── experiments/         # Pinned reference fixtures and experiment notes
├── outputs/              # Versioned benchmark outputs and manifests
├── scripts/              # Runners and validators
├── src/expiry_lab/       # Simulation, event engine, and system adapters
├── tests/                # Unit and integration regression tests
├── CHANGELOG.md
├── CITATION.cff
├── LICENSE
└── pyproject.toml
```

## Research integrity

Do not infer scientific novelty, production readiness, legal validity, real storage savings, regulatory compliance, or measured security rankings from this prototype. The purpose is to expose assumptions, compare controlled scenarios, preserve reproducible evidence, and provide a technically explicit base for further empirical work.
