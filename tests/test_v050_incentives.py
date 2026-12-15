"""Tests for the v0.5.0 contract-conditioned incentive engine."""

from __future__ import annotations

from dataclasses import fields, replace
from math import exp

import numpy as np
import pytest

from expiry_lab.accounting import AllocationContract, contract_payer_shares
from expiry_lab.config import DEFAULT_SCENARIOS, EconomicConfig, ModelConfig
from expiry_lab.incentives import (
    IncentiveConfig,
    evaluate_holder_contestation,
    evaluate_issuer_renewal,
    expected_evidence_availability,
    expected_lognormal_adjudication_delay_days,
)


@pytest.fixture
def decision_inputs():
    values = np.array([5.0, 10.0, 20.0], dtype=np.float64)
    scenario = DEFAULT_SCENARIOS["baseline"]
    model_config = ModelConfig(n_claims=3)
    return values, scenario, model_config


@pytest.mark.parametrize("contract", list(AllocationContract))
def test_public_contract_shares_are_complete_and_budget_balanced(contract):
    resource_shares, fee_shares = contract_payer_shares(contract)

    assert set(resource_shares) == {
        "protocol",
        "storage",
        "retrieval",
        "adjudication",
    }
    assert set(fee_shares) == {"renewal", "dispute"}

    for issuer_share, holder_share in (
        *resource_shares.values(),
        *fee_shares.values(),
    ):
        assert issuer_share + holder_share == pytest.approx(1.0)


def test_issuer_renewal_probability_responds_to_allocated_fee_share(
    decision_inputs,
):
    values, scenario, model_config = decision_inputs

    m1 = evaluate_issuer_renewal(values, AllocationContract.M1, scenario, model_config)
    m2 = evaluate_issuer_renewal(values, AllocationContract.M2, scenario, model_config)
    m3 = evaluate_issuer_renewal(values, AllocationContract.M3, scenario, model_config)

    np.testing.assert_allclose(
        m1.gross_expected_benefit_units,
        m2.gross_expected_benefit_units,
    )
    np.testing.assert_allclose(
        m1.request_probability,
        m2.request_probability,
    )
    np.testing.assert_allclose(
        m1.gross_expected_benefit_units,
        m3.gross_expected_benefit_units,
    )

    assert m1.issuer_renewal_fee_share == pytest.approx(1.0)
    assert m2.issuer_renewal_fee_share == pytest.approx(1.0)
    assert m3.issuer_renewal_fee_share == pytest.approx(0.5)
    assert m3.allocated_renewal_fee_units == pytest.approx(
        0.5 * model_config.economic.renewal_fee_units
    )
    assert np.all(m3.request_probability > m1.request_probability)


def test_issuer_renewal_probability_matches_specification_equation(
    decision_inputs,
):
    values, scenario, model_config = decision_inputs
    result = evaluate_issuer_renewal(values, AllocationContract.M1, scenario, model_config)

    expected_recovery = min(
        1.0,
        scenario.p_late + model_config.default_expected_recovery_weight * scenario.p_default,
    )
    expected_gross = (
        values
        * model_config.economic.issuer_value_capture_share
        * expected_recovery
        * model_config.renewal_success_probability
    )
    expected_net = expected_gross - model_config.economic.renewal_fee_units
    expected_probability = 1.0 / (
        1.0 + np.exp(-expected_net / model_config.economic.renewal_decision_temperature)
    )

    assert result.expected_recovery_probability == pytest.approx(expected_recovery)
    np.testing.assert_allclose(result.gross_expected_benefit_units, expected_gross)
    np.testing.assert_allclose(result.net_expected_benefit_units, expected_net)
    np.testing.assert_allclose(result.request_probability, expected_probability)


def test_holder_contestation_probability_responds_to_cost_incidence(
    decision_inputs,
):
    values, scenario, model_config = decision_inputs
    retention_days = 15

    m1 = evaluate_holder_contestation(
        values, AllocationContract.M1, scenario, model_config, retention_days
    )
    m2 = evaluate_holder_contestation(
        values, AllocationContract.M2, scenario, model_config, retention_days
    )
    m3 = evaluate_holder_contestation(
        values, AllocationContract.M3, scenario, model_config, retention_days
    )

    assert m1.holder_dispute_fee_share == pytest.approx(1.0)
    assert m1.holder_retrieval_resource_cost_share == pytest.approx(1.0)
    assert m1.holder_adjudication_resource_cost_share == pytest.approx(1.0)

    assert m2.holder_dispute_fee_share == pytest.approx(0.0)
    assert m2.holder_retrieval_resource_cost_share == pytest.approx(0.0)
    assert m2.holder_adjudication_resource_cost_share == pytest.approx(0.0)

    assert m3.holder_dispute_fee_share == pytest.approx(0.5)
    assert m3.holder_retrieval_resource_cost_share == pytest.approx(0.5)
    assert m3.holder_adjudication_resource_cost_share == pytest.approx(0.5)

    np.testing.assert_allclose(
        m1.gross_expected_benefit_units,
        m2.gross_expected_benefit_units,
    )
    np.testing.assert_allclose(
        m2.gross_expected_benefit_units,
        m3.gross_expected_benefit_units,
    )
    np.testing.assert_allclose(
        m2.expected_adjudication_wait_disutility_units,
        m1.expected_adjudication_wait_disutility_units,
    )

    assert np.all(m2.contestation_probability > m3.contestation_probability)
    assert np.all(m3.contestation_probability > m1.contestation_probability)


def test_evidence_availability_uses_only_window_eligible_filing_delays(
    decision_inputs,
):
    _, scenario, model_config = decision_inputs

    # Eligible filing delays are 1..30; 10 of those 30 fit within retention.
    result = expected_evidence_availability(scenario, model_config, effective_retention_days=10)

    assert result == pytest.approx(scenario.archive_uptime * (10.0 / 30.0))


def test_evidence_availability_is_zero_when_no_filing_delay_is_eligible(
    decision_inputs,
):
    _, scenario, model_config = decision_inputs
    no_eligible_window = replace(model_config, contestation_window_days=0)

    result = expected_evidence_availability(
        scenario, no_eligible_window, effective_retention_days=365
    )

    assert result == 0.0


def test_no_eligible_window_removes_expected_adjudication_but_not_attempt_cost(
    decision_inputs,
):
    values, scenario, model_config = decision_inputs
    no_eligible_window = replace(model_config, contestation_window_days=0)

    result = evaluate_holder_contestation(
        values,
        AllocationContract.M1,
        scenario,
        no_eligible_window,
        effective_retention_days=365,
    )

    assert result.evidence_availability_probability == 0.0
    assert np.all(result.gross_expected_benefit_units == 0.0)
    assert result.expected_adjudication_resource_cost_units == 0.0
    assert np.all(result.expected_adjudication_wait_disutility_units == 0.0)

    # A hypothetical filing attempt still incurs the fee and retrieval attempt.
    assert result.allocated_dispute_fee_units > 0.0
    assert result.expected_retrieval_resource_cost_units > 0.0


def test_expected_adjudication_delay_uses_lognormal_mean(decision_inputs):
    _, scenario, _ = decision_inputs

    expected_mean = scenario.median_arbiter_delay_days * exp(scenario.arbiter_delay_sigma**2 / 2.0)

    result = expected_lognormal_adjudication_delay_days(scenario)

    assert result == pytest.approx(expected_mean)
    assert result > scenario.median_arbiter_delay_days


def test_zero_sigma_lognormal_mean_equals_median(decision_inputs):
    _, scenario, _ = decision_inputs
    zero_sigma = replace(scenario, arbiter_delay_sigma=0.0)

    assert expected_lognormal_adjudication_delay_days(zero_sigma) == pytest.approx(
        scenario.median_arbiter_delay_days
    )


def test_wait_disutility_changes_decision_but_not_resource_cost(decision_inputs):
    values, scenario, model_config = decision_inputs

    with_wait = evaluate_holder_contestation(
        values,
        AllocationContract.M1,
        scenario,
        model_config,
        effective_retention_days=15,
        incentive_config=IncentiveConfig(0.0015),
    )
    without_wait = evaluate_holder_contestation(
        values,
        AllocationContract.M1,
        scenario,
        model_config,
        effective_retention_days=15,
        incentive_config=IncentiveConfig(0.0),
    )

    assert np.all(with_wait.expected_adjudication_wait_disutility_units > 0.0)
    assert np.all(without_wait.expected_adjudication_wait_disutility_units == 0.0)

    assert with_wait.expected_adjudication_resource_cost_units == pytest.approx(
        without_wait.expected_adjudication_resource_cost_units
    )
    assert np.all(without_wait.contestation_probability > with_wait.contestation_probability)


def test_wait_disutility_remains_with_holder_under_all_contracts(decision_inputs):
    values, scenario, model_config = decision_inputs

    results = [
        evaluate_holder_contestation(
            values,
            contract,
            scenario,
            model_config,
            effective_retention_days=15,
        )
        for contract in AllocationContract
    ]

    for result in results[1:]:
        np.testing.assert_allclose(
            result.expected_adjudication_wait_disutility_units,
            results[0].expected_adjudication_wait_disutility_units,
        )


def test_decision_engine_is_deterministic_for_fixed_inputs(decision_inputs):
    values, scenario, model_config = decision_inputs

    first = evaluate_holder_contestation(values, AllocationContract.M3, scenario, model_config, 15)
    second = evaluate_holder_contestation(values, AllocationContract.M3, scenario, model_config, 15)

    np.testing.assert_array_equal(
        first.contestation_probability,
        second.contestation_probability,
    )


def test_incentive_wait_parameter_is_separate_from_frozen_model_config():
    model_fields = {field.name for field in fields(ModelConfig)}

    assert "adjudication_wait_disutility_per_value_unit_day" not in model_fields
    assert IncentiveConfig().adjudication_wait_disutility_per_value_unit_day == (
        EconomicConfig().delay_cost_per_value_unit_day
    )


def test_negative_wait_disutility_rate_is_rejected():
    with pytest.raises(ValueError, match="finite and non-negative"):
        IncentiveConfig(-0.1).validate()


@pytest.mark.parametrize(
    "values",
    [
        [0.0],
        [-1.0],
        [float("nan")],
        [float("inf")],
    ],
)
def test_invalid_claim_values_are_rejected(decision_inputs, values):
    _, scenario, model_config = decision_inputs

    with pytest.raises(ValueError):
        evaluate_issuer_renewal(values, AllocationContract.M1, scenario, model_config)


def test_face_value_array_shape_is_preserved(decision_inputs):
    _, scenario, model_config = decision_inputs
    values = np.array([[2.0, 4.0], [8.0, 16.0]])

    result = evaluate_issuer_renewal(values, AllocationContract.M1, scenario, model_config)

    assert result.request_probability.shape == values.shape


@pytest.mark.parametrize("theta", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_holder_incentive_accepts_custom_recovery_sponsorship(theta, decision_inputs):
    values, scenario, model_config = decision_inputs

    result = evaluate_holder_contestation(
        values,
        contract=None,
        scenario=scenario,
        model_config=model_config,
        effective_retention_days=15,
        issuer_recovery_sponsorship_share=theta,
    )

    assert result.contract is None
    assert result.holder_dispute_fee_share == pytest.approx(1.0 - theta)
    assert result.holder_retrieval_resource_cost_share == pytest.approx(1.0 - theta)
    assert result.holder_adjudication_resource_cost_share == pytest.approx(1.0 - theta)


def test_holder_contestation_probability_is_monotone_in_issuer_sponsorship(
    decision_inputs,
):
    values, scenario, model_config = decision_inputs
    results = [
        evaluate_holder_contestation(
            values,
            contract=None,
            scenario=scenario,
            model_config=model_config,
            effective_retention_days=15,
            issuer_recovery_sponsorship_share=theta,
        )
        for theta in (0.0, 0.25, 0.5, 0.75, 1.0)
    ]

    for result in results[1:]:
        np.testing.assert_allclose(
            result.gross_expected_benefit_units,
            results[0].gross_expected_benefit_units,
        )
        np.testing.assert_allclose(
            result.expected_adjudication_wait_disutility_units,
            results[0].expected_adjudication_wait_disutility_units,
        )

    for index in range(len(results) - 1):
        left = results[index]
        right = results[index + 1]
        assert np.all(right.contestation_probability >= left.contestation_probability)
        assert np.all(
            right.expected_total_marginal_cost_units <= left.expected_total_marginal_cost_units
        )


def test_custom_sponsorship_requires_contract_none(decision_inputs):
    values, scenario, model_config = decision_inputs

    with pytest.raises(ValueError, match="contract=None"):
        evaluate_holder_contestation(
            values,
            contract=AllocationContract.M1,
            scenario=scenario,
            model_config=model_config,
            effective_retention_days=15,
            issuer_recovery_sponsorship_share=0.5,
        )


def test_missing_contract_and_theta_is_rejected(decision_inputs):
    values, scenario, model_config = decision_inputs

    with pytest.raises(ValueError, match="contract is required"):
        evaluate_holder_contestation(
            values,
            contract=None,
            scenario=scenario,
            model_config=model_config,
            effective_retention_days=15,
        )
