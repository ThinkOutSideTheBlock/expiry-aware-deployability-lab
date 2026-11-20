from dataclasses import replace

import numpy as np

from expiry_lab.config import DEFAULT_LAYERS, DEFAULT_SCENARIOS, ModelConfig
from expiry_lab.population import generate_population
from expiry_lab.simulation import simulate


def test_population_generation_is_reproducible():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=200)
    first = generate_population(123, scenario, config)
    second = generate_population(123, scenario, config)
    assert np.array_equal(first.payment_state, second.payment_state)
    assert np.array_equal(first.face_value_units, second.face_value_units)
    assert np.array_equal(first.arbiter_delay_days, second.arbiter_delay_days)


def test_permanent_policy_preserves_late_operational_validity():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=2_000)
    population = generate_population(42, scenario, config)
    result = simulate(
        population,
        "permanent",
        replace(DEFAULT_LAYERS["system"], bypass_probability=0.0),
        scenario,
        config,
    )
    assert result["late_settlement_success_rate"] == 1.0
    assert result["late_settlement_block_rate"] == 0.0
    assert result["recovery_path_rate_unpaid_at_original_expiry"] == 1.0


def test_hard_expiry_blocks_late_payments_when_bypass_is_disabled():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=2_000)
    population = generate_population(43, scenario, config)
    result = simulate(
        population,
        "hard_expiry",
        replace(DEFAULT_LAYERS["system"], bypass_probability=0.0),
        scenario,
        config,
    )
    # Late payments that arrive before operational expiry remain valid.
    # Every late payment arriving after expiry is denied when bypass is off.
    assert result["policy_denied_late_operation_rate"] > 0.0
    assert result["late_settlement_block_rate"] == result["policy_denied_late_operation_rate"]
    assert result["late_settlement_success_rate"] < 1.0


def test_only_contestable_policy_can_file_disputes():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=2_000)
    population = generate_population(44, scenario, config)
    for policy in ("permanent", "hard_expiry", "renewable"):
        result = simulate(population, policy, DEFAULT_LAYERS["contract"], scenario, config)
        assert result["dispute_filing_rate_unpaid_at_relevant_expiry"] == 0.0

    p3 = simulate(
        population,
        "contestable_recovery",
        DEFAULT_LAYERS["contract"],
        scenario,
        config,
    )
    assert p3["dispute_filing_rate_unpaid_at_relevant_expiry"] >= 0.0


def test_zero_evidence_retention_prevents_evidence_based_reinstatement():
    base = DEFAULT_SCENARIOS["baseline"]
    scenario = replace(base, evidence_retention_days=0)
    config = ModelConfig(n_claims=3_000)
    population = generate_population(45, scenario, config)
    result = simulate(
        population,
        "contestable_recovery",
        replace(DEFAULT_LAYERS["system"], bypass_probability=0.0),
        scenario,
        config,
    )
    assert result["evidence_retrieval_rate_disputes"] == 0.0
    assert result["dispute_upheld_rate_filed"] == 0.0


def test_late_payments_are_partitioned_into_success_or_actual_block():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=4_000)
    population = generate_population(46, scenario, config)
    result = simulate(
        population,
        "hard_expiry",
        replace(DEFAULT_LAYERS["system"], bypass_probability=0.0),
        scenario,
        config,
    )
    assert abs(
        result["late_settlement_success_rate"]
        + result["late_settlement_block_rate"]
        - 1.0
    ) < 1e-12


def test_more_evidence_retention_does_not_reduce_retrieval_rate():
    base = DEFAULT_SCENARIOS["archive_stress"]
    short_retention = replace(base, evidence_retention_days=5)
    long_retention = replace(base, evidence_retention_days=30)
    config = ModelConfig(n_claims=4_000)
    short_population = generate_population(47, short_retention, config)
    long_population = generate_population(47, long_retention, config)
    short_result = simulate(
        short_population,
        "contestable_recovery",
        DEFAULT_LAYERS["contract"],
        short_retention,
        config,
    )
    long_result = simulate(
        long_population,
        "contestable_recovery",
        DEFAULT_LAYERS["contract"],
        long_retention,
        config,
    )
    assert (
        long_result["evidence_retrieval_rate_disputes"]
        >= short_result["evidence_retrieval_rate_disputes"]
    )


def test_enforcement_layer_changes_bypass_not_policy_recovery_semantics():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=5_000)
    population = generate_population(48, scenario, config)
    system = simulate(population, "hard_expiry", DEFAULT_LAYERS["system"], scenario, config)
    service = simulate(population, "hard_expiry", DEFAULT_LAYERS["service"], scenario, config)
    assert (
        system["recovery_path_rate_unpaid_at_original_expiry"]
        == service["recovery_path_rate_unpaid_at_original_expiry"]
    )
    assert (
        service["unauthorised_bypass_rate_direct_attempts"]
        > system["unauthorised_bypass_rate_direct_attempts"]
    )


def test_renewal_request_does_not_use_future_payment_information():
    from dataclasses import replace as dc_replace

    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=3_000)
    base_population = generate_population(49, scenario, config)
    # All claims are late but paid 20 days after maturity. The renewal window
    # opens 14 days before expiry (maturity + 16), so requests may be submitted;
    # payment then arrives before expiry and no renewal becomes effective.
    population = dc_replace(
        base_population,
        payment_state=np.ones(base_population.n, dtype=np.int64),
        late_payment_delay_days=np.full(base_population.n, 20, dtype=np.int64),
    )
    result = simulate(
        population, "renewable", DEFAULT_LAYERS["contract"], scenario, config
    )
    assert result["n_renewal_requests"] > 0
    assert result["n_renewals_accepted"] > 0
    assert result["n_renewals_effective"] == 0


def test_successful_contestation_does_not_retroactively_validate_an_earlier_payment():
    from expiry_lab.population import Population

    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(
        n_claims=1,
        direct_operation_attempt_probability=0.0,
        dispute_filing_delay_min_days=1,
        dispute_filing_delay_max_days=1,
        economic=replace(
            ModelConfig().economic,
            renewal_fee_units=1_000.0,
            dispute_fee_units=0.0,
            delay_cost_per_value_unit_day=0.0,
            dispute_decision_temperature=0.01,
            holder_value_capture_share=1.0,
        ),
    )
    # Maturity=1, operational expiry=31, and payment day=41. The dispute is
    # filed on day 32 but adjudication resolves on day 62, after the payment.
    population = Population(
        payment_state=np.array([1], dtype=np.int64),
        maturity_day=np.array([1], dtype=np.int64),
        face_value_units=np.array([1_000.0]),
        late_payment_delay_days=np.array([40], dtype=np.int64),
        issuer_decision_u=np.array([0.999999]),
        renewal_quality_u=np.array([0.0]),
        holder_decision_u=np.array([0.0]),
        dispute_merit_u=np.array([0.0]),
        archive_uptime_u=np.array([0.0]),
        arbiter_delay_days=np.array([30.0]),
        dispute_filing_delay_days=np.array([1], dtype=np.int64),
        direct_attempt_u=np.array([0.5]),
        bypass_u=np.array([0.0]),
    )
    layer = replace(DEFAULT_LAYERS["system"], bypass_probability=0.0)
    result = simulate(population, "contestable_recovery", layer, scenario, config)
    assert result["n_disputes_upheld"] == 1
    assert result["late_settlement_success_rate"] == 0.0
    assert result["late_settlement_block_rate"] == 1.0

    # With an identical adjudication path, a payment scheduled after the
    # decision falls inside the restored window and is allowed prospectively.
    after_resolution = replace(
        population,
        late_payment_delay_days=np.array([80], dtype=np.int64),
    )
    allowed = simulate(
        after_resolution,
        "contestable_recovery",
        layer,
        scenario,
        config,
    )
    assert allowed["n_disputes_upheld"] == 1
    assert allowed["late_settlement_success_rate"] == 1.0
    assert allowed["late_settlement_block_rate"] == 0.0


def test_retention_sensitivity_reuses_seeded_population_across_horizons():
    from expiry_lab.sensitivity import run_retention_sensitivity

    config = ModelConfig(n_claims=250)
    result = run_retention_sensitivity(
        config=config,
        seeds=[101, 102],
        retention_days=[0, 15, 30],
    )
    assert len(result) == 2 * 3 * 4
    assert set(result["retention_days"]) == {0, 15, 30}
    assert set(result["policy"]) == {"contestable_recovery"}
    assert set(result["scenario"]) == {"archive_stress"}
    assert result.groupby(["seed", "retention_days"]).size().eq(4).all()


def test_retention_sensitivity_recovery_path_is_monotone_for_common_random_numbers():
    from expiry_lab.sensitivity import run_retention_sensitivity

    raw = run_retention_sensitivity(
        config=ModelConfig(n_claims=1_000),
        seeds=[201, 202, 203],
        retention_days=[0, 5, 10, 15, 20, 30, 45, 60],
    )
    mean_path = raw.groupby("retention_days")[
        "recovery_path_rate_unpaid_at_original_expiry"
    ].mean().sort_index()
    assert (mean_path.diff().dropna() >= -1e-12).all()


def test_cost_ledger_reconciles_to_total_resource_cost():
    scenario = DEFAULT_SCENARIOS["baseline"]
    config = ModelConfig(n_claims=1_500)
    population = generate_population(204, scenario, config)
    result = simulate(
        population,
        "contestable_recovery",
        DEFAULT_LAYERS["contract"],
        scenario,
        config,
    )
    cost_components = [
        "protocol_cost_units",
        "renewal_cost_units",
        "holder_contestation_cost_units",
        "archive_storage_cost_units",
        "evidence_retrieval_cost_units",
        "adjudication_cost_units",
        "delay_cost_units",
    ]
    assert np.isclose(
        sum(result[name] for name in cost_components),
        result["total_resource_cost_units"],
    )
    assert np.isclose(
        result["total_resource_cost_units"] / result["n_claims"],
        result["resource_cost_per_claim_units"],
    )
