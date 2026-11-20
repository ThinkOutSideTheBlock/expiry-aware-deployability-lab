# Assumption register

**Status:** v0.1 illustrative assumptions; none is a measured market statistic.

| ID | Assumption | Default / location | Why it exists | Validation needed |
|---|---|---|---|---|
| A1 | Payment outcome mix | 65% on-time, 22% late, 13% default (`baseline`) | Creates on-time, late, and recovery cases | Calibrate from a clearly identified receivables dataset |
| A2 | Operational expiry | 30 days after maturity | Separates payment maturity from operation validity | Justify per use case / contract |
| A3 | Renewal extension | 60 days | Allows one post-expiry operational window | Validate against legal/operational workflow |
| A4 | Renewal quality | 90% acceptance conditional on request | Represents imperfect process/eligibility | Replace with observed or structured expert assumptions |
| A5 | Archive availability | 99% baseline; 88% stress | Models evidence service failures; retention is measured after operational expiry | Measure provider availability and retrieval failure |
| A6 | Evidence retention | 365 days baseline; 15 days stress | Tests bounded evidence persistence | Define evidence classes and retention rules; horizon is measured after operational expiry |
| A7 | Dispute merit | 65% | Represents uncertainty in the validity of a challenge | Establish evidence-grounded adjudication scenarios |
| A8 | Arbitration delay | Median 7 days baseline; 12 days stress | Models recovery latency | Measure process times or report as sensitivity only |
| A9 | Bypass risk by layer | 0.1%, 0.8%, 5.5%, 14% for system/contract/wallet/service | Encodes a stylised enforcement-boundary gradient | Threat-model and measure per implementation |
| A10 | Direct attempt probability | 25% of policy-denied operations | Models how often a blocked actor tries an alternate path | Measure from interaction patterns / threat model |
| A11 | Claim value distribution | Lognormal, median 10 relative units | Represents heterogeneous claim sizes | Use real distributions only with provenance and privacy review |
| A12 | Economic costs | Relative units in `config.py` | Permits stakeholder cost decomposition | Calibrate transaction, storage, labour, and delay costs |
| A13 | Agent decisions | Logistic response to private expected payoff | Captures heterogeneity without equilibrium solving | Compare with alternative behavioural rules |

Policy-specific archive-horizon parameters are 730 days for Permanent, 45
days for Hard Expiry, 120 days for Renewable, and 365 days for Contestable
Recovery. For finite-expiry policies, challenge-evidence age is measured from
the relevant operational-expiry transition. Permanent has no expiry transition;
its 730-day setting is an independent audit-archive horizon used only in the
illustrative storage-cost ledger. It is not an operational-validity period or a
model of permanent ledger-state persistence. The scenario-level archive cap
can shorten these horizons; Archive Stress caps them at 15 days.

The storage-cost term is charged for the full effective archive horizon for
every claim, even when no dispute is filed. Retrieval-attempt costs are charged
per filed dispute, including failed retrievals. These are gross resource-cost
proxies, not measured provider invoices. The holder burden proxy also includes
value exposure, which is a risk proxy rather than a consumed resource;
adjudication cost is reported separately and is not assigned to an adjudicator
private-payoff model.

The direct-operation attempt probability is 25% of policy-denied post-expiry
operations. Conditional bypass probabilities are specified separately for
each enforcement layer in `config.py`.

## Prohibited interpretations

Do not report these defaults as industry averages, legal standards, Hedera/EVM
measurements, or estimates of real-world exploit probability. They are inputs
for controlled what-if experiments. Any externally sourced replacement must
record source, date, jurisdiction, unit, transformation, and uncertainty.
