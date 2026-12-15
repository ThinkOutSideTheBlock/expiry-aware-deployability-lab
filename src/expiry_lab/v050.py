"""Integrated v0.5.0 simulation and recovery-sponsorship sensitivity paths."""

from __future__ import annotations

from typing import Any

from .accounting import (
    AllocationContract,
    EconomicAccountingInputs,
    build_cost_incidence_ledger,
    build_sponsorship_cost_incidence_ledger,
    contract_payer_shares,
    recovery_sponsorship_payer_shares,
)
from .config import LayerConfig, ModelConfig, ScenarioConfig
from .incentives import (
    IncentiveConfig,
    evaluate_holder_contestation,
    evaluate_issuer_renewal,
)
from .population import Population
from .simulation import simulate


def _append_v050_metrics(
    result: dict[str, Any],
    incidence: dict[str, Any],
) -> dict[str, Any]:
    """Attach the common v0.5 accounting, rate, and exposure fields."""
    result.update({f"v050_{name}": value for name, value in incidence.items()})

    n_renewal_eligible = int(result["v050_renewal_decision_eligible_claims"])
    n_contestation_eligible = int(result["v050_contestation_decision_eligible_claims"])
    n_renewal_requests = int(result["n_renewal_requests"])
    n_disputes = int(result["n_disputes_filed"])
    n_retrieved = int(result["n_evidence_retrieved"])
    n_upheld = int(result["n_disputes_upheld"])
    n_unpaid_at_expiry = int(result["n_unpaid_at_expiry"])
    n_recovery_paths = int(result["v050_n_recovery_paths_opened"])

    result.update(
        {
            "v050_n_time_eligible_for_contestation": n_contestation_eligible,
            "v050_renewal_request_numerator": n_renewal_requests,
            "v050_renewal_request_denominator": n_renewal_eligible,
            "v050_renewal_request_rate_eligible": (
                n_renewal_requests / n_renewal_eligible if n_renewal_eligible else None
            ),
            "v050_contestation_filing_numerator": n_disputes,
            "v050_contestation_filing_denominator": n_contestation_eligible,
            "v050_contestation_filing_rate_eligible": (
                n_disputes / n_contestation_eligible if n_contestation_eligible else None
            ),
            "v050_evidence_retrieval_numerator": n_retrieved,
            "v050_evidence_retrieval_denominator": n_disputes,
            "v050_evidence_retrieval_rate_filed": (
                n_retrieved / n_disputes if n_disputes else None
            ),
            "v050_dispute_upheld_numerator": n_upheld,
            "v050_dispute_upheld_denominator": n_disputes,
            "v050_dispute_upheld_rate_filed": (n_upheld / n_disputes if n_disputes else None),
            "v050_recovery_path_numerator": n_recovery_paths,
            "v050_recovery_path_denominator": n_unpaid_at_expiry,
            "v050_recovery_path_rate_unpaid_at_original_expiry": (
                n_recovery_paths / n_unpaid_at_expiry if n_unpaid_at_expiry else None
            ),
            "v050_operating_resource_cost_per_opened_recovery_path_units": (
                float(incidence["operating_resource_consumption_units"]) / n_recovery_paths
                if n_recovery_paths
                else None
            ),
            "exposure_blocked_late_payment_value_units": (
                incidence["blocked_late_payment_value_exposure_units"]
            ),
            "exposure_unpaid_without_path_value_units": (
                incidence["unpaid_without_path_value_exposure_units"]
            ),
            "exposure_combined_value_units": (incidence["combined_value_exposure_units"]),
        }
    )
    return result


def simulate_v050(
    population: Population,
    policy: str,
    layer: LayerConfig,
    scenario: ScenarioConfig,
    config: ModelConfig,
    contract: AllocationContract | str,
    incentive_config: IncentiveConfig | None = None,
) -> dict[str, Any]:
    """Run one policy/layer/contract treatment on a fixed population."""
    if population.n == 0:
        raise ValueError("Population cannot be empty")
    if policy not in config.retention_days_by_policy:
        raise ValueError(f"Unknown policy: {policy}")

    try:
        selected_contract = AllocationContract(contract)
    except (TypeError, ValueError) as exc:
        valid = ", ".join(item.value for item in AllocationContract)
        raise ValueError(f"Unknown allocation contract {contract!r}; use {valid}") from exc

    selected_incentive_config = incentive_config or IncentiveConfig()
    resource_shares, fee_shares = contract_payer_shares(selected_contract)

    effective_retention_days = min(
        config.retention_days_by_policy[policy],
        scenario.evidence_retention_days,
    )

    issuer = evaluate_issuer_renewal(
        face_value_units=population.face_value_units,
        contract=selected_contract,
        scenario=scenario,
        model_config=config,
    )
    holder = evaluate_holder_contestation(
        face_value_units=population.face_value_units,
        contract=selected_contract,
        scenario=scenario,
        model_config=config,
        effective_retention_days=effective_retention_days,
        incentive_config=selected_incentive_config,
    )

    result = simulate(
        population=population,
        policy=policy,
        layer=layer,
        scenario=scenario,
        config=config,
        renewal_request_probability_override=issuer.request_probability,
        dispute_request_probability_override=holder.contestation_probability,
        expected_adjudication_wait_disutility_per_claim_units=(
            holder.expected_adjudication_wait_disutility_units
        ),
    )

    accounting_inputs = EconomicAccountingInputs.from_simulation_result(result)
    incidence = build_cost_incidence_ledger(
        accounting_inputs,
        selected_contract,
    )

    result.update(
        {
            "v050_allocation_contract": selected_contract.value,
            "v050_incentive_model": "logistic_decision_proxy",
            "v050_effective_evidence_retention_days": effective_retention_days,
            "v050_expected_evidence_availability_probability": (
                holder.evidence_availability_probability
            ),
            "v050_expected_adjudication_delay_days": (holder.expected_adjudication_delay_days),
            "v050_adjudication_delay_median_days": (scenario.median_arbiter_delay_days),
            "v050_adjudication_delay_lognormal_sigma": (scenario.arbiter_delay_sigma),
            "v050_adjudication_wait_disutility_rate_per_value_unit_day": (
                selected_incentive_config.adjudication_wait_disutility_per_value_unit_day
            ),
            "v050_issuer_renewal_fee_payer_share": fee_shares["renewal"][0],
            "v050_holder_dispute_fee_payer_share": fee_shares["dispute"][1],
            "v050_holder_retrieval_resource_payer_share": (resource_shares["retrieval"][1]),
            "v050_holder_adjudication_resource_payer_share": (resource_shares["adjudication"][1]),
        }
    )
    return _append_v050_metrics(result, incidence)


def simulate_v050_sponsorship(
    population: Population,
    policy: str,
    layer: LayerConfig,
    scenario: ScenarioConfig,
    config: ModelConfig,
    issuer_sponsorship_share: float,
    incentive_config: IncentiveConfig | None = None,
) -> dict[str, Any]:
    """Run one P3 issuer-recovery-sponsorship treatment on fixed exogenous data.

    Theta changes only dispute-fee, retrieval-resource, and
    adjudication-resource payer shares. Protocol, storage, and renewal remain
    issuer-paid; realised payment-delay burden remains holder-paid.
    """
    if policy != "contestable_recovery":
        raise ValueError("Recovery-sponsorship sensitivity requires policy='contestable_recovery'")
    if population.n == 0:
        raise ValueError("Population cannot be empty")

    resource_shares, fee_shares = recovery_sponsorship_payer_shares(issuer_sponsorship_share)
    selected_incentive_config = incentive_config or IncentiveConfig()

    # Renewal is 100% issuer-paid across the entire theta sweep.
    issuer = evaluate_issuer_renewal(
        face_value_units=population.face_value_units,
        contract=AllocationContract.M1,
        scenario=scenario,
        model_config=config,
    )
    effective_retention_days = min(
        config.retention_days_by_policy[policy],
        scenario.evidence_retention_days,
    )
    holder = evaluate_holder_contestation(
        face_value_units=population.face_value_units,
        contract=None,
        scenario=scenario,
        model_config=config,
        effective_retention_days=effective_retention_days,
        incentive_config=selected_incentive_config,
        issuer_recovery_sponsorship_share=issuer_sponsorship_share,
    )

    # No random values are generated; every theta uses this same Population.
    result = simulate(
        population=population,
        policy=policy,
        layer=layer,
        scenario=scenario,
        config=config,
        renewal_request_probability_override=issuer.request_probability,
        dispute_request_probability_override=holder.contestation_probability,
        expected_adjudication_wait_disutility_per_claim_units=(
            holder.expected_adjudication_wait_disutility_units
        ),
    )

    accounting_inputs = EconomicAccountingInputs.from_simulation_result(result)
    incidence = build_sponsorship_cost_incidence_ledger(
        accounting_inputs,
        issuer_sponsorship_share,
    )

    result.update(
        {
            "v050_allocation_contract": "recovery_sponsorship_sensitivity",
            "v050_incentive_model": "logistic_decision_proxy",
            "v050_issuer_recovery_sponsorship_share": float(issuer_sponsorship_share),
            "v050_effective_evidence_retention_days": effective_retention_days,
            "v050_expected_evidence_availability_probability": (
                holder.evidence_availability_probability
            ),
            "v050_expected_adjudication_delay_days": (holder.expected_adjudication_delay_days),
            "v050_adjudication_delay_median_days": (scenario.median_arbiter_delay_days),
            "v050_adjudication_delay_lognormal_sigma": (scenario.arbiter_delay_sigma),
            "v050_adjudication_wait_disutility_rate_per_value_unit_day": (
                selected_incentive_config.adjudication_wait_disutility_per_value_unit_day
            ),
            "v050_issuer_protocol_resource_payer_share": (resource_shares["protocol"][0]),
            "v050_holder_protocol_resource_payer_share": (resource_shares["protocol"][1]),
            "v050_issuer_storage_resource_payer_share": (resource_shares["storage"][0]),
            "v050_holder_storage_resource_payer_share": (resource_shares["storage"][1]),
            "v050_issuer_retrieval_resource_payer_share": (resource_shares["retrieval"][0]),
            "v050_holder_retrieval_resource_payer_share": (resource_shares["retrieval"][1]),
            "v050_issuer_adjudication_resource_payer_share": (resource_shares["adjudication"][0]),
            "v050_holder_adjudication_resource_payer_share": (resource_shares["adjudication"][1]),
            "v050_issuer_renewal_fee_payer_share": fee_shares["renewal"][0],
            "v050_holder_renewal_fee_payer_share": fee_shares["renewal"][1],
            "v050_issuer_dispute_fee_payer_share": fee_shares["dispute"][0],
            "v050_holder_dispute_fee_payer_share": fee_shares["dispute"][1],
        }
    )
    return _append_v050_metrics(result, incidence)


__all__ = [
    "simulate_v050",
    "simulate_v050_sponsorship",
]
