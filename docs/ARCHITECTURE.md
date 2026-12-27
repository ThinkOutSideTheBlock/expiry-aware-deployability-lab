# Architecture

The prototype has six separated responsibilities:

```mermaid
flowchart TD
    A[Scenario configuration] --> B[Population generator]
    B --> C[Issuer and holder decision proxies]
    C --> D[Policy semantics engine]
    D --> E[Enforcement boundary model]
    E --> F[Outcome and stakeholder cost ledger]
    F --> G[Paired Monte Carlo runner]
    G --> H[CSV summaries and figures]
    I[Assumption register] -. constrains .-> A
    J[Semantic invariants / tests] -. validate .-> D
```

## Module responsibilities

| Module | Responsibility |
|---|---|
| `config.py` | Scenario, layer, timing, retention, and economic assumptions |
| `population.py` | Reproducible exogenous claims and heterogeneous agent draws |
| `simulation.py` | Event timing, policy eligibility, evidence, adjudication, bypass, and costs |
| `experiment.py` | Paired policy/layer/scenario replications with common random numbers |
| `sensitivity.py` | One-factor evidence-retention sweep under Archive Stress |
| `reporting.py` | CSV exports, paired contrasts, and diagnostic figures |
| `cli.py` | Reproducible command-line entry point and run manifest |

## Design boundaries

- The simulator is not connected to Hedera, Ethereum, ATS, or Factora.
- The enforcement layer is abstract; no chain-specific security guarantee is claimed.
- The cost ledger uses relative units; no gas or currency conversion is implied.
- Deterministic model rules and stochastic agent/environment assumptions remain separate.
- Contestation reinstatement is prospective; the model does not backdate
  validity or silently retry an earlier rejected payment.
- The project is Python-first by design: the current question is deployment
  scenario and economic evaluation. A chain-specific Solidity fixture would be
  a separate later validation task, not a substitute for the policy model.

## Claim-issuance data boundaries

Claim-issuance payloads are constructed separately for each receiving subsystem.

| Recipient | Issuance fields | Evidence bytes |
|---|---|---|
| Servicing | Due day, operational expiry, and amount | Not sent |
| Payment | Due day and amount | Not sent |
| Token enforcement | Operational expiry | Not sent |
| Evidence archive | Evidence ID, version, SHA-256 commitment, exact bytes, and retention metadata | Stored here |
| Adjudication | Evidence ID, version, and SHA-256 commitment | Not sent at issuance |

When a retrieval request is processed, the archive returns the artifact bytes to adjudication for independent digest verification. These boundaries limit unnecessary payload propagation inside the simulator; they are not production access controls, encryption, or a confidentiality guarantee.
