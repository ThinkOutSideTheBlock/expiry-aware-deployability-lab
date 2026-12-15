"""Tests for the v0.5.0 economic cost-incidence ledger."""

from __future__ import annotations

import pytest

from expiry_lab.accounting import (
    AllocationContract,
    EconomicAccountingInputs,
    build_all_cost_incidence_ledgers,
    build_cost_incidence_ledger,
)


@pytest.fixture
def sample_inputs() -> EconomicAccountingInputs:
    return EconomicAccountingInputs(
        n_claims=100,
        protocol_resource_cost_units=100.0,
        storage_resource_cost_units=40.0,
        retrieval_resource_cost_units=12.0,
        adjudication_resource_cost_units=18.0,
        renewal_fee_transfer_units=30.0,
        dispute_fee_transfer_units=15.0,
        realised_payment_delay_burden_units=50.0,
        blocked_late_payment_value_exposure_units=25.0,
        unpaid_without_path_value_exposure_units=40.0,
        combined_value_exposure_units=50.0,
    )


@pytest.mark.parametrize("contract", list(AllocationContract))
def test_resource_allocations_reconcile_by_component(
    sample_inputs: EconomicAccountingInputs,
    contract: AllocationContract,
) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, contract)

    for component in ("protocol", "storage", "retrieval", "adjudication"):
        assert ledger[f"issuer_{component}_resource_cost_units"] + ledger[
            f"holder_{component}_resource_cost_units"
        ] == pytest.approx(ledger[f"{component}_resource_consumption_units"])

    assert ledger["resource_allocation_balance_error_units"] == pytest.approx(0.0)
    assert ledger["issuer_operating_resource_cost_burden_units"] + ledger[
        "holder_operating_resource_cost_burden_units"
    ] == pytest.approx(170.0)


@pytest.mark.parametrize("contract", list(AllocationContract))
def test_fee_transfers_reconcile_to_external_recipient(
    sample_inputs: EconomicAccountingInputs,
    contract: AllocationContract,
) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, contract)

    assert ledger["total_fee_transfers_units"] == pytest.approx(45.0)
    assert ledger["external_fee_recipient_received_units"] == pytest.approx(45.0)
    assert ledger["issuer_total_fee_paid_units"] + ledger[
        "holder_total_fee_paid_units"
    ] == pytest.approx(45.0)
    assert ledger["fee_transfer_balance_error_units"] == pytest.approx(0.0)


def test_m1_activity_attributed_allocation(sample_inputs: EconomicAccountingInputs) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, AllocationContract.M1)

    assert ledger["issuer_operating_resource_cost_burden_units"] == pytest.approx(140.0)
    assert ledger["holder_operating_resource_cost_burden_units"] == pytest.approx(30.0)
    assert ledger["issuer_total_fee_paid_units"] == pytest.approx(30.0)
    assert ledger["holder_total_fee_paid_units"] == pytest.approx(15.0)
    assert ledger["issuer_total_allocated_burden_units"] == pytest.approx(170.0)
    assert ledger["holder_total_allocated_burden_excluding_delay_units"] == pytest.approx(45.0)
    assert ledger["holder_total_allocated_burden_including_delay_units"] == pytest.approx(95.0)


def test_m2_issuer_sponsored_allocation(sample_inputs: EconomicAccountingInputs) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, AllocationContract.M2)

    assert ledger["issuer_operating_resource_cost_burden_units"] == pytest.approx(170.0)
    assert ledger["holder_operating_resource_cost_burden_units"] == pytest.approx(0.0)
    assert ledger["issuer_total_fee_paid_units"] == pytest.approx(45.0)
    assert ledger["holder_total_fee_paid_units"] == pytest.approx(0.0)
    assert ledger["issuer_total_allocated_burden_units"] == pytest.approx(215.0)
    assert ledger["holder_total_allocated_burden_including_delay_units"] == pytest.approx(50.0)


def test_m3_equal_share_allocation(sample_inputs: EconomicAccountingInputs) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, AllocationContract.M3)

    assert ledger["issuer_operating_resource_cost_burden_units"] == pytest.approx(85.0)
    assert ledger["holder_operating_resource_cost_burden_units"] == pytest.approx(85.0)
    assert ledger["issuer_total_fee_paid_units"] == pytest.approx(22.5)
    assert ledger["holder_total_fee_paid_units"] == pytest.approx(22.5)
    assert ledger["issuer_total_allocated_burden_units"] == pytest.approx(107.5)
    assert ledger["holder_total_allocated_burden_including_delay_units"] == pytest.approx(157.5)


@pytest.mark.parametrize("contract", list(AllocationContract))
def test_delay_burden_remains_with_holder_under_all_contracts(
    sample_inputs: EconomicAccountingInputs,
    contract: AllocationContract,
) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, contract)

    assert ledger["issuer_realised_payment_delay_burden_units"] == pytest.approx(0.0)
    assert ledger["holder_realised_payment_delay_burden_units"] == pytest.approx(50.0)


def test_fee_transfers_and_delay_are_excluded_from_resource_consumption(
    sample_inputs: EconomicAccountingInputs,
) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, AllocationContract.M3)

    assert ledger["operating_resource_consumption_units"] == pytest.approx(170.0)
    assert ledger["operating_resource_consumption_units"] != pytest.approx(170.0 + 45.0 + 50.0)


def test_exposure_is_reported_separately_and_not_added_to_payer_burdens(
    sample_inputs: EconomicAccountingInputs,
) -> None:
    ledger = build_cost_incidence_ledger(sample_inputs, AllocationContract.M1)

    assert ledger["blocked_late_payment_value_exposure_units"] == pytest.approx(25.0)
    assert ledger["unpaid_without_path_value_exposure_units"] == pytest.approx(40.0)
    assert ledger["combined_value_exposure_units"] == pytest.approx(50.0)
    assert ledger["holder_total_allocated_burden_including_delay_units"] == pytest.approx(95.0)


def test_all_contracts_are_returned_in_stable_order(
    sample_inputs: EconomicAccountingInputs,
) -> None:
    ledgers = build_all_cost_incidence_ledgers(sample_inputs)

    assert [ledger["contract"] for ledger in ledgers] == ["M1", "M2", "M3"]


def test_zero_claim_denominator_returns_none() -> None:
    zero_inputs = EconomicAccountingInputs(
        n_claims=0,
        protocol_resource_cost_units=0.0,
        storage_resource_cost_units=0.0,
        retrieval_resource_cost_units=0.0,
        adjudication_resource_cost_units=0.0,
        renewal_fee_transfer_units=0.0,
        dispute_fee_transfer_units=0.0,
        realised_payment_delay_burden_units=0.0,
        blocked_late_payment_value_exposure_units=0.0,
        unpaid_without_path_value_exposure_units=0.0,
        combined_value_exposure_units=0.0,
    )

    ledger = build_cost_incidence_ledger(zero_inputs, AllocationContract.M1)

    assert ledger["operating_resource_cost_per_claim_units"] is None
    assert ledger["issuer_resource_cost_per_claim_units"] is None
    assert ledger["holder_resource_cost_per_claim_units"] is None
    assert ledger["fee_transfers_per_claim_units"] is None
    assert ledger["realised_payment_delay_burden_per_claim_units"] is None


def test_negative_accounting_amount_is_rejected() -> None:
    with pytest.raises(ValueError, match="finite non-negative"):
        EconomicAccountingInputs(
            n_claims=1,
            protocol_resource_cost_units=-1.0,
            storage_resource_cost_units=0.0,
            retrieval_resource_cost_units=0.0,
            adjudication_resource_cost_units=0.0,
            renewal_fee_transfer_units=0.0,
            dispute_fee_transfer_units=0.0,
            realised_payment_delay_burden_units=0.0,
            blocked_late_payment_value_exposure_units=0.0,
            unpaid_without_path_value_exposure_units=0.0,
            combined_value_exposure_units=0.0,
        )


def test_inconsistent_combined_exposure_is_rejected() -> None:
    with pytest.raises(ValueError, match="below either component"):
        EconomicAccountingInputs(
            n_claims=10,
            protocol_resource_cost_units=0.0,
            storage_resource_cost_units=0.0,
            retrieval_resource_cost_units=0.0,
            adjudication_resource_cost_units=0.0,
            renewal_fee_transfer_units=0.0,
            dispute_fee_transfer_units=0.0,
            realised_payment_delay_burden_units=0.0,
            blocked_late_payment_value_exposure_units=8.0,
            unpaid_without_path_value_exposure_units=5.0,
            combined_value_exposure_units=4.0,
        )


def test_unknown_contract_is_rejected(sample_inputs: EconomicAccountingInputs) -> None:
    with pytest.raises(ValueError, match="Unknown allocation contract"):
        build_cost_incidence_ledger(sample_inputs, "M4")


def test_adapter_maps_existing_simulation_output() -> None:
    legacy_result = {
        "n_claims": 100,
        "protocol_cost_units": 100.0,
        "archive_storage_cost_units": 40.0,
        "evidence_retrieval_cost_units": 12.0,
        "adjudication_cost_units": 18.0,
        "renewal_cost_units": 30.0,
        "holder_contestation_cost_units": 15.0,
        "delay_cost_units": 50.0,
        "blocked_late_payment_value_exposure_units": 25.0,
        "unpaid_without_path_value_exposure_units": 40.0,
        "combined_value_exposure_units": 50.0,
    }

    inputs = EconomicAccountingInputs.from_simulation_result(legacy_result)
    ledger = build_cost_incidence_ledger(inputs, AllocationContract.M1)

    assert ledger["operating_resource_consumption_units"] == pytest.approx(170.0)
    assert ledger["total_fee_transfers_units"] == pytest.approx(45.0)
    assert ledger["realised_payment_delay_burden_units"] == pytest.approx(50.0)


def test_adapter_rejects_missing_simulation_fields() -> None:
    with pytest.raises(ValueError, match="missing accounting fields"):
        EconomicAccountingInputs.from_simulation_result({"n_claims": 10})


def test_non_integer_claim_count_is_rejected_with_type_error(
    sample_inputs: EconomicAccountingInputs,
) -> None:
    from dataclasses import replace

    with pytest.raises(TypeError, match="n_claims must be an integer"):
        replace(sample_inputs, n_claims=1.5)


def test_non_numeric_cost_is_rejected_with_type_error(
    sample_inputs: EconomicAccountingInputs,
) -> None:
    from dataclasses import replace

    with pytest.raises(TypeError, match="must be a numeric value"):
        replace(sample_inputs, protocol_resource_cost_units="100")


def test_adapter_integrates_with_unmodified_simulation_output() -> None:
    from expiry_lab.config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, ModelConfig
    from expiry_lab.population import generate_population
    from expiry_lab.simulation import simulate

    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=500)
    population = generate_population(20261214, scenario, config)

    result = simulate(
        population=population,
        policy="contestable_recovery",
        layer=DEFAULT_LAYERS["contract"],
        scenario=scenario,
        config=config,
    )
    original_result = dict(result)

    inputs = EconomicAccountingInputs.from_simulation_result(result)
    ledgers = build_all_cost_incidence_ledgers(inputs)

    # The adapter and new ledgers must not mutate historical simulation output.
    assert result == original_result

    # Preserve the historical v0.4 aggregate definition.
    historical_components = (
        "protocol_cost_units",
        "renewal_cost_units",
        "holder_contestation_cost_units",
        "archive_storage_cost_units",
        "evidence_retrieval_cost_units",
        "adjudication_cost_units",
        "delay_cost_units",
    )
    assert result["total_resource_cost_units"] == pytest.approx(
        sum(result[name] for name in historical_components)
    )

    # v0.5 separates operating resources, fee transfers, delay, and exposure.
    expected_operating_resources = sum(
        result[name]
        for name in (
            "protocol_cost_units",
            "archive_storage_cost_units",
            "evidence_retrieval_cost_units",
            "adjudication_cost_units",
        )
    )
    expected_fee_transfers = result["renewal_cost_units"] + result["holder_contestation_cost_units"]

    for ledger in ledgers:
        assert ledger["operating_resource_consumption_units"] == pytest.approx(
            expected_operating_resources
        )
        assert ledger["total_fee_transfers_units"] == pytest.approx(expected_fee_transfers)
        assert ledger["realised_payment_delay_burden_units"] == pytest.approx(
            result["delay_cost_units"]
        )
        assert ledger["combined_value_exposure_units"] == pytest.approx(
            result["combined_value_exposure_units"]
        )
        assert ledger["resource_allocation_balance_error_units"] == pytest.approx(0.0)
        assert ledger["fee_transfer_balance_error_units"] == pytest.approx(0.0)


def test_allocation_contract_changes_payers_not_system_total(
    sample_inputs: EconomicAccountingInputs,
) -> None:
    ledgers = build_all_cost_incidence_ledgers(sample_inputs)

    expected_system_burden = (
        170.0  # Operating resource consumption
        + 45.0  # Fee transfers
        + 50.0  # Realised payment-delay burden
    )

    system_totals = []
    for ledger in ledgers:
        total = (
            ledger["issuer_total_allocated_burden_units"]
            + ledger["holder_total_allocated_burden_including_delay_units"]
        )
        system_totals.append(total)

        assert total == pytest.approx(expected_system_burden)

    assert system_totals[0] == pytest.approx(system_totals[1])
    assert system_totals[1] == pytest.approx(system_totals[2])


def test_changing_exposure_does_not_change_resource_or_fee_ledgers(
    sample_inputs: EconomicAccountingInputs,
) -> None:
    from dataclasses import replace

    zero_exposure_inputs = replace(
        sample_inputs,
        blocked_late_payment_value_exposure_units=0.0,
        unpaid_without_path_value_exposure_units=0.0,
        combined_value_exposure_units=0.0,
    )

    for contract in AllocationContract:
        original = build_cost_incidence_ledger(sample_inputs, contract)
        zero_exposure = build_cost_incidence_ledger(zero_exposure_inputs, contract)

        for field in (
            "operating_resource_consumption_units",
            "total_fee_transfers_units",
            "issuer_operating_resource_cost_burden_units",
            "holder_operating_resource_cost_burden_units",
            "issuer_total_fee_paid_units",
            "holder_total_fee_paid_units",
            "issuer_total_allocated_burden_units",
            "holder_total_allocated_burden_including_delay_units",
        ):
            assert original[field] == pytest.approx(zero_exposure[field])

        assert original["combined_value_exposure_units"] == pytest.approx(50.0)
        assert zero_exposure["combined_value_exposure_units"] == pytest.approx(0.0)


@pytest.mark.parametrize("theta", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_recovery_sponsorship_shares_preserve_fixed_payer_components(theta):
    from expiry_lab.accounting import recovery_sponsorship_payer_shares

    resource, fees = recovery_sponsorship_payer_shares(theta)

    assert resource["protocol"] == (1.0, 0.0)
    assert resource["storage"] == (1.0, 0.0)
    assert fees["renewal"] == (1.0, 0.0)
    assert resource["retrieval"] == pytest.approx((theta, 1.0 - theta))
    assert resource["adjudication"] == pytest.approx((theta, 1.0 - theta))
    assert fees["dispute"] == pytest.approx((theta, 1.0 - theta))


@pytest.mark.parametrize("theta", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_sponsorship_ledger_balances_and_preserves_system_totals(
    sample_inputs: EconomicAccountingInputs,
    theta: float,
):
    from expiry_lab.accounting import build_sponsorship_cost_incidence_ledger

    ledger = build_sponsorship_cost_incidence_ledger(sample_inputs, theta)

    expected_resources = 100.0 + 40.0 + 12.0 + 18.0
    expected_fees = 30.0 + 15.0
    expected_delay = 50.0

    assert ledger["operating_resource_consumption_units"] == pytest.approx(expected_resources)
    assert ledger["total_fee_transfers_units"] == pytest.approx(expected_fees)
    assert ledger["external_fee_recipient_received_units"] == pytest.approx(expected_fees)
    assert ledger["resource_allocation_balance_error_units"] == pytest.approx(0.0)
    assert ledger["fee_transfer_balance_error_units"] == pytest.approx(0.0)
    assert (
        ledger["issuer_total_allocated_burden_units"]
        + ledger["holder_total_allocated_burden_including_delay_units"]
    ) == pytest.approx(expected_resources + expected_fees + expected_delay)


def test_theta_endpoints_match_m1_and_m2_accounting(
    sample_inputs: EconomicAccountingInputs,
):
    from expiry_lab.accounting import build_sponsorship_cost_incidence_ledger

    m1 = build_cost_incidence_ledger(sample_inputs, AllocationContract.M1)
    m2 = build_cost_incidence_ledger(sample_inputs, AllocationContract.M2)
    theta_zero = build_sponsorship_cost_incidence_ledger(sample_inputs, 0.0)
    theta_one = build_sponsorship_cost_incidence_ledger(sample_inputs, 1.0)

    fields = (
        "issuer_operating_resource_cost_burden_units",
        "holder_operating_resource_cost_burden_units",
        "issuer_total_fee_paid_units",
        "holder_total_fee_paid_units",
        "issuer_total_allocated_burden_units",
        "holder_total_allocated_burden_including_delay_units",
        "realised_payment_delay_burden_units",
    )
    for field in fields:
        assert theta_zero[field] == pytest.approx(m1[field])
        assert theta_one[field] == pytest.approx(m2[field])


@pytest.mark.parametrize("theta", [-0.01, 1.01, float("nan"), float("inf")])
def test_invalid_sponsorship_share_is_rejected(theta):
    from expiry_lab.accounting import recovery_sponsorship_payer_shares

    with pytest.raises(ValueError, match="finite and in"):
        recovery_sponsorship_payer_shares(theta)


def test_boolean_sponsorship_share_is_rejected():
    from expiry_lab.accounting import recovery_sponsorship_payer_shares

    with pytest.raises(TypeError, match="must be numeric"):
        recovery_sponsorship_payer_shares(True)
