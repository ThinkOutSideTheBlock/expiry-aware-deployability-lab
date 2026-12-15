"""Contract-conditioned incentive-response proxies for v0.5.0.

The issuer and holder remain logistic decision proxies. This module does not
implement equilibrium, bargaining, mechanism adoption, or strategic agents.

All amounts are illustrative relative units, not calibrated market values.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, isfinite
from numbers import Integral, Real

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .accounting import (
    AllocationContract,
    contract_payer_shares,
    recovery_sponsorship_payer_shares,
)
from .config import ModelConfig, ScenarioConfig

FloatArray = NDArray[np.float64]

# This separate v0.5 parameter initially mirrors the legacy delay-cost rate.
# It is not an empirical calibration and does not modify the frozen base config.
DEFAULT_ADJUDICATION_WAIT_DISUTILITY_PER_VALUE_UNIT_DAY = 0.0015


@dataclass(frozen=True)
class IncentiveConfig:
    """Parameters used only by the v0.5 incentive-response model."""

    adjudication_wait_disutility_per_value_unit_day: float = (
        DEFAULT_ADJUDICATION_WAIT_DISUTILITY_PER_VALUE_UNIT_DAY
    )

    def validate(self) -> None:
        value = self.adjudication_wait_disutility_per_value_unit_day
        if isinstance(value, bool) or not isinstance(value, Real):
            raise TypeError("adjudication wait-disutility rate must be numeric")
        if not isfinite(float(value)) or value < 0:
            raise ValueError("adjudication wait-disutility rate must be finite and non-negative")


@dataclass(frozen=True)
class IssuerRenewalEvaluation:
    """Per-claim renewal decision components for one allocation contract."""

    contract: AllocationContract
    issuer_renewal_fee_share: float
    expected_recovery_probability: float
    gross_expected_benefit_units: FloatArray
    allocated_renewal_fee_units: float
    net_expected_benefit_units: FloatArray
    request_probability: FloatArray


@dataclass(frozen=True)
class HolderContestationEvaluation:
    """Per-claim contestation decision components for one allocation contract."""

    contract: AllocationContract | None
    holder_dispute_fee_share: float
    holder_retrieval_resource_cost_share: float
    holder_adjudication_resource_cost_share: float
    evidence_availability_probability: float
    expected_adjudication_delay_days: float
    gross_expected_benefit_units: FloatArray
    allocated_dispute_fee_units: float
    expected_retrieval_resource_cost_units: float
    expected_adjudication_resource_cost_units: float
    expected_adjudication_wait_disutility_units: FloatArray
    expected_total_marginal_cost_units: FloatArray
    net_expected_benefit_units: FloatArray
    contestation_probability: FloatArray


def _face_value_array(face_value_units: ArrayLike) -> FloatArray:
    """Convert claim values to a finite, strictly positive float array."""
    try:
        values = np.asarray(face_value_units, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError("face_value_units must contain numeric values") from exc

    if values.size == 0:
        raise ValueError("face_value_units cannot be empty")
    if not np.all(np.isfinite(values)):
        raise ValueError("face_value_units must contain only finite values")
    if np.any(values <= 0):
        raise ValueError("face_value_units must be strictly positive")
    return values


def _logistic(values: FloatArray) -> FloatArray:
    """Numerically stable logistic transform matching the legacy model."""
    clipped = np.clip(values, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def _selected_contract(
    contract: AllocationContract | str,
) -> AllocationContract:
    # Validate through the same public allocation source used by accounting.
    contract_payer_shares(contract)
    return AllocationContract(contract)


def evaluate_issuer_renewal(
    face_value_units: ArrayLike,
    contract: AllocationContract | str,
    scenario: ScenarioConfig,
    model_config: ModelConfig,
) -> IssuerRenewalEvaluation:
    """Evaluate issuer renewal probabilities under one payer-allocation contract.

    The issuer's gross benefit and information set are unchanged from v0.4.
    Only the issuer's allocated share of the renewal fee changes by contract.
    Protocol and storage costs remain sunk at the renewal decision time.
    """
    scenario.validate()
    model_config.validate()
    values = _face_value_array(face_value_units)
    selected = _selected_contract(contract)

    _, fee_shares = contract_payer_shares(selected)
    issuer_fee_share = fee_shares["renewal"][0]

    econ = model_config.economic
    expected_recovery_probability = min(
        1.0,
        scenario.p_late + model_config.default_expected_recovery_weight * scenario.p_default,
    )
    gross_benefit = (
        values
        * econ.issuer_value_capture_share
        * expected_recovery_probability
        * model_config.renewal_success_probability
    )
    allocated_fee = issuer_fee_share * econ.renewal_fee_units
    net_benefit = gross_benefit - allocated_fee

    probability = _logistic(net_benefit / econ.renewal_decision_temperature)

    return IssuerRenewalEvaluation(
        contract=selected,
        issuer_renewal_fee_share=float(issuer_fee_share),
        expected_recovery_probability=float(expected_recovery_probability),
        gross_expected_benefit_units=gross_benefit,
        allocated_renewal_fee_units=float(allocated_fee),
        net_expected_benefit_units=net_benefit,
        request_probability=probability,
    )


def expected_evidence_availability(
    scenario: ScenarioConfig,
    model_config: ModelConfig,
    effective_retention_days: int,
) -> float:
    """Return archive uptime times retention success among eligible filing delays.

    Filing delays are discrete uniform draws over the configured inclusive
    integer range. The denominator includes only delays within the
    contestation window. If that eligible set is empty, availability is zero.
    """
    scenario.validate()
    model_config.validate()

    if isinstance(effective_retention_days, bool) or not isinstance(
        effective_retention_days, Integral
    ):
        raise TypeError("effective_retention_days must be an integer")
    if effective_retention_days < 0:
        raise ValueError("effective_retention_days cannot be negative")

    possible_delays = np.arange(
        model_config.dispute_filing_delay_min_days,
        model_config.dispute_filing_delay_max_days + 1,
        dtype=np.int64,
    )
    eligible_delays = possible_delays[possible_delays <= model_config.contestation_window_days]

    if eligible_delays.size == 0:
        return 0.0

    retention_success = float(
        np.count_nonzero(eligible_delays <= effective_retention_days) / eligible_delays.size
    )
    return float(scenario.archive_uptime * retention_success)


def expected_lognormal_adjudication_delay_days(
    scenario: ScenarioConfig,
) -> float:
    """Return the arithmetic mean of the configured lognormal delay."""
    scenario.validate()
    return float(scenario.median_arbiter_delay_days * exp(scenario.arbiter_delay_sigma**2 / 2.0))


def evaluate_holder_contestation(
    face_value_units: ArrayLike,
    contract: AllocationContract | str | None,
    scenario: ScenarioConfig,
    model_config: ModelConfig,
    effective_retention_days: int,
    incentive_config: IncentiveConfig | None = None,
    *,
    issuer_recovery_sponsorship_share: float | None = None,
) -> HolderContestationEvaluation:
    """Evaluate holder contestation probabilities under one allocation contract.

    Retrieval-attempt cost is charged for every filed contestation. Expected
    adjudication resource cost and expected wait disutility are conditional on
    successful evidence retrieval. Wait disutility is decision-only and is
    never added to the ex-post resource ledger.
    """
    scenario.validate()
    model_config.validate()
    selected_incentive_config = incentive_config or IncentiveConfig()
    selected_incentive_config.validate()

    values = _face_value_array(face_value_units)

    if issuer_recovery_sponsorship_share is None:
        if contract is None:
            raise ValueError("A contract is required when theta is not supplied")
        selected = _selected_contract(contract)
        resource_shares, fee_shares = contract_payer_shares(selected)
    else:
        if contract is not None:
            raise ValueError("Pass contract=None when using the custom sponsorship share")
        selected = None
        resource_shares, fee_shares = recovery_sponsorship_payer_shares(
            issuer_recovery_sponsorship_share
        )

    evidence_probability = expected_evidence_availability(
        scenario=scenario,
        model_config=model_config,
        effective_retention_days=effective_retention_days,
    )
    expected_delay = expected_lognormal_adjudication_delay_days(scenario)

    holder_dispute_fee_share = fee_shares["dispute"][1]
    holder_retrieval_share = resource_shares["retrieval"][1]
    holder_adjudication_share = resource_shares["adjudication"][1]

    econ = model_config.economic
    gross_benefit = (
        values
        * econ.holder_value_capture_share
        * scenario.dispute_merit_probability
        * evidence_probability
    )

    allocated_dispute_fee = holder_dispute_fee_share * econ.dispute_fee_units

    # Retrieval is an attempted operation and incurs its cost even on failure.
    expected_retrieval_cost = holder_retrieval_share * econ.evidence_retrieval_cost_units

    # Adjudication starts only when evidence has been successfully retrieved.
    expected_adjudication_cost = (
        evidence_probability
        * holder_adjudication_share
        * (
            econ.adjudication_fixed_cost_units
            + expected_delay * econ.adjudication_cost_per_day_units
        )
    )

    # This is a separate decision disutility, not an ex-post resource cost.
    wait_disutility = (
        evidence_probability
        * values
        * expected_delay
        * selected_incentive_config.adjudication_wait_disutility_per_value_unit_day
    )

    total_marginal_cost = (
        allocated_dispute_fee
        + expected_retrieval_cost
        + expected_adjudication_cost
        + wait_disutility
    )
    net_benefit = gross_benefit - total_marginal_cost

    probability = _logistic(net_benefit / econ.dispute_decision_temperature)

    return HolderContestationEvaluation(
        contract=selected,
        holder_dispute_fee_share=float(holder_dispute_fee_share),
        holder_retrieval_resource_cost_share=float(holder_retrieval_share),
        holder_adjudication_resource_cost_share=float(holder_adjudication_share),
        evidence_availability_probability=evidence_probability,
        expected_adjudication_delay_days=expected_delay,
        gross_expected_benefit_units=gross_benefit,
        allocated_dispute_fee_units=float(allocated_dispute_fee),
        expected_retrieval_resource_cost_units=float(expected_retrieval_cost),
        expected_adjudication_resource_cost_units=float(expected_adjudication_cost),
        expected_adjudication_wait_disutility_units=wait_disutility,
        expected_total_marginal_cost_units=total_marginal_cost,
        net_expected_benefit_units=net_benefit,
        contestation_probability=probability,
    )


__all__ = [
    "DEFAULT_ADJUDICATION_WAIT_DISUTILITY_PER_VALUE_UNIT_DAY",
    "HolderContestationEvaluation",
    "IncentiveConfig",
    "IssuerRenewalEvaluation",
    "evaluate_holder_contestation",
    "evaluate_issuer_renewal",
    "expected_evidence_availability",
    "expected_lognormal_adjudication_delay_days",
]
