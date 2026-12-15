"""Economic cost-incidence accounting for the v0.5.0 experiment.

This module is deliberately independent of simulation and decision logic.
It separates operating resource consumption, fee transfers, realised payment
delay burden, and value-at-risk exposure.

All amounts are illustrative relative units, not currency.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from numbers import Integral, Real
from typing import Any


class AllocationContract(str, Enum):
    """Payer-allocation contracts evaluated by v0.5.0."""

    M1 = "M1"  # Activity-attributed
    M2 = "M2"  # Issuer-sponsored recovery
    M3 = "M3"  # Equal-share allocation


@dataclass(frozen=True)
class EconomicAccountingInputs:
    """Aggregated economic amounts entering the incidence ledger."""

    n_claims: int
    protocol_resource_cost_units: float
    storage_resource_cost_units: float
    retrieval_resource_cost_units: float
    adjudication_resource_cost_units: float
    renewal_fee_transfer_units: float
    dispute_fee_transfer_units: float
    realised_payment_delay_burden_units: float
    blocked_late_payment_value_exposure_units: float
    unpaid_without_path_value_exposure_units: float
    combined_value_exposure_units: float

    def __post_init__(self) -> None:
        if isinstance(self.n_claims, bool) or not isinstance(self.n_claims, Integral):
            raise TypeError("n_claims must be an integer")
        if self.n_claims < 0:
            raise ValueError("n_claims cannot be negative")

        amount_fields = (
            "protocol_resource_cost_units",
            "storage_resource_cost_units",
            "retrieval_resource_cost_units",
            "adjudication_resource_cost_units",
            "renewal_fee_transfer_units",
            "dispute_fee_transfer_units",
            "realised_payment_delay_burden_units",
            "blocked_late_payment_value_exposure_units",
            "unpaid_without_path_value_exposure_units",
            "combined_value_exposure_units",
        )
        for field_name in amount_fields:
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, Real):
                raise TypeError(f"{field_name} must be a numeric value")
            if not isfinite(float(value)) or value < 0:
                raise ValueError(f"{field_name} must be a finite non-negative number")

        # The combined exposure is the union of the two exposure populations.
        # It can be lower than their sum when the populations overlap.
        lower_bound = max(
            self.blocked_late_payment_value_exposure_units,
            self.unpaid_without_path_value_exposure_units,
        )
        upper_bound = (
            self.blocked_late_payment_value_exposure_units
            + self.unpaid_without_path_value_exposure_units
        )
        tolerance = 1e-9
        if self.combined_value_exposure_units < lower_bound - tolerance:
            raise ValueError("combined_value_exposure_units cannot be below either component")
        if self.combined_value_exposure_units > upper_bound + tolerance:
            raise ValueError(
                "combined_value_exposure_units cannot exceed the sum of its components"
            )

        if self.n_claims == 0 and any(
            float(getattr(self, field_name)) != 0.0 for field_name in amount_fields
        ):
            raise ValueError("All accounting amounts must be zero when n_claims is zero")

    @classmethod
    def from_simulation_result(
        cls,
        result: Mapping[str, Any],
    ) -> EconomicAccountingInputs:
        """Adapt the existing v0.4 simulation output without changing it."""
        source_fields = {
            "n_claims": "n_claims",
            "protocol_resource_cost_units": "protocol_cost_units",
            "storage_resource_cost_units": "archive_storage_cost_units",
            "retrieval_resource_cost_units": "evidence_retrieval_cost_units",
            "adjudication_resource_cost_units": "adjudication_cost_units",
            "renewal_fee_transfer_units": "renewal_cost_units",
            "dispute_fee_transfer_units": "holder_contestation_cost_units",
            "realised_payment_delay_burden_units": "delay_cost_units",
            "blocked_late_payment_value_exposure_units": (
                "blocked_late_payment_value_exposure_units"
            ),
            "unpaid_without_path_value_exposure_units": (
                "unpaid_without_path_value_exposure_units"
            ),
            "combined_value_exposure_units": "combined_value_exposure_units",
        }
        missing = [source for source in source_fields.values() if source not in result]
        if missing:
            raise ValueError(f"Simulation result is missing accounting fields: {sorted(missing)}")

        return cls(**{target: result[source] for target, source in source_fields.items()})


def _contract_shares(
    contract: AllocationContract,
) -> tuple[dict[str, tuple[float, float]], dict[str, tuple[float, float]]]:
    """Return issuer/holder shares for resources and fee transfers."""
    if contract is AllocationContract.M1:
        resource_shares = {
            "protocol": (1.0, 0.0),
            "storage": (1.0, 0.0),
            "retrieval": (0.0, 1.0),
            "adjudication": (0.0, 1.0),
        }
        fee_shares = {
            "renewal": (1.0, 0.0),
            "dispute": (0.0, 1.0),
        }
    elif contract is AllocationContract.M2:
        resource_shares = {
            name: (1.0, 0.0) for name in ("protocol", "storage", "retrieval", "adjudication")
        }
        fee_shares = {name: (1.0, 0.0) for name in ("renewal", "dispute")}
    else:
        resource_shares = {
            name: (0.5, 0.5) for name in ("protocol", "storage", "retrieval", "adjudication")
        }
        fee_shares = {name: (0.5, 0.5) for name in ("renewal", "dispute")}

    return resource_shares, fee_shares


def contract_payer_shares(
    contract: AllocationContract | str,
) -> tuple[
    dict[str, tuple[float, float]],
    dict[str, tuple[float, float]],
]:
    """Return copies of the issuer/holder resource and fee payer shares.

    Tuple order is always (issuer_share, holder_share). The accounting and
    incentive modules use this function as their single allocation source.
    """
    try:
        selected_contract = AllocationContract(contract)
    except (TypeError, ValueError) as exc:
        valid = ", ".join(item.value for item in AllocationContract)
        raise ValueError(f"Unknown allocation contract {contract!r}; use {valid}") from exc

    resource_shares, fee_shares = _contract_shares(selected_contract)
    return resource_shares.copy(), fee_shares.copy()


def recovery_sponsorship_payer_shares(
    issuer_sponsorship_share: float,
) -> tuple[
    dict[str, tuple[float, float]],
    dict[str, tuple[float, float]],
]:
    """Return issuer/holder shares for the P3 recovery-sponsorship sweep.

    Theta applies only to dispute fees, retrieval resources, and adjudication
    resources. Protocol, storage, and renewal fees remain issuer-paid.
    Tuple order is (issuer_share, holder_share).
    """
    if isinstance(issuer_sponsorship_share, bool) or not isinstance(issuer_sponsorship_share, Real):
        raise TypeError("issuer_sponsorship_share must be numeric")

    theta = float(issuer_sponsorship_share)
    if not isfinite(theta) or not 0.0 <= theta <= 1.0:
        raise ValueError("issuer_sponsorship_share must be finite and in [0, 1]")

    residual = 1.0 - theta
    resource_shares = {
        "protocol": (1.0, 0.0),
        "storage": (1.0, 0.0),
        "retrieval": (theta, residual),
        "adjudication": (theta, residual),
    }
    fee_shares = {
        "renewal": (1.0, 0.0),
        "dispute": (theta, residual),
    }
    return resource_shares, fee_shares


def _per_claim(amount: float, n_claims: int) -> float | None:
    """Return None rather than a fabricated zero when the denominator is zero."""
    if n_claims == 0:
        return None
    return float(amount) / n_claims


def build_cost_incidence_ledger(
    inputs: EconomicAccountingInputs,
    contract: AllocationContract | str | None,
    *,
    issuer_recovery_sponsorship_share: float | None = None,
) -> dict[str, str | int | float | None]:
    """Build one balanced cost-incidence ledger for M1, M2, or M3.

    Fee payments are transfers to an external fee-recipient account. They are
    payer burdens, but they are not operating resource consumption.

    Realised payment-delay burden remains with the holder under all three
    contracts. Value exposure is reported separately and is never allocated
    as a realised cost.
    """
    if issuer_recovery_sponsorship_share is None:
        if contract is None:
            raise ValueError("An allocation contract is required when theta is not supplied")
        try:
            selected_contract = AllocationContract(contract)
        except (TypeError, ValueError) as exc:
            valid = ", ".join(item.value for item in AllocationContract)
            raise ValueError(f"Unknown allocation contract {contract!r}; use {valid}") from exc
        resource_shares, fee_shares = _contract_shares(selected_contract)
        allocation_label = selected_contract.value
    else:
        if contract is not None:
            raise ValueError("Pass contract=None when using issuer_recovery_sponsorship_share")
        resource_shares, fee_shares = recovery_sponsorship_payer_shares(
            issuer_recovery_sponsorship_share
        )
        allocation_label = f"recovery_sponsorship_theta_{issuer_recovery_sponsorship_share:.2f}"

    resource_amounts = {
        "protocol": float(inputs.protocol_resource_cost_units),
        "storage": float(inputs.storage_resource_cost_units),
        "retrieval": float(inputs.retrieval_resource_cost_units),
        "adjudication": float(inputs.adjudication_resource_cost_units),
    }
    fee_amounts = {
        "renewal": float(inputs.renewal_fee_transfer_units),
        "dispute": float(inputs.dispute_fee_transfer_units),
    }

    ledger: dict[str, str | int | float | None] = {
        "contract": allocation_label,
        "n_claims": int(inputs.n_claims),
    }

    issuer_resource_total = 0.0
    holder_resource_total = 0.0

    for name, amount in resource_amounts.items():
        issuer_share, holder_share = resource_shares[name]
        issuer_amount = amount * issuer_share
        holder_amount = amount * holder_share

        ledger[f"{name}_resource_consumption_units"] = amount
        ledger[f"issuer_{name}_resource_cost_units"] = issuer_amount
        ledger[f"holder_{name}_resource_cost_units"] = holder_amount

        issuer_resource_total += issuer_amount
        holder_resource_total += holder_amount

    operating_resource_total = sum(resource_amounts.values())

    issuer_fee_total = 0.0
    holder_fee_total = 0.0

    for name, amount in fee_amounts.items():
        issuer_share, holder_share = fee_shares[name]
        issuer_amount = amount * issuer_share
        holder_amount = amount * holder_share

        ledger[f"{name}_fee_transfer_units"] = amount
        ledger[f"issuer_{name}_fee_paid_units"] = issuer_amount
        ledger[f"holder_{name}_fee_paid_units"] = holder_amount

        issuer_fee_total += issuer_amount
        holder_fee_total += holder_amount

    total_fee_transfers = sum(fee_amounts.values())

    delay_burden = float(inputs.realised_payment_delay_burden_units)
    issuer_total_burden = issuer_resource_total + issuer_fee_total
    holder_burden_excluding_delay = holder_resource_total + holder_fee_total
    holder_total_burden = holder_burden_excluding_delay + delay_burden

    ledger.update(
        {
            # Ledger 1: operating resource consumption.
            "operating_resource_consumption_units": operating_resource_total,
            "issuer_operating_resource_cost_burden_units": issuer_resource_total,
            "holder_operating_resource_cost_burden_units": holder_resource_total,
            # Ledger 2: fee transfers to the external fee recipient.
            "total_fee_transfers_units": total_fee_transfers,
            "issuer_total_fee_paid_units": issuer_fee_total,
            "holder_total_fee_paid_units": holder_fee_total,
            "external_fee_recipient_received_units": total_fee_transfers,
            # Ledger 3: realised financing/payment-delay burden.
            "realised_payment_delay_burden_units": delay_burden,
            "issuer_realised_payment_delay_burden_units": 0.0,
            "holder_realised_payment_delay_burden_units": delay_burden,
            # Stakeholder incidence summaries; fee transfers remain separately
            # identifiable and are not added to operating resource consumption.
            "issuer_total_allocated_burden_units": issuer_total_burden,
            "holder_total_allocated_burden_excluding_delay_units": (holder_burden_excluding_delay),
            "holder_total_allocated_burden_including_delay_units": holder_total_burden,
            # Ledger 4: risk exposure, reported but not allocated as cost.
            "blocked_late_payment_value_exposure_units": (
                float(inputs.blocked_late_payment_value_exposure_units)
            ),
            "unpaid_without_path_value_exposure_units": (
                float(inputs.unpaid_without_path_value_exposure_units)
            ),
            "combined_value_exposure_units": float(inputs.combined_value_exposure_units),
            # Accounting invariants. Both errors should be zero within tolerance.
            "resource_allocation_balance_error_units": (
                issuer_resource_total + holder_resource_total - operating_resource_total
            ),
            "fee_transfer_balance_error_units": (
                issuer_fee_total + holder_fee_total - total_fee_transfers
            ),
            # Denominator-aware metrics.
            "operating_resource_cost_per_claim_units": _per_claim(
                operating_resource_total, inputs.n_claims
            ),
            "issuer_resource_cost_per_claim_units": _per_claim(
                issuer_resource_total, inputs.n_claims
            ),
            "holder_resource_cost_per_claim_units": _per_claim(
                holder_resource_total, inputs.n_claims
            ),
            "fee_transfers_per_claim_units": _per_claim(total_fee_transfers, inputs.n_claims),
            "realised_payment_delay_burden_per_claim_units": _per_claim(
                delay_burden, inputs.n_claims
            ),
        }
    )

    return ledger


def build_sponsorship_cost_incidence_ledger(
    inputs: EconomicAccountingInputs,
    issuer_sponsorship_share: float,
) -> dict[str, str | int | float | None]:
    """Build the ledger for one issuer recovery-sponsorship share."""
    return build_cost_incidence_ledger(
        inputs,
        contract=None,
        issuer_recovery_sponsorship_share=issuer_sponsorship_share,
    )


def build_all_cost_incidence_ledgers(
    inputs: EconomicAccountingInputs,
) -> tuple[dict[str, str | int | float | None], ...]:
    """Build all three v0.5.0 allocation-contract ledgers in fixed order."""
    return tuple(build_cost_incidence_ledger(inputs, contract) for contract in AllocationContract)


__all__ = [
    "AllocationContract",
    "EconomicAccountingInputs",
    "build_all_cost_incidence_ledgers",
    "build_cost_incidence_ledger",
    "build_sponsorship_cost_incidence_ledger",
    "contract_payer_shares",
    "recovery_sponsorship_payer_shares",
]
