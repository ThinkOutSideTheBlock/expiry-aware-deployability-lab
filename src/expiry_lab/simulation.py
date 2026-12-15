"""Policy/layer evaluation for expiry-aware tokenized receivables.

The model is a transparent stochastic scenario model, not a protocol
specification or calibrated forecast. All probabilities and costs are explicit
assumptions in config.py.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import LayerConfig, ModelConfig, ScenarioConfig
from .population import Population


def _validated_probability_override(
    values: np.ndarray,
    n_claims: int,
    field_name: str,
) -> np.ndarray:
    """Validate a per-claim probability vector supplied by an external model."""
    try:
        result = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{field_name} must be a numeric array") from exc

    if result.shape != (n_claims,):
        raise ValueError(f"{field_name} must have shape ({n_claims},)")
    if not np.all(np.isfinite(result)) or np.any((result < 0.0) | (result > 1.0)):
        raise ValueError(f"{field_name} values must be finite and in [0, 1]")
    return result


def _validated_nonnegative_claim_vector(
    values: np.ndarray,
    n_claims: int,
    field_name: str,
) -> np.ndarray:
    """Validate a finite, non-negative per-claim vector."""
    try:
        result = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{field_name} must be a numeric array") from exc

    if result.shape != (n_claims,):
        raise ValueError(f"{field_name} must have shape ({n_claims},)")
    if not np.all(np.isfinite(result)) or np.any(result < 0.0):
        raise ValueError(f"{field_name} values must be finite and non-negative")
    return result


def _logistic(x: np.ndarray) -> np.ndarray:
    """Numerically stable logistic transform."""
    x = np.clip(x, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-x))


def _expected_retention_success(
    retention_days: int,
    filing_min_days: int,
    filing_max_days: int,
    contestation_window_days: int,
) -> float:
    """Exact retention probability under the model's discrete filing-delay draw."""
    possible_delays = np.arange(filing_min_days, filing_max_days + 1)
    eligible_delays = possible_delays[possible_delays <= contestation_window_days]
    if eligible_delays.size == 0:
        return 0.0
    return float(np.mean(eligible_delays <= retention_days))


def simulate(
    population: Population,
    policy: str,
    layer: LayerConfig,
    scenario: ScenarioConfig,
    config: ModelConfig,
    *,
    renewal_request_probability_override: np.ndarray | None = None,
    dispute_request_probability_override: np.ndarray | None = None,
    expected_adjudication_wait_disutility_per_claim_units: np.ndarray | None = None,
) -> dict[str, Any]:
    """Evaluate one policy/layer pair on a fixed synthetic population.

    Boundary convention: an operation on the stated expiry day is valid;
    expiry takes effect strictly after that day.

    The model keeps payment maturity, operational validity, and evidence
    retention separate. Operational expiry does not extinguish the underlying
    debt or legal claim. A successful contestation can restore an operational
    window, but cannot reverse a finalised payment.
    """
    if policy not in config.retention_days_by_policy:
        raise ValueError(f"Unknown policy: {policy}")
    if population.n == 0:
        raise ValueError("Population cannot be empty")

    n = population.n
    econ = config.economic

    has_renewal_override = renewal_request_probability_override is not None
    has_dispute_override = dispute_request_probability_override is not None
    if has_renewal_override != has_dispute_override:
        raise ValueError(
            "Renewal and dispute probability overrides must be supplied together"
        )
    v050_probability_mode = has_renewal_override

    if (
        expected_adjudication_wait_disutility_per_claim_units is not None
        and not v050_probability_mode
    ):
        raise ValueError(
            "Expected adjudication wait disutility requires v0.5 probability overrides"
        )

    renewal_probability_override = (
        _validated_probability_override(
            renewal_request_probability_override,
            n,
            "renewal_request_probability_override",
        )
        if has_renewal_override
        else None
    )
    dispute_probability_override = (
        _validated_probability_override(
            dispute_request_probability_override,
            n,
            "dispute_request_probability_override",
        )
        if has_dispute_override
        else None
    )
    expected_wait_disutility = (
        _validated_nonnegative_claim_vector(
            expected_adjudication_wait_disutility_per_claim_units,
            n,
            "expected_adjudication_wait_disutility_per_claim_units",
        )
        if expected_adjudication_wait_disutility_per_claim_units is not None
        else None
    )
    payment_state = population.payment_state
    on_time = payment_state == 0
    late = payment_state == 1
    defaulted = payment_state == 2

    payment_day = np.full(n, np.inf, dtype=np.float64)
    payment_day[on_time] = population.maturity_day[on_time]
    payment_day[late] = (
        population.maturity_day[late] + population.late_payment_delay_days[late]
    )

    expiry_day = population.maturity_day + config.operational_validity_after_maturity_days
    unpaid_at_expiry = payment_day > expiry_day
    late_payment_after_expiry = late & (payment_day > expiry_day)

    # Evidence retention is measured from the relevant operational-expiry
    # transition, not from issuance or payment maturity.
    policy_retention_days = config.retention_days_by_policy[policy]
    effective_retention_days = min(
        policy_retention_days, scenario.evidence_retention_days
    )

    # Issuer/servicer agent: decisions are made at the configured lead time.
    # The agent only sees whether payment is still outstanding at that time;
    # the model does not let it condition its request on future payment status.
    expected_recovery_probability = min(
        1.0,
        scenario.p_late + config.default_expected_recovery_weight * scenario.p_default,
    )
    renewal_expected_benefit = (
        population.face_value_units
        * econ.issuer_value_capture_share
        * expected_recovery_probability
        * config.renewal_success_probability
    )
    renewal_request_probability = _logistic(
        (renewal_expected_benefit - econ.renewal_fee_units)
        / max(econ.renewal_decision_temperature, 1e-9)
    )
    if renewal_probability_override is not None:
        renewal_request_probability = renewal_probability_override

    renewal_enabled = policy in {"renewable", "contestable_recovery"}
    renewal_request_day = expiry_day - config.renewal_lead_days
    unpaid_at_renewal_request = payment_day > renewal_request_day
    renewal_decision_eligible = unpaid_at_renewal_request & renewal_enabled
    renewal_requests = (
        unpaid_at_renewal_request
        & renewal_enabled
        & (population.issuer_decision_u < renewal_request_probability)
    )
    renewal_accepted = renewal_requests & (
        population.renewal_quality_u < config.renewal_success_probability
    )
    # A submitted renewal can become unnecessary if payment arrives before the
    # original expiry boundary. Only accepted renewals still unpaid at expiry
    # extend the operational window.
    renewal_effective = renewal_accepted & unpaid_at_expiry
    renewed_expiry_day = expiry_day + config.renewal_extension_days
    renewal_covers_payment = renewal_effective & (payment_day <= renewed_expiry_day)

    # A P3 holder may contest after the currently applicable operational window
    # ends: the original expiry if no renewal became effective, otherwise the
    # renewed expiry. Filing delay is sampled after that boundary.
    contestation_enabled = policy == "contestable_recovery"
    contest_start_day = np.where(renewal_effective, renewed_expiry_day, expiry_day)
    unpaid_at_relevant_expiry = payment_day > contest_start_day
    filing_day = contest_start_day + population.dispute_filing_delay_days
    filed_in_window = (
        population.dispute_filing_delay_days <= config.contestation_window_days
    )
    contestation_decision_eligible = (
        unpaid_at_relevant_expiry & contestation_enabled & filed_in_window
    )

    expected_retention_success = _expected_retention_success(
        retention_days=effective_retention_days,
        filing_min_days=config.dispute_filing_delay_min_days,
        filing_max_days=config.dispute_filing_delay_max_days,
        contestation_window_days=config.contestation_window_days,
    )
    expected_evidence_availability = scenario.archive_uptime * expected_retention_success
    dispute_expected_benefit = (
        population.face_value_units
        * econ.holder_value_capture_share
        * scenario.dispute_merit_probability
        * expected_evidence_availability
    )
    expected_delay_cost = (
        population.face_value_units
        * scenario.median_arbiter_delay_days
        * econ.delay_cost_per_value_unit_day
    )
    dispute_net_benefit = (
        dispute_expected_benefit - econ.dispute_fee_units - expected_delay_cost
    )
    dispute_request_probability = _logistic(
        dispute_net_benefit / max(econ.dispute_decision_temperature, 1e-9)
    )
    if dispute_probability_override is not None:
        dispute_request_probability = dispute_probability_override

    disputes_filed = (
        unpaid_at_relevant_expiry
        & contestation_enabled
        & filed_in_window
        & (population.holder_decision_u < dispute_request_probability)
    )

    evidence_age_after_expiry = filing_day - contest_start_day
    evidence_within_retention = evidence_age_after_expiry <= effective_retention_days
    evidence_retrieved = (
        disputes_filed
        & evidence_within_retention
        & (population.archive_uptime_u < scenario.archive_uptime)
    )
    dispute_upheld = (
        evidence_retrieved
        & (population.dispute_merit_u < scenario.dispute_merit_probability)
    )

    # The adjudicator only starts once evidence is retrievable. Failed retrieval
    # attempts incur an access-attempt cost but are not counted as arbitrations.
    resolution_day = np.full(n, np.inf, dtype=np.float64)
    resolution_day[evidence_retrieved] = (
        filing_day[evidence_retrieved] + population.arbiter_delay_days[evidence_retrieved]
    )
    reinstated_expiry_day = resolution_day + config.renewal_extension_days
    # Reinstatement is prospective: a decision cannot retroactively validate a
    # payment operation that occurred before the adjudicator restored validity.
    # A retry/resubmission mechanism is outside this model's scope.
    dispute_covers_payment = (
        dispute_upheld
        & (payment_day >= resolution_day)
        & (payment_day <= reinstated_expiry_day)
    )

    # P0 is the non-expiring baseline. P1 is hard expiry. P2 adds an authorised
    # renewal path. P3 adds a bounded, evidence-backed post-expiry challenge.
    if policy == "permanent":
        policy_valid_late = late_payment_after_expiry
        recovery_path_available = unpaid_at_expiry
    elif policy == "hard_expiry":
        policy_valid_late = np.zeros(n, dtype=bool)
        recovery_path_available = np.zeros(n, dtype=bool)
    elif policy == "renewable":
        policy_valid_late = renewal_covers_payment
        # This metric asks whether a path was opened at the original expiry,
        # not whether payment ultimately arrived before the renewed window closed.
        recovery_path_available = renewal_effective
    else:
        policy_valid_late = renewal_covers_payment | dispute_covers_payment
        recovery_path_available = renewal_effective | dispute_upheld

    # Enforcement layer changes only the chance that a policy-denied operation
    # is accepted through an alternate path. It does not alter policy semantics.
    policy_denied_late_operations = late_payment_after_expiry & (~policy_valid_late)
    direct_attempts = (
        policy_denied_late_operations
        & (population.direct_attempt_u < config.direct_operation_attempt_probability)
    )
    bypassed_operations = direct_attempts & (
        population.bypass_u < layer.bypass_probability
    )
    actually_blocked_late_operations = policy_denied_late_operations & (~bypassed_operations)

    successful_late_settlements = (
        late_payment_after_expiry & (policy_valid_late | bypassed_operations)
    ) | (late & (payment_day <= expiry_day))
    settlement_completed = on_time | successful_late_settlements

    # A payment operation is only counted when it occurs inside an authorised
    # window. A post-resolution retry is not simulated; therefore no earlier
    # attempted/blocked operation is shifted forward or retrospectively revived.
    completion_day = payment_day.copy()
    completed_late_mask = settlement_completed & late
    completed_payment_late_days = (
        completion_day[completed_late_mask]
        - population.maturity_day[completed_late_mask]
    )
    completed_payment_late_days = np.maximum(completed_payment_late_days, 0.0)

    n_late = int(late.sum())
    n_unpaid_at_expiry = int(unpaid_at_expiry.sum())
    n_unpaid_at_renewal_request = int(unpaid_at_renewal_request.sum())
    n_renewal_requests = int(renewal_requests.sum())
    n_renewals_accepted = int(renewal_accepted.sum())
    n_renewals_effective = int(renewal_effective.sum())
    n_disputes = int(disputes_filed.sum())
    n_evidence_retrieved = int(evidence_retrieved.sum())
    n_upheld = int(dispute_upheld.sum())
    n_policy_denied_late = int(policy_denied_late_operations.sum())
    n_blocked_late = int(actually_blocked_late_operations.sum())
    n_bypassed = int(bypassed_operations.sum())
    n_late_success = int(successful_late_settlements.sum())

    unpaid_without_recovery_path = unpaid_at_expiry & (~recovery_path_available)

    # Cost ledger. Units are relative and deliberately not labelled as money.
    n_validations = n + n_unpaid_at_expiry + n_disputes
    protocol_cost = (
        n * layer.setup_cost_per_claim
        + n_validations * layer.validation_cost_per_operation
    )
    renewal_cost = n_renewal_requests * econ.renewal_fee_units
    holder_contestation_cost = n_disputes * econ.dispute_fee_units
    archive_storage_cost = (
        n * effective_retention_days * econ.archive_storage_cost_per_claim_day
    )
    # A retrieval request consumes resources even when the evidence is absent.
    evidence_retrieval_cost = n_disputes * econ.evidence_retrieval_cost_units
    adjudication_cost = (
        n_evidence_retrieved * econ.adjudication_fixed_cost_units
        + float(population.arbiter_delay_days[evidence_retrieved].sum())
        * econ.adjudication_cost_per_day_units
    )
    delay_cost = float(
        (
            completed_payment_late_days
            * population.face_value_units[completed_late_mask]
            * econ.delay_cost_per_value_unit_day
        ).sum()
    )

    blocked_late_payment_value_exposure = float(
        (
            population.face_value_units[actually_blocked_late_operations]
            * econ.blocked_value_exposure_fraction
        ).sum()
    )
    unpaid_without_path_value_exposure = float(
        (
            population.face_value_units[unpaid_without_recovery_path]
            * econ.blocked_value_exposure_fraction
        ).sum()
    )
    combined_exposure_mask = actually_blocked_late_operations | unpaid_without_recovery_path
    combined_value_exposure = float(
        (
            population.face_value_units[combined_exposure_mask]
            * econ.blocked_value_exposure_fraction
        ).sum()
    )

    total_resource_cost = (
        protocol_cost
        + renewal_cost
        + holder_contestation_cost
        + archive_storage_cost
        + evidence_retrieval_cost
        + adjudication_cost
        + delay_cost
    )

    adjudication_latency = population.arbiter_delay_days[evidence_retrieved]
    adjudication_within_sla = evidence_retrieved & (
        population.arbiter_delay_days <= config.recovery_sla_days
    )
    upheld_within_sla = dispute_upheld & (
        population.arbiter_delay_days <= config.recovery_sla_days
    )

    denominator_late = max(n_late, 1)
    denominator_unpaid = max(n_unpaid_at_expiry, 1)
    denominator_unpaid_at_request = max(n_unpaid_at_renewal_request, 1)
    denominator_disputes = max(n_disputes, 1)
    denominator_attempts = max(int(direct_attempts.sum()), 1)
    denominator_portfolio_value = max(float(population.face_value_units.sum()), 1e-12)

    result = {
        "scenario": scenario.name,
        "policy": policy,
        "layer": layer.name,
        "n_claims": n,
        "n_late_payment_claims": n_late,
        "n_unpaid_at_renewal_request": n_unpaid_at_renewal_request,
        "n_unpaid_at_expiry": n_unpaid_at_expiry,
        "n_renewal_requests": n_renewal_requests,
        "n_renewals_accepted": n_renewals_accepted,
        "n_renewals_effective": n_renewals_effective,
        "n_disputes_filed": n_disputes,
        "n_evidence_retrieved": n_evidence_retrieved,
        "n_disputes_upheld": n_upheld,
        "n_policy_denied_late_operations": n_policy_denied_late,
        "n_direct_operation_attempts": int(direct_attempts.sum()),
        "n_actually_blocked_late_operations": n_blocked_late,
        "n_bypassed_operations": n_bypassed,
        "on_time_payment_rate": float(on_time.mean()),
        "late_payment_rate": float(late.mean()),
        "default_rate": float(defaulted.mean()),
        "unpaid_at_expiry_rate": n_unpaid_at_expiry / n,
        "renewal_request_rate_at_window": n_renewal_requests / denominator_unpaid_at_request,
        "renewal_acceptance_rate_requests": (
            n_renewals_accepted / max(n_renewal_requests, 1)
        ),
        "renewal_effectiveness_rate_accepted": (
            n_renewals_effective / max(n_renewals_accepted, 1)
        ),
        "dispute_filing_rate_unpaid_at_relevant_expiry": (
            n_disputes / max(int(unpaid_at_relevant_expiry.sum()), 1)
        ),
        "evidence_retrieval_rate_disputes": (
            n_evidence_retrieved / denominator_disputes if n_disputes else 0.0
        ),
        "dispute_upheld_rate_filed": (
            n_upheld / denominator_disputes if n_disputes else 0.0
        ),
        "recovery_path_rate_unpaid_at_original_expiry": (
            float(recovery_path_available.sum()) / denominator_unpaid
        ),
        "unpaid_without_recovery_path_rate": (
            float(unpaid_without_recovery_path.sum()) / denominator_unpaid
        ),
        "late_settlement_success_rate": n_late_success / denominator_late,
        "policy_denied_late_operation_rate": n_policy_denied_late / denominator_late,
        "late_settlement_block_rate": n_blocked_late / denominator_late,
        "unauthorised_bypass_rate_direct_attempts": (
            n_bypassed / denominator_attempts if direct_attempts.any() else 0.0
        ),
        "settlement_completion_rate_all_claims": float(settlement_completed.mean()),
        "mean_late_settlement_delay_days": (
            float(completed_payment_late_days.mean())
            if completed_payment_late_days.size
            else 0.0
        ),
        "median_adjudication_latency_days": (
            float(np.median(adjudication_latency)) if adjudication_latency.size else 0.0
        ),
        "adjudication_within_sla_rate_adjudicated": (
            float(adjudication_within_sla.sum()) / max(n_evidence_retrieved, 1)
            if n_evidence_retrieved
            else 0.0
        ),
        "upheld_contestation_within_sla_rate_filed": (
            float(upheld_within_sla.sum()) / denominator_disputes if n_disputes else 0.0
        ),
        "blocked_late_payment_value_exposure_units": blocked_late_payment_value_exposure,
        "unpaid_without_path_value_exposure_units": unpaid_without_path_value_exposure,
        "combined_value_exposure_units": combined_value_exposure,
        "combined_value_exposure_share_of_portfolio": (
            combined_value_exposure / denominator_portfolio_value
        ),
        "effective_evidence_retention_days": effective_retention_days,
        "protocol_cost_units": protocol_cost,
        "renewal_cost_units": renewal_cost,
        "holder_contestation_cost_units": holder_contestation_cost,
        "archive_storage_cost_units": archive_storage_cost,
        "evidence_retrieval_cost_units": evidence_retrieval_cost,
        "adjudication_cost_units": adjudication_cost,
        "delay_cost_units": delay_cost,
        "total_resource_cost_units": total_resource_cost,
        "resource_cost_per_claim_units": total_resource_cost / n,
        "issuer_private_cost_proxy_units": (
            renewal_cost + protocol_cost * econ.issuer_protocol_cost_share
        ),
        "holder_private_burden_proxy_units": (
            holder_contestation_cost + delay_cost + combined_value_exposure
        ),
        "archive_operator_cost_proxy_units": (
            archive_storage_cost + evidence_retrieval_cost
        ),
    }

    if v050_probability_mode:
        n_renewal_decision_eligible = int(renewal_decision_eligible.sum())
        n_contestation_decision_eligible = int(contestation_decision_eligible.sum())

        result.update(
            {
                "v050_renewal_decision_eligible_claims": (
                    n_renewal_decision_eligible
                ),
                "v050_renewal_decision_probability_sum_eligible": float(
                    renewal_request_probability[renewal_decision_eligible].sum()
                ),
                "v050_renewal_decision_probability_mean_eligible": (
                    float(
                        renewal_request_probability[
                            renewal_decision_eligible
                        ].mean()
                    )
                    if n_renewal_decision_eligible
                    else None
                ),
                "v050_renewal_request_rate_eligible": (
                    n_renewal_requests / n_renewal_decision_eligible
                    if n_renewal_decision_eligible
                    else None
                ),
                "v050_contestation_decision_eligible_claims": (
                    n_contestation_decision_eligible
                ),
                "v050_contestation_decision_probability_sum_eligible": float(
                    dispute_request_probability[
                        contestation_decision_eligible
                    ].sum()
                ),
                "v050_contestation_decision_probability_mean_eligible": (
                    float(
                        dispute_request_probability[
                            contestation_decision_eligible
                        ].mean()
                    )
                    if n_contestation_decision_eligible
                    else None
                ),
                "v050_contestation_filing_rate_eligible": (
                    n_disputes / n_contestation_decision_eligible
                    if n_contestation_decision_eligible
                    else None
                ),
            }
        )

        if expected_wait_disutility is not None:
            wait_total = float(
                expected_wait_disutility[contestation_decision_eligible].sum()
            )
            result.update(
                {
                    "v050_expected_adjudication_wait_disutility_total_units": (
                        wait_total
                    ),
                    "v050_expected_adjudication_wait_disutility_mean_per_eligible_claim_units": (
                        wait_total / n_contestation_decision_eligible
                        if n_contestation_decision_eligible
                        else None
                    ),
                }
            )

    if v050_probability_mode:
        result["v050_n_recovery_paths_opened"] = int(
            recovery_path_available.sum()
        )

    return result
