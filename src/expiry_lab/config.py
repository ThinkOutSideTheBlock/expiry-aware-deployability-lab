"""Model configuration and explicitly illustrative default assumptions.

All values in this module are scenario parameters, not empirical estimates.
They are deliberately centralized so that an experiment can be audited and
recalibrated without changing simulation logic.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ScenarioConfig:
    name: str
    p_on_time: float
    p_late: float
    p_default: float
    archive_uptime: float
    evidence_retention_days: int
    median_arbiter_delay_days: float
    arbiter_delay_sigma: float
    dispute_merit_probability: float
    late_payment_gamma_shape: float = 2.0
    late_payment_gamma_scale_days: float = 18.0

    def validate(self) -> None:
        probs = (self.p_on_time, self.p_late, self.p_default)
        if any(p < 0 or p > 1 for p in probs):
            raise ValueError(f"Payment probabilities must be in [0, 1]: {probs}")
        if abs(sum(probs) - 1.0) > 1e-9:
            raise ValueError(f"Payment probabilities must sum to 1: {probs}")
        if not 0 <= self.archive_uptime <= 1:
            raise ValueError("archive_uptime must be in [0, 1]")
        if not 0 <= self.dispute_merit_probability <= 1:
            raise ValueError("dispute_merit_probability must be in [0, 1]")
        if self.evidence_retention_days < 0:
            raise ValueError("evidence_retention_days cannot be negative")
        if self.median_arbiter_delay_days <= 0 or self.arbiter_delay_sigma < 0:
            raise ValueError("Arbitration delay parameters must be positive/non-negative")
        if self.late_payment_gamma_shape <= 0 or self.late_payment_gamma_scale_days <= 0:
            raise ValueError("Late-payment delay distribution parameters must be positive")


@dataclass(frozen=True)
class LayerConfig:
    name: str
    bypass_probability: float
    setup_cost_per_claim: float
    validation_cost_per_operation: float
    description: str

    def validate(self) -> None:
        if not 0 <= self.bypass_probability <= 1:
            raise ValueError("bypass_probability must be in [0, 1]")
        if self.setup_cost_per_claim < 0 or self.validation_cost_per_operation < 0:
            raise ValueError("Layer costs cannot be negative")


@dataclass(frozen=True)
class EconomicConfig:
    # Relative economic units; they are not USD, gas, or measured market prices.
    median_claim_value_units: float = 10.0
    claim_value_lognormal_sigma: float = 0.80
    issuer_value_capture_share: float = 0.18
    holder_value_capture_share: float = 0.20
    renewal_fee_units: float = 0.40
    renewal_decision_temperature: float = 0.25
    dispute_fee_units: float = 0.45
    dispute_decision_temperature: float = 0.50
    archive_storage_cost_per_claim_day: float = 0.00008
    evidence_retrieval_cost_units: float = 0.06
    adjudication_fixed_cost_units: float = 0.30
    adjudication_cost_per_day_units: float = 0.015
    delay_cost_per_value_unit_day: float = 0.0015
    blocked_value_exposure_fraction: float = 0.35
    issuer_protocol_cost_share: float = 0.60

    def validate(self) -> None:
        nonnegative = (
            self.median_claim_value_units,
            self.claim_value_lognormal_sigma,
            self.issuer_value_capture_share,
            self.holder_value_capture_share,
            self.renewal_fee_units,
            self.renewal_decision_temperature,
            self.dispute_fee_units,
            self.dispute_decision_temperature,
            self.archive_storage_cost_per_claim_day,
            self.evidence_retrieval_cost_units,
            self.adjudication_fixed_cost_units,
            self.adjudication_cost_per_day_units,
            self.delay_cost_per_value_unit_day,
            self.blocked_value_exposure_fraction,
        )
        if any(x < 0 for x in nonnegative):
            raise ValueError("Economic parameters cannot be negative")
        if self.median_claim_value_units <= 0:
            raise ValueError("median_claim_value_units must be positive")
        if self.renewal_decision_temperature <= 0 or self.dispute_decision_temperature <= 0:
            raise ValueError("Decision temperatures must be positive")
        if not 0 <= self.issuer_value_capture_share <= 1:
            raise ValueError("issuer_value_capture_share must be in [0, 1]")
        if not 0 <= self.holder_value_capture_share <= 1:
            raise ValueError("holder_value_capture_share must be in [0, 1]")
        if not 0 <= self.blocked_value_exposure_fraction <= 1:
            raise ValueError("blocked_value_exposure_fraction must be in [0, 1]")
        if not 0 <= self.issuer_protocol_cost_share <= 1:
            raise ValueError("issuer_protocol_cost_share must be in [0, 1]")


@dataclass(frozen=True)
class ModelConfig:
    n_claims: int = 5_000
    maturity_min_days: int = 30
    maturity_max_days: int = 90
    operational_validity_after_maturity_days: int = 30
    renewal_lead_days: int = 14
    renewal_extension_days: int = 60
    contestation_window_days: int = 30
    recovery_sla_days: int = 7
    renewal_success_probability: float = 0.90
    default_expected_recovery_weight: float = 0.35
    direct_operation_attempt_probability: float = 0.25
    dispute_filing_delay_min_days: int = 1
    dispute_filing_delay_max_days: int = 45
    # Retention horizons are modelling choices, not protocol requirements.
    retention_days_by_policy: Mapping[str, int] = field(
        default_factory=lambda: {
            "permanent": 730,
            "hard_expiry": 45,
            "renewable": 120,
            "contestable_recovery": 365,
        }
    )
    economic: EconomicConfig = field(default_factory=EconomicConfig)

    def validate(self) -> None:
        if self.n_claims <= 0:
            raise ValueError("n_claims must be positive")
        if self.maturity_min_days <= 0 or self.maturity_max_days < self.maturity_min_days:
            raise ValueError("Invalid maturity-day range")
        for value in (
            self.operational_validity_after_maturity_days,
            self.renewal_lead_days,
            self.renewal_extension_days,
            self.contestation_window_days,
            self.recovery_sla_days,
            self.dispute_filing_delay_min_days,
            self.dispute_filing_delay_max_days,
        ):
            if value < 0:
                raise ValueError("Time-window parameters cannot be negative")
        if any(v < 0 for v in self.retention_days_by_policy.values()):
            raise ValueError("Retention horizons cannot be negative")
        if self.dispute_filing_delay_min_days < 1:
            raise ValueError("Dispute filing must occur at least one day after expiry")
        if self.dispute_filing_delay_max_days < self.dispute_filing_delay_min_days:
            raise ValueError("Invalid dispute filing delay range")
        if not 0 <= self.renewal_success_probability <= 1:
            raise ValueError("renewal_success_probability must be in [0, 1]")
        if not 0 <= self.default_expected_recovery_weight <= 1:
            raise ValueError("default_expected_recovery_weight must be in [0, 1]")
        if not 0 <= self.direct_operation_attempt_probability <= 1:
            raise ValueError("direct_operation_attempt_probability must be in [0, 1]")
        self.economic.validate()


POLICIES: tuple[str, ...] = (
    "permanent",
    "hard_expiry",
    "renewable",
    "contestable_recovery",
)

LAYERS: tuple[str, ...] = ("system", "contract", "wallet", "service")


DEFAULT_LAYERS: dict[str, LayerConfig] = {
    "system": LayerConfig(
        name="system",
        bypass_probability=0.001,
        setup_cost_per_claim=0.12,
        validation_cost_per_operation=0.010,
        description="Native ledger/system validation; highest assumed integration overhead.",
    ),
    "contract": LayerConfig(
        name="contract",
        bypass_probability=0.008,
        setup_cost_per_claim=0.075,
        validation_cost_per_operation=0.008,
        description="Smart-contract validation; lower integration cost, contract-scope boundary.",
    ),
    "wallet": LayerConfig(
        name="wallet",
        bypass_probability=0.055,
        setup_cost_per_claim=0.035,
        validation_cost_per_operation=0.004,
        description="Wallet-side validation; other wallets or direct calls may bypass it.",
    ),
    "service": LayerConfig(
        name="service",
        bypass_probability=0.14,
        setup_cost_per_claim=0.020,
        validation_cost_per_operation=0.003,
        description="Application/API validation; cheapest assumed integration, weakest boundary.",
    ),
}


DEFAULT_SCENARIOS: dict[str, ScenarioConfig] = {
    "baseline": ScenarioConfig(
        name="baseline",
        p_on_time=0.65,
        p_late=0.22,
        p_default=0.13,
        archive_uptime=0.99,
        evidence_retention_days=365,
        median_arbiter_delay_days=7.0,
        arbiter_delay_sigma=0.55,
        dispute_merit_probability=0.65,
    ),
    "late_settlement": ScenarioConfig(
        name="late_settlement",
        p_on_time=0.42,
        p_late=0.40,
        p_default=0.18,
        archive_uptime=0.99,
        evidence_retention_days=365,
        median_arbiter_delay_days=7.0,
        arbiter_delay_sigma=0.55,
        dispute_merit_probability=0.65,
        late_payment_gamma_shape=2.3,
        late_payment_gamma_scale_days=30.0,
    ),
    "archive_stress": ScenarioConfig(
        name="archive_stress",
        p_on_time=0.65,
        p_late=0.22,
        p_default=0.13,
        archive_uptime=0.88,
        evidence_retention_days=15,
        median_arbiter_delay_days=12.0,
        arbiter_delay_sigma=0.70,
        dispute_merit_probability=0.65,
    ),
}


def validate_defaults() -> None:
    for scenario in DEFAULT_SCENARIOS.values():
        scenario.validate()
    for layer in DEFAULT_LAYERS.values():
        layer.validate()
    ModelConfig().validate()
