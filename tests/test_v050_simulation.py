"""Integration tests for the v0.5.0 simulation wrapper."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from expiry_lab.accounting import AllocationContract
from expiry_lab.config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, ModelConfig
from expiry_lab.population import generate_population
from expiry_lab.simulation import simulate
from expiry_lab.v050 import simulate_v050


@pytest.fixture
def fixed_default_population():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=800)
    generated = generate_population(20261214, scenario, config)

    # All claims remain unpaid at original and renewed expiry boundaries.
    population = replace(
        generated,
        payment_state=np.full(generated.n, 2, dtype=np.int64),
    )
    return population, scenario, config


def test_v050_wrapper_preserves_legacy_result_fields(fixed_default_population):
    population, scenario, config = fixed_default_population
    layer = DEFAULT_LAYERS["contract"]

    legacy = simulate(
        population=population,
        policy="contestable_recovery",
        layer=layer,
        scenario=scenario,
        config=config,
    )
    current = simulate_v050(
        population=population,
        policy="contestable_recovery",
        layer=layer,
        scenario=scenario,
        config=config,
        contract=AllocationContract.M1,
    )

    assert not any(key.startswith("v050_") for key in legacy)
    for field in (
        "n_claims",
        "n_renewal_requests",
        "n_disputes_filed",
        "n_evidence_retrieved",
        "protocol_cost_units",
        "renewal_cost_units",
        "holder_contestation_cost_units",
        "archive_storage_cost_units",
        "evidence_retrieval_cost_units",
        "adjudication_cost_units",
        "delay_cost_units",
        "total_resource_cost_units",
    ):
        assert field in current

    assert current["v050_allocation_contract"] == "M1"
    assert current["v050_operating_resource_consumption_units"] == pytest.approx(
        current["protocol_cost_units"]
        + current["archive_storage_cost_units"]
        + current["evidence_retrieval_cost_units"]
        + current["adjudication_cost_units"]
    )


def test_allocation_treatments_reuse_the_same_population_and_uniforms(
    fixed_default_population,
):
    population, scenario, config = fixed_default_population
    layer = DEFAULT_LAYERS["contract"]

    issuer_uniform_before = population.issuer_decision_u.copy()
    holder_uniform_before = population.holder_decision_u.copy()
    payment_state_before = population.payment_state.copy()

    results = {
        contract.value: simulate_v050(
            population=population,
            policy="contestable_recovery",
            layer=layer,
            scenario=scenario,
            config=config,
            contract=contract,
        )
        for contract in AllocationContract
    }

    np.testing.assert_array_equal(
        population.issuer_decision_u,
        issuer_uniform_before,
    )
    np.testing.assert_array_equal(
        population.holder_decision_u,
        holder_uniform_before,
    )
    np.testing.assert_array_equal(
        population.payment_state,
        payment_state_before,
    )

    # M1 and M2 assign the renewal fee entirely to the issuer.
    assert results["M1"]["n_renewal_requests"] == results["M2"]["n_renewal_requests"]

    # M3 halves the issuer's renewal fee; with common uniforms requests cannot fall.
    assert results["M3"]["n_renewal_requests"] >= results["M1"]["n_renewal_requests"]

    # All claims remain unpaid, so the eligible holder set is identical.
    eligible_counts = {
        result["v050_contestation_decision_eligible_claims"] for result in results.values()
    }
    assert len(eligible_counts) == 1

    # Lower holder cost increases the contestation probability under common inputs.
    p_m1 = results["M1"]["v050_contestation_decision_probability_mean_eligible"]
    p_m2 = results["M2"]["v050_contestation_decision_probability_mean_eligible"]
    p_m3 = results["M3"]["v050_contestation_decision_probability_mean_eligible"]

    assert p_m2 > p_m3 > p_m1
    assert (
        results["M2"]["n_disputes_filed"]
        >= results["M3"]["n_disputes_filed"]
        >= results["M1"]["n_disputes_filed"]
    )


@pytest.mark.parametrize("contract", list(AllocationContract))
def test_v050_wrapper_accounting_balances_for_every_contract(
    fixed_default_population,
    contract,
):
    population, scenario, config = fixed_default_population
    result = simulate_v050(
        population=population,
        policy="contestable_recovery",
        layer=DEFAULT_LAYERS["contract"],
        scenario=scenario,
        config=config,
        contract=contract,
    )

    assert result["v050_resource_allocation_balance_error_units"] == pytest.approx(0.0)
    assert result["v050_fee_transfer_balance_error_units"] == pytest.approx(0.0)

    assert result["v050_issuer_operating_resource_cost_burden_units"] + result[
        "v050_holder_operating_resource_cost_burden_units"
    ] == pytest.approx(result["v050_operating_resource_consumption_units"])
    assert result["v050_issuer_total_fee_paid_units"] + result[
        "v050_holder_total_fee_paid_units"
    ] == pytest.approx(result["v050_external_fee_recipient_received_units"])

    # The historical aggregate remains distinct from v0.5 operating resources.
    assert result["total_resource_cost_units"] == pytest.approx(
        result["protocol_cost_units"]
        + result["renewal_cost_units"]
        + result["holder_contestation_cost_units"]
        + result["archive_storage_cost_units"]
        + result["evidence_retrieval_cost_units"]
        + result["adjudication_cost_units"]
        + result["delay_cost_units"]
    )


def test_v050_zero_eligibility_rates_are_null(fixed_default_population):
    population, scenario, config = fixed_default_population

    result = simulate_v050(
        population=population,
        policy="permanent",
        layer=DEFAULT_LAYERS["contract"],
        scenario=scenario,
        config=config,
        contract=AllocationContract.M1,
    )

    assert result["v050_renewal_decision_eligible_claims"] == 0
    assert result["v050_renewal_request_rate_eligible"] is None
    assert result["v050_contestation_decision_eligible_claims"] == 0
    assert result["v050_contestation_filing_rate_eligible"] is None
    assert result["v050_contestation_decision_probability_mean_eligible"] is None


def test_v050_wrapper_rejects_unknown_contract(fixed_default_population):
    population, scenario, config = fixed_default_population

    with pytest.raises(ValueError, match="Unknown allocation contract"):
        simulate_v050(
            population=population,
            policy="contestable_recovery",
            layer=DEFAULT_LAYERS["contract"],
            scenario=scenario,
            config=config,
            contract="M4",
        )


@pytest.mark.parametrize("theta", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_sponsorship_wrapper_preserves_sweep_allocation_rules(
    fixed_default_population,
    theta,
):
    from expiry_lab.v050 import simulate_v050_sponsorship

    population, scenario, config = fixed_default_population
    result = simulate_v050_sponsorship(
        population=population,
        policy="contestable_recovery",
        layer=DEFAULT_LAYERS["contract"],
        scenario=scenario,
        config=config,
        issuer_sponsorship_share=theta,
    )

    assert result["v050_issuer_recovery_sponsorship_share"] == pytest.approx(theta)
    assert result["v050_issuer_protocol_resource_payer_share"] == 1.0
    assert result["v050_holder_protocol_resource_payer_share"] == 0.0
    assert result["v050_issuer_storage_resource_payer_share"] == 1.0
    assert result["v050_holder_storage_resource_payer_share"] == 0.0
    assert result["v050_issuer_renewal_fee_payer_share"] == 1.0
    assert result["v050_holder_renewal_fee_payer_share"] == 0.0
    assert result["v050_issuer_dispute_fee_payer_share"] == pytest.approx(theta)
    assert result["v050_holder_dispute_fee_payer_share"] == pytest.approx(1.0 - theta)
    assert result["v050_issuer_retrieval_resource_payer_share"] == pytest.approx(theta)
    assert result["v050_holder_retrieval_resource_payer_share"] == pytest.approx(1.0 - theta)
    assert result["v050_issuer_adjudication_resource_payer_share"] == pytest.approx(theta)
    assert result["v050_holder_adjudication_resource_payer_share"] == pytest.approx(1.0 - theta)
    assert result["v050_realised_payment_delay_burden_units"] >= 0.0


def test_sponsorship_wrapper_endpoints_match_m1_and_m2(
    fixed_default_population,
):
    from expiry_lab.v050 import simulate_v050_sponsorship

    population, scenario, config = fixed_default_population
    common = {
        "population": population,
        "policy": "contestable_recovery",
        "layer": DEFAULT_LAYERS["contract"],
        "scenario": scenario,
        "config": config,
    }

    m1 = simulate_v050(contract=AllocationContract.M1, **common)
    m2 = simulate_v050(contract=AllocationContract.M2, **common)
    theta_zero = simulate_v050_sponsorship(
        issuer_sponsorship_share=0.0,
        **common,
    )
    theta_one = simulate_v050_sponsorship(
        issuer_sponsorship_share=1.0,
        **common,
    )

    for field in (
        "n_renewal_requests",
        "n_disputes_filed",
        "n_evidence_retrieved",
        "n_disputes_upheld",
        "v050_operating_resource_consumption_units",
        "v050_issuer_total_allocated_burden_units",
        "v050_holder_total_allocated_burden_including_delay_units",
    ):
        assert theta_zero[field] == pytest.approx(m1[field])
        assert theta_one[field] == pytest.approx(m2[field])


def test_sponsorship_wrapper_rejects_non_p3_policy(fixed_default_population):
    from expiry_lab.v050 import simulate_v050_sponsorship

    population, scenario, config = fixed_default_population

    with pytest.raises(ValueError, match="contestable_recovery"):
        simulate_v050_sponsorship(
            population=population,
            policy="renewable",
            layer=DEFAULT_LAYERS["contract"],
            scenario=scenario,
            config=config,
            issuer_sponsorship_share=0.5,
        )
