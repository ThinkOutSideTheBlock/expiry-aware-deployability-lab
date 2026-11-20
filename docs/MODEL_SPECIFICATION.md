# Model specification

## State variables

Each synthetic receivable has:

- issue day (normalised to day 0);
- payment maturity day;
- operational expiry day = maturity day + configured validity period;
- payment outcome: on-time, late, or default;
- face value in relative economic units;
- optional renewal request and renewal outcome;
- optional contestation, evidence retrieval, and adjudication outcome.

The due date and operational expiry are deliberately separate. A late or
unpaid receivable can remain a valid underlying payment claim even when an
operation against its token is no longer permitted.

## Policy semantics

| Policy | Before expiry | After expiry |
|---|---|---|
| Permanent | Operations remain valid | Operations remain valid |
| Hard Expiry | Operations remain valid | Operations are rejected |
| Renewable | Operations remain valid; issuer may request renewal | Valid only when an authorised renewal covers the operation date |
| Contestable Recovery | Same renewal path as Renewable | Holder may file a bounded challenge; evidence-backed successful adjudication can restore a new operational window |

Renewal is requested while the claim remains unpaid at the configured lead
time before the expiry boundary. The request is accepted according to an
explicit scenario probability. The first implementation models one renewal
extension per claim; repeated renewal cycles are outside scope. A renewal
request can become unnecessary if payment arrives before expiry; the request
fee remains incurred, but no effective extension is granted.

A contestation is filed after expiry and before the contestation deadline. For
finite-expiry policies, the evidence-retention clock starts at the relevant
operational-expiry transition; it is distinct from the claim issue date and
payment maturity. `Permanent` has no expiry transition, so its configured
archive horizon is an independent audit-retention assumption used in the
illustrative storage-cost ledger, not an expiry-triggered timer or a measure of
permanent ledger-state persistence. A challenge can be upheld only if (a) the
evidence is within the configured retention horizon,
(b) the archive is available, and (c) the merits draw passes the scenario
threshold. The restored window starts at adjudication resolution and lasts for
the configured renewal-extension period. A payment scheduled before the decision
is not treated as valid retroactively; a separate retry/resubmission mechanism
would be required to model completion after reinstatement.

**Reinstatement is prospective.** A successful challenge cannot retroactively
validate a payment operation that occurred before the adjudicator restored
operational validity. The model does not currently include a retry/resubmission
mechanism for a payment rejected before the decision; that is a limitation and
possible extension.

## Decision rules

Let \(V_i\) be claim value in relative units, let
\(\sigma(x)=1/(1+e^{-x})\), and let \(\tau_I,\tau_H>0\) be decision-temperature
parameters.

The issuer's renewal request probability is:

\[
P_i(\mathrm{renew}) =
\sigma\!\left(
\frac{V_i s_I p_R p_{\mathrm{renew}} - F_R}{\tau_I}
\right),
\]

where \(s_I\) is the issuer value-capture share, \(p_R\) is the scenario's
expected recovery prior, \(p_{\mathrm{renew}}\) is the assumed renewal
acceptance probability, and \(F_R\) is the renewal fee.

The holder's contestation probability is:

\[
P_i(\mathrm{contest}) =
\sigma\!\left(
\frac{V_i s_H p_M p_E - F_D - V_i d_A c_D}{\tau_H}
\right),
\]

where \(s_H\) is the holder value-capture share, \(p_M\) is the assumed
probability that the challenge has merit, \(p_E\) is expected evidence
availability (archive uptime multiplied by the probability of filing within the
retention horizon), \(F_D\) is the dispute fee, \(d_A\) is median adjudication
delay, and \(c_D\) is delay cost per value-unit-day. These are behavioural
proxies, not equilibrium strategies.

For a policy-denied operation, the assumed chance of acceptance after an
alternate-path attempt is the layer-specific bypass parameter \(b_l\). The
probability of making such a direct attempt is separately configured. Thus the
model distinguishes an actor's decision to try an alternate path from the
technical boundary's chance of failing to block it.

## Enforcement semantics

The enforcement layer does not change policy eligibility. It changes the
assumed risk that a prohibited operation is accepted through an alternate
interaction path:

- system: smallest bypass probability, highest integration cost;
- contract: low bypass probability and medium integration cost;
- wallet: greater bypass exposure due to alternate wallets/direct calls;
- service: greatest bypass exposure because a service/API gate may be avoided.

This ordering is an intentionally stylised experiment design. It must not be
presented as an empirical security ranking.

## Agent decision proxies

Issuer renewal probability is the logistic transform of expected renewal
option value minus the renewal fee. Holder contestation probability is the
logistic transform of expected recoverable value minus the dispute fee and
expected delay cost. This captures heterogeneous decisions around a payoff
threshold without claiming a game-theoretic equilibrium.

## Metric denominators

- `recovery_path_rate_unpaid_at_original_expiry`: claims for which an
authorised path (effective renewal or upheld contestation) was opened divided
by claims unpaid at the original operational expiry. It measures path
availability, not eventual payment completion.
- `renewal_effectiveness_rate_accepted`: accepted renewal requests that still
extend validity at the original expiry divided by accepted requests.
- `late_settlement_success_rate`: late-payment claims whose payment operation
completes under the policy or via a modelled bypass divided by all late
payment claims.
- `late_settlement_block_rate`: late-payment claims blocked by policy divided
by all late-payment claims.
- `evidence_retrieval_rate_disputes`: disputes with retrievable evidence divided
by filed disputes; failed retrieval attempts still incur a request cost.
- `dispute_upheld_rate_filed`: disputes upheld divided by filed disputes.
- `upheld_contestation_within_sla_rate_filed`: filed disputes that are upheld
  with an adjudication delay within the configured recovery SLA, divided by
  all filed disputes. This is an upheld adjudication, not proof of debt payment.
- `unauthorised_bypass_rate_direct_attempts`: prohibited operations accepted
  through an alternate path divided by direct attempts on prohibited operations.

All rate metrics use explicit denominators in the code. A zero-denominator
case is reported as zero and should be read alongside event counts in the
replication output.

## Cost-accounting boundaries

The storage-cost term is charged for the full effective archive horizon for
every claim, whether or not a dispute is filed. Retrieval-attempt cost is
charged per filed dispute, including failed retrievals. These are explicit
gross resource-cost assumptions, not measured provider invoices.

The issuer, holder, and archive-operator fields are partial burden proxies, not
a complete welfare or cost-incidence model. The holder proxy includes the
modelled value-exposure term, which is a risk proxy rather than a consumed
resource. Adjudication cost is reported as a separate resource-cost component;
it is not allocated to an adjudicator's private payoff. No net revenue or
strategic pricing model is specified for the archive operator or adjudicator.
