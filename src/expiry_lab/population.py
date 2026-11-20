"""Generate exogenous claim and agent heterogeneity for paired experiments."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .config import ModelConfig, ScenarioConfig

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


@dataclass(frozen=True)
class Population:
    """One synthetic portfolio shared across policy/layer comparisons.

    Reusing the same population for every policy and layer within a replication
    implements common random numbers, reducing Monte Carlo noise in contrasts.
    """

    payment_state: IntArray  # 0=on-time, 1=late, 2=default
    maturity_day: IntArray
    face_value_units: FloatArray
    late_payment_delay_days: IntArray
    issuer_decision_u: FloatArray
    renewal_quality_u: FloatArray
    holder_decision_u: FloatArray
    dispute_merit_u: FloatArray
    archive_uptime_u: FloatArray
    arbiter_delay_days: FloatArray
    dispute_filing_delay_days: IntArray
    direct_attempt_u: FloatArray
    bypass_u: FloatArray

    @property
    def n(self) -> int:
        return int(self.payment_state.size)


def generate_population(
    seed: int,
    scenario: ScenarioConfig,
    config: ModelConfig,
) -> Population:
    """Create a reproducible portfolio with heterogeneous claims and agents."""
    rng = np.random.default_rng(seed)
    n = config.n_claims
    payment_draw = rng.random(n)

    payment_state = np.full(n, 2, dtype=np.int64)
    payment_state[payment_draw < scenario.p_on_time] = 0
    late_mask = (payment_draw >= scenario.p_on_time) & (
        payment_draw < scenario.p_on_time + scenario.p_late
    )
    payment_state[late_mask] = 1

    maturity_day = rng.integers(
        config.maturity_min_days,
        config.maturity_max_days + 1,
        size=n,
        dtype=np.int64,
    )
    econ = config.economic
    face_value_units = rng.lognormal(
        mean=np.log(econ.median_claim_value_units),
        sigma=econ.claim_value_lognormal_sigma,
        size=n,
    )
    late_payment_delay_days = (
        rng.gamma(
            shape=scenario.late_payment_gamma_shape,
            scale=scenario.late_payment_gamma_scale_days,
            size=n,
        ).astype(np.int64)
        + 1
    )
    # A lognormal distribution is parameterised so its median equals the
    # scenario's stated median arbitration delay.
    arbiter_mu = np.log(scenario.median_arbiter_delay_days)
    arbiter_delay_days = rng.lognormal(
        mean=arbiter_mu,
        sigma=scenario.arbiter_delay_sigma,
        size=n,
    )

    return Population(
        payment_state=payment_state,
        maturity_day=maturity_day,
        face_value_units=face_value_units,
        late_payment_delay_days=late_payment_delay_days,
        issuer_decision_u=rng.random(n),
        renewal_quality_u=rng.random(n),
        holder_decision_u=rng.random(n),
        dispute_merit_u=rng.random(n),
        archive_uptime_u=rng.random(n),
        arbiter_delay_days=arbiter_delay_days,
        dispute_filing_delay_days=rng.integers(
            config.dispute_filing_delay_min_days,
            config.dispute_filing_delay_max_days + 1,
            size=n,
            dtype=np.int64,
        ),
        direct_attempt_u=rng.random(n),
        bypass_u=rng.random(n),
    )
