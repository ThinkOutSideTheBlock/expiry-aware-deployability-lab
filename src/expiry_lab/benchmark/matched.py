"""Matched exogenous-trace replay between the v0.1 baseline and v0.3 systems.

The event-driven system currently implements the Contestable Recovery (P3)
lifecycle. This module therefore replays P3 decisions from the frozen v0.1
vector model into the five-system runtime, using identical claim-level inputs.
It does not claim an independent replication of the P3 agent decision model.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields, replace

import numpy as np
import pandas as pd

from expiry_lab.config import (
    DEFAULT_LAYERS,
    ModelConfig,
    ScenarioConfig,
)
from expiry_lab.config import (
    DEFAULT_SCENARIOS as DEFAULT_SCENARIO_CONFIGS,
)
from expiry_lab.event_engine import EventLoop, MessageTransport, SimTime, TransportConfig
from expiry_lab.population import Population, generate_population
from expiry_lab.simulation import simulate
from expiry_lab.systems import (
    DecisionStatus,
    EvidenceStatus,
    MultiSystemRuntime,
    OperationalStatus,
    PaymentStatus,
    TokenOperationStatus,
    TokenPaymentStatus,
)

DEFAULT_SEEDS: tuple[int, ...] = tuple(range(20261119, 20261129))
DEFAULT_SCENARIOS: tuple[str, ...] = ("baseline", "late_settlement", "archive_stress")
BASELINE_POLICY = "contestable_recovery"
BASELINE_LAYER_NAME = "system_no_bypass"


def _slice_population(population: Population, index: int) -> Population:
    """Return one claim while preserving every exogenous random draw."""
    return Population(
        **{
            item.name: getattr(population, item.name)[index : index + 1]
            for item in fields(Population)
        }
    )


def _payment_day(population: Population) -> int | None:
    state = int(population.payment_state[0])
    if state == 0:
        return int(population.maturity_day[0])
    if state == 1:
        return int(population.maturity_day[0] + population.late_payment_delay_days[0])
    if state == 2:
        return None
    raise ValueError(f"unexpected payment_state value: {state}")


def _replay_one_claim(
    population: Population,
    index: int,
    scenario: ScenarioConfig,
    config: ModelConfig,
    seed: int,
) -> dict[str, object]:
    """Replay one baseline P3 claim through the event-driven system.

    Policy/agent decisions, evidence retrieval outcome, and merit outcome are
    taken from the one-claim v0.1 simulation result. The event runtime is then
    asked to process those same facts across its independent system states.
    """
    claim = _slice_population(population, index)
    no_bypass_layer = replace(
        DEFAULT_LAYERS["system"],
        name=BASELINE_LAYER_NAME,
        bypass_probability=0.0,
    )
    baseline = simulate(
        population=claim,
        policy=BASELINE_POLICY,
        layer=no_bypass_layer,
        scenario=scenario,
        config=config,
    )

    maturity_day = int(claim.maturity_day[0])
    expiry_day = maturity_day + config.operational_validity_after_maturity_days
    payment_state_code = int(claim.payment_state[0])
    payment_state = ("on_time", "late", "default")[payment_state_code]
    payment_day = _payment_day(claim)

    renewal_requested = int(baseline["n_renewal_requests"]) == 1
    renewal_accepted = int(baseline["n_renewals_accepted"]) == 1
    baseline_renewal_effective = int(baseline["n_renewals_effective"]) == 1
    baseline_contestation_filed = int(baseline["n_disputes_filed"]) == 1
    baseline_evidence_retrieved = int(baseline["n_evidence_retrieved"]) == 1
    baseline_contestation_upheld = int(baseline["n_disputes_upheld"]) == 1

    renewal_request_day = expiry_day - config.renewal_lead_days
    baseline_contestation_start_day = expiry_day + (
        config.renewal_extension_days if baseline_renewal_effective else 0
    )
    filing_day = baseline_contestation_start_day + int(
        claim.dispute_filing_delay_days[0]
    )

    # Force the archive's deterministic availability boundary to replay the
    # baseline's realised retrieval draw. The event model has no stochastic
    # archive-uptime sampler yet; this is a matched-trace input, not calibration.
    if baseline_contestation_filed and baseline_evidence_retrieved:
        evidence_available_until_day = filing_day
    elif baseline_contestation_filed:
        evidence_available_until_day = max(0, filing_day - 1)
    else:
        evidence_available_until_day = expiry_day + config.contestation_window_days

    transport = MessageTransport(TransportConfig(seed=int(seed)))
    runtime = MultiSystemRuntime(EventLoop(), transport)
    claim_id = f"matched-{seed}-{index}"
    runtime.issue_claim(
        claim_id=claim_id,
        at=SimTime(0),
        due_day=maturity_day,
        operational_expiry_day=expiry_day,
        evidence_available_until_day=evidence_available_until_day,
        amount=float(claim.face_value_units[0]),
        evidence_id=f"evidence-{seed}-{index}",
    )
    initial_run = runtime.run()
    runtime.schedule_expiry_check(claim_id=claim_id)

    if renewal_requested:
        runtime.request_renewal(
            claim_id=claim_id,
            at=SimTime(renewal_request_day),
            request_id=f"renewal-{seed}-{index}",
            extension_days=config.renewal_extension_days,
            lead_days=config.renewal_lead_days,
            approved=renewal_accepted,
        )

    if payment_day is not None:
        runtime.request_payment_settlement(
            claim_id=claim_id,
            at=SimTime(payment_day),
            request_id=f"settlement-{seed}-{index}",
        )
        # Phase 1 ensures same-day payment facts have reached Token Enforcement
        # before the operational attempt is evaluated.
        runtime.request_token_operation(
            claim_id=claim_id,
            at=SimTime(payment_day, phase=1),
            operation_id=f"payment-operation-{seed}-{index}",
        )

    run_results = [initial_run]

    def run_until(time: SimTime | None = None) -> None:
        result = runtime.run(until=time)
        run_results.append(result)

    run_until(SimTime.end_of_day(expiry_day))
    token_after_original_expiry = runtime.token_enforcement.claims[claim_id]
    event_renewal_effective = (
        token_after_original_expiry.operational_expiry_day > expiry_day
    )
    event_contestation_start_day = token_after_original_expiry.operational_expiry_day

    if event_renewal_effective:
        run_until(SimTime.end_of_day(event_contestation_start_day))

    event_case_id = f"contestation-{seed}-{index}"
    event_recovery_filing_attempted = False
    event_recovery_skip_reason: str | None = None

    if baseline_contestation_filed:
        # Process any payment fact that occurs before/on the filing day before
        # asking the runtime to accept a recovery filing.
        run_until(SimTime(filing_day))
        token_before_filing = runtime.token_enforcement.claims[claim_id]
        if (
            token_before_filing.operational_status is OperationalStatus.EXPIRED
            and token_before_filing.payment_status is TokenPaymentStatus.UNPAID
        ):
            event_recovery_filing_attempted = True
            runtime.file_recovery_contestation(
                claim_id=claim_id,
                at=SimTime(filing_day),
                contestation_id=event_case_id,
                model_merit_outcome=baseline_contestation_upheld,
                extension_days=config.renewal_extension_days,
                contestation_window_days=config.contestation_window_days,
            )
            run_until(SimTime(filing_day, phase=1))
        elif token_before_filing.payment_status is TokenPaymentStatus.SETTLED:
            event_recovery_skip_reason = "payment_settled_on_or_before_filing"
        else:
            event_recovery_skip_reason = "token_not_expired_at_filing"

    if payment_day is not None:
        operation_time = SimTime(payment_day, phase=1)
        if runtime.event_loop.current_time < operation_time:
            run_until(operation_time)

    final_run = runtime.run()
    run_results.append(final_run)

    event_payment = runtime.payment.claims[claim_id]
    event_token = runtime.token_enforcement.claims[claim_id]
    event_case = runtime.adjudication.cases.get(event_case_id)
    event_operation = (
        event_token.operation_records[-1] if event_token.operation_records else None
    )
    reconciliation = runtime.reconcile_claim(claim_id)

    baseline_operation_allowed: bool | None
    if payment_state_code == 0:
        baseline_operation_allowed = True
    elif payment_state_code == 1:
        baseline_operation_allowed = float(baseline["late_settlement_success_rate"]) == 1.0
    else:
        baseline_operation_allowed = None

    event_operation_allowed = (
        event_operation.status is TokenOperationStatus.ACCEPTED
        if event_operation is not None
        else None
    )

    # The event Adjudication adapter currently resolves evidence-backed merit
    # immediately. v0.1 waits for a stochastic (fractional-day) adjudicator
    # delay. Exclude upheld cases whose payment occurs at/after filing from the
    # strict operation-permission parity denominator until that clock is added.
    adjudication_timing_excluded = bool(
        baseline_contestation_upheld
        and payment_day is not None
        and payment_day >= filing_day
    )
    operation_parity_eligible = (
        payment_day is not None and not adjudication_timing_excluded
    )
    operation_permission_match = (
        bool(baseline_operation_allowed == event_operation_allowed)
        if operation_parity_eligible
        else None
    )

    expected_event_case = bool(
        baseline_contestation_filed
        and (payment_day is None or payment_day > filing_day)
    )
    event_case_exists = event_case is not None
    recovery_case_expectation_match = event_case_exists == expected_event_case

    evidence_parity_eligible = expected_event_case and event_case is not None
    evidence_retrieval_match = (
        (event_case.evidence_status is EvidenceStatus.AVAILABLE)
        == baseline_evidence_retrieved
        if evidence_parity_eligible
        else None
    )
    decision_parity_eligible = (
        evidence_parity_eligible and baseline_evidence_retrieved
    )
    event_decision_upheld = (
        event_case.decision_status is DecisionStatus.UPHELD
        if event_case is not None
        else None
    )
    decision_outcome_match = (
        event_decision_upheld == baseline_contestation_upheld
        if decision_parity_eligible
        else None
    )
    recovery_application_match = (
        (event_token.recovery_count == 1) == baseline_contestation_upheld
        if expected_event_case and baseline_evidence_retrieved
        else None
    )

    return {
        "scenario": scenario.name,
        "seed": int(seed),
        "claim_index": int(index),
        "claim_id": claim_id,
        "payment_state": payment_state,
        "maturity_day": maturity_day,
        "original_expiry_day": expiry_day,
        "payment_day": payment_day,
        "baseline_policy": BASELINE_POLICY,
        "baseline_layer": BASELINE_LAYER_NAME,
        "baseline_cash_settled": payment_day is not None,
        "event_cash_settled": event_payment.status is PaymentStatus.SETTLED,
        "cash_fact_match": (
            event_payment.status is PaymentStatus.SETTLED
        ) == (payment_day is not None),
        "baseline_renewal_requested": renewal_requested,
        "baseline_renewal_effective": baseline_renewal_effective,
        "event_renewal_effective": event_renewal_effective,
        "renewal_effective_match": (
            baseline_renewal_effective == event_renewal_effective
        ),
        "baseline_contestation_filed": baseline_contestation_filed,
        "baseline_evidence_retrieved": baseline_evidence_retrieved,
        "baseline_contestation_upheld": baseline_contestation_upheld,
        "filing_day": filing_day if baseline_contestation_filed else None,
        "event_recovery_filing_attempted": event_recovery_filing_attempted,
        "event_recovery_skip_reason": event_recovery_skip_reason,
        "event_recovery_case_exists": event_case_exists,
        "expected_event_recovery_case": expected_event_case,
        "recovery_case_expectation_match": recovery_case_expectation_match,
        "event_evidence_retrieved": (
            event_case.evidence_status is EvidenceStatus.AVAILABLE
            if event_case is not None
            else None
        ),
        "evidence_parity_eligible": evidence_parity_eligible,
        "evidence_retrieval_match": evidence_retrieval_match,
        "event_decision_upheld": event_decision_upheld,
        "decision_parity_eligible": decision_parity_eligible,
        "decision_outcome_match": decision_outcome_match,
        "event_recovery_applied": event_token.recovery_count == 1,
        "recovery_application_match": recovery_application_match,
        "baseline_operation_allowed": baseline_operation_allowed,
        "event_operation_allowed": event_operation_allowed,
        "operation_parity_eligible": operation_parity_eligible,
        "adjudication_timing_excluded": adjudication_timing_excluded,
        "operation_permission_match": operation_permission_match,
        "event_operation_status": (
            event_operation.status.value if event_operation is not None else None
        ),
        "reconciliation_status": reconciliation.status.value,
        "event_events_processed": sum(item.events_processed for item in run_results),
        "event_duplicates_dropped": sum(item.duplicates_dropped for item in run_results),
        "event_pending_events": len(runtime.event_loop),
        "event_final_time_day": runtime.event_loop.current_time.day,
    }


def run_matched_benchmark(
    config: ModelConfig | None = None,
    seeds: Iterable[int] = DEFAULT_SEEDS,
    scenario_names: Iterable[str] = DEFAULT_SCENARIOS,
    claims_per_cell: int = 128,
) -> pd.DataFrame:
    """Run a deterministic, common-random-input P3 replay benchmark.

    Each scenario/seed cell generates the full configured v0.1 population,
    selects a deterministic sample without replacement, and feeds the same
    claim-level exogenous draws and realised P3 decisions to the event runtime.
    """
    config = config or ModelConfig()
    config.validate()
    seed_values = [int(seed) for seed in seeds]
    selected_scenarios = list(scenario_names)
    if not seed_values:
        raise ValueError("at least one seed is required")
    if not selected_scenarios:
        raise ValueError("at least one scenario is required")
    if claims_per_cell <= 0 or claims_per_cell > config.n_claims:
        raise ValueError("claims_per_cell must be between 1 and config.n_claims")

    rows: list[dict[str, object]] = []
    for scenario_name in selected_scenarios:
        if scenario_name not in DEFAULT_SCENARIO_CONFIGS:
            raise ValueError(f"Unknown scenario: {scenario_name}")
        scenario = DEFAULT_SCENARIO_CONFIGS[scenario_name]
        scenario.validate()
        for seed in seed_values:
            population = generate_population(seed, scenario, config)
            selector = np.random.default_rng(seed ^ 0x5F3759DF)
            sample_indices = selector.choice(
                population.n, size=claims_per_cell, replace=False
            )
            for raw_index in sample_indices:
                rows.append(
                    _replay_one_claim(
                        population=population,
                        index=int(raw_index),
                        scenario=scenario,
                        config=config,
                        seed=seed,
                    )
                )
    return pd.DataFrame(rows)


def summarise_matched_benchmark(rows: pd.DataFrame) -> pd.DataFrame:
    """Summarise exact-parity rates and the predeclared non-comparable strata."""
    required = {
        "scenario",
        "cash_fact_match",
        "renewal_effective_match",
        "operation_parity_eligible",
        "operation_permission_match",
        "recovery_case_expectation_match",
        "evidence_parity_eligible",
        "evidence_retrieval_match",
        "decision_parity_eligible",
        "decision_outcome_match",
        "reconciliation_status",
        "adjudication_timing_excluded",
        "event_pending_events",
    }
    missing = required.difference(rows.columns)
    if missing:
        raise ValueError(f"Matched benchmark is missing columns: {sorted(missing)}")
    if rows.empty:
        raise ValueError("Matched benchmark result is empty")

    def _rate(frame: pd.DataFrame, column: str, eligible: str | None = None) -> float:
        selected = frame
        if eligible is not None:
            selected = selected[selected[eligible].astype(bool)]
        values = selected[column].dropna()
        return float(values.astype(bool).mean()) if not values.empty else float("nan")

    grouping = [("overall", rows)] + [
        (str(name), group) for name, group in rows.groupby("scenario", sort=True)
    ]
    summary_rows: list[dict[str, object]] = []
    for scenario_name, frame in grouping:
        summary_rows.append(
            {
                "scenario": scenario_name,
                "n_traces": len(frame),
                "cash_fact_parity_rate": _rate(frame, "cash_fact_match"),
                "renewal_effective_parity_rate": _rate(
                    frame, "renewal_effective_match"
                ),
                "operation_permission_parity_rate": _rate(
                    frame, "operation_permission_match", "operation_parity_eligible"
                ),
                "operation_permission_eligible_n": int(
                    frame["operation_parity_eligible"].astype(bool).sum()
                ),
                "recovery_case_expectation_match_rate": _rate(
                    frame, "recovery_case_expectation_match"
                ),
                "evidence_retrieval_parity_rate": _rate(
                    frame, "evidence_retrieval_match", "evidence_parity_eligible"
                ),
                "evidence_parity_eligible_n": int(
                    frame["evidence_parity_eligible"].astype(bool).sum()
                ),
                "decision_outcome_parity_rate": _rate(
                    frame, "decision_outcome_match", "decision_parity_eligible"
                ),
                "decision_parity_eligible_n": int(
                    frame["decision_parity_eligible"].astype(bool).sum()
                ),
                "reconciliation_consistency_rate": float(
                    (frame["reconciliation_status"] == "consistent").mean()
                ),
                "adjudication_timing_excluded_n": int(
                    frame["adjudication_timing_excluded"].astype(bool).sum()
                ),
                "pending_events_n": int(frame["event_pending_events"].sum()),
            }
        )
    return pd.DataFrame(summary_rows)


def write_matched_outputs(
    rows: pd.DataFrame,
    output_dir: str,
    *,
    config: ModelConfig,
    seeds: Iterable[int],
    scenario_names: Iterable[str],
    claims_per_cell: int,
    source_commit: str | None = None,
    overwrite: bool = False,
) -> dict[str, str]:
    """Write matched claim rows, scenario summaries, and a provenance manifest."""
    import hashlib
    import json
    import platform
    import subprocess
    from dataclasses import asdict
    from datetime import datetime, timezone
    from pathlib import Path

    import numpy

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    output_paths = {
        "claims": destination / "matched_claims.csv",
        "summary": destination / "matched_summary.csv",
        "manifest": destination / "run_manifest.json",
    }
    existing = [str(path) for path in output_paths.values() if path.exists()]
    if existing and not overwrite:
        raise FileExistsError(
            "Refusing to overwrite existing benchmark outputs: " + ", ".join(existing)
        )

    repo_root: Path | None = None
    source_branch = "unavailable"
    source_worktree_dirty: bool | None = None
    source_file_sha256: dict[str, str] = {}
    try:
        root_result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
        )
        repo_root = Path(root_result.stdout.strip()).resolve()
        if source_commit is None:
            commit_result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
                cwd=repo_root,
            )
            source_commit = commit_result.stdout.strip()
        branch_result = subprocess.run(
            ["git", "branch", "--show-current"],
            check=True,
            capture_output=True,
            text=True,
            cwd=repo_root,
        )
        source_branch = branch_result.stdout.strip() or "detached"
        status_result = subprocess.run(
            ["git", "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
            cwd=repo_root,
        )
        source_worktree_dirty = bool(status_result.stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        if source_commit is None:
            source_commit = "unavailable"
        # Unit tests and source archives may run without a .git directory.
        # Still fingerprint the source files relative to the current project.
        repo_root = Path.cwd().resolve()

    if repo_root is not None:
        source_candidates = sorted((repo_root / "src" / "expiry_lab").rglob("*.py"))
        source_candidates.extend(
            repo_root / relative
            for relative in (
                "scripts/run_v030_matched_benchmark.py",
                "scripts/validate_v030_matched_benchmark.py",
            )
            if (repo_root / relative).is_file()
        )
        for source_path in source_candidates:
            if "__pycache__" in source_path.parts:
                continue
            relative_path = source_path.relative_to(repo_root).as_posix()
            source_file_sha256[relative_path] = hashlib.sha256(
                source_path.read_bytes()
            ).hexdigest()

    # Capture source state before writing benchmark outputs so the dirty-tree
    # flag describes the source worktree, not the newly generated artefacts.
    rows.to_csv(output_paths["claims"], index=False)
    summary = summarise_matched_benchmark(rows)
    summary.to_csv(output_paths["summary"], index=False)

    selected_seeds = [int(seed) for seed in seeds]
    selected_scenarios = [str(name) for name in scenario_names]
    manifest: dict[str, object] = {
        "benchmark": "v0.3.0_matched_baseline_replay",
        "schema_version": 2,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_git_commit": source_commit,
        "source_branch": source_branch,
        "source_worktree_dirty": source_worktree_dirty,
        "source_file_sha256": source_file_sha256,
        "baseline_release": "v0.1.0",
        "baseline_specification": "v0.2.0",
        "event_simulator_milestone": "v0.3.0",
        "baseline_policy": BASELINE_POLICY,
        "baseline_enforcement_reference": {
            "name": BASELINE_LAYER_NAME,
            "base_layer": "system",
            "bypass_probability": 0.0,
            "rationale": "Disable bypass so the shared operational gate is compared directly.",
        },
        "sampling": {
            "population_size_per_scenario_seed": config.n_claims,
            "claims_per_scenario_seed": claims_per_cell,
            "sampling": "numpy.default_rng(seed XOR 0x5F3759DF).choice without replacement",
            "seed_values": selected_seeds,
            "scenario_names": selected_scenarios,
            "expected_trace_count": len(selected_seeds)
            * len(selected_scenarios)
            * claims_per_cell,
        },
        "event_transport": {
            "min_latency_days": 0,
            "max_latency_days": 0,
            "duplicate_probability": 0.0,
            "failure_probability": 0.0,
            "max_retries": 0,
            "purpose": "Clean-delivery matched arm; transport faults are not injected here.",
        },
        "matched_replay_contract": {
            "same_exogenous_population_draws": True,
            "same_realised_p3_renewal_decisions": True,
            "same_realised_p3_filing_evidence_and_merit_outcomes": True,
            "event_decisions_independently_reestimated": False,
            "adjudication_processing_delay_in_event_runtime": 0,
        },
        "known_non_comparable_dimensions": [
            (
                "v0.1 adjudicator delay is continuous/fractional-day; "
                "v0.3 adjudication is immediate after evidence response."
            ),
            (
                "Operation-permission parity excludes upheld-contestation traces with "
                "payment on/after filing day because adjudication timing is not matched."
            ),
            (
                "A baseline contestation filed after a cash payment may be skipped by the "
                "event runtime because recovery intake requires the local claim to remain unpaid."
            ),
            (
                "The event runtime does not yet model the v0.1 probabilistic direct-path "
                "bypass or cost ledger."
            ),
            (
                "The event arm replays realised v0.1 P3 decisions; it does not independently "
                "reproduce issuer/holder choice models."
            ),
        ],
        "model_configuration": asdict(config),
        "scenario_assumptions": {
            name: asdict(DEFAULT_SCENARIO_CONFIGS[name]) for name in selected_scenarios
        },
        "environment": {
            "python": platform.python_version(),
            "numpy": numpy.__version__,
            "pandas": pd.__version__,
        },
        "interpretation": (
            "Synthetic, matched-input engineering replay. Exact parity is reported only for "
            "shared definitions and predeclared comparable subsets; this is not empirical "
            "validation or proof of protocol correctness."
        ),
    }
    output_paths["manifest"].write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {name: str(path) for name, path in output_paths.items()}
