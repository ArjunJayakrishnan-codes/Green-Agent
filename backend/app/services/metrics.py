"""Metrics aggregation and observed model performance statistics from SQLite."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.db.models import ExecutionAttemptRecord, TaskRecord
from app.schemas import (
    EnergyTimeseriesPoint,
    MetricsResponse,
    ModelPerformanceStat,
    QualityStatus,
    TaskStatus,
)
from app.services.router import ObservedModelStats


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    sorted_vals = sorted(values)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    return round(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f), 2)


def get_observed_model_stats(db: Session) -> dict[str, ObservedModelStats]:
    """Return observed stats keyed by `(model|complexity_level)` AND plain `model`.

    `model|complexity_level` prevents LOW QA runs from inflating MEDIUM/HIGH quality
    estimates, while per-token energy/latency rates let the router anchor unmeasured
    models using a physical parameter-scaling law (zero hardcoded model wattage).
    """
    stmt = (
        select(ExecutionAttemptRecord, TaskRecord.complexity_level)
        .join(TaskRecord, ExecutionAttemptRecord.task_id == TaskRecord.task_id)
        .where(ExecutionAttemptRecord.status == "completed")
    )
    rows = db.execute(stmt).all()

    grouped_by_tier: dict[str, list[ExecutionAttemptRecord]] = defaultdict(list)
    grouped_by_model: dict[str, list[ExecutionAttemptRecord]] = defaultdict(list)
    for attempt, complexity_level in rows:
        grouped_by_model[attempt.model].append(attempt)
        if complexity_level:
            grouped_by_tier[f"{attempt.model}|{complexity_level}"].append(attempt)

    def _summarize(model: str, attempts: list[ExecutionAttemptRecord]) -> ObservedModelStats:
        latencies = [a.latency_ms for a in attempts if a.latency_ms is not None and a.latency_ms > 0]
        energies = [a.energy_kwh for a in attempts if a.energy_kwh is not None and a.energy_kwh > 0]
        qualities = [a.quality_score for a in attempts if a.quality_score is not None]
        accepted = sum(1 for a in attempts if a.quality_status == QualityStatus.ACCEPTED.value)

        # Compute empirical per-output-token energy & latency rates (real hardware physics!)
        e_per_tok = [
            a.energy_kwh / float(a.output_tokens)
            for a in attempts
            if a.energy_kwh and a.energy_kwh > 0 and a.output_tokens and a.output_tokens >= 5
        ]
        ms_per_tok = [
            a.latency_ms / float(a.output_tokens)
            for a in attempts
            if a.latency_ms and a.latency_ms > 0 and a.output_tokens and a.output_tokens >= 5
        ]
        return ObservedModelStats(
            model=model,
            run_count=len(attempts),
            accepted_count=accepted,
            avg_quality_score=(sum(qualities) / len(qualities)) if qualities else None,
            avg_energy_kwh=(sum(energies) / len(energies)) if energies else None,
            p95_latency_ms=_percentile(latencies, 95.0),
            avg_energy_kwh_per_output_token=(sum(e_per_tok) / len(e_per_tok)) if e_per_tok else None,
            avg_ms_per_output_token=(sum(ms_per_tok) / len(ms_per_tok)) if ms_per_tok else None,
        )

    result: dict[str, ObservedModelStats] = {}
    for model, attempts in grouped_by_model.items():
        result[model] = _summarize(model, attempts)
    for key, attempts in grouped_by_tier.items():
        result[key] = _summarize(key.split("|", 1)[0], attempts)
    return result


def get_carbon_used_last_hour_g(db: Session) -> float:
    """Sum measured/estimated carbon (grams) emitted over the rolling past 60 minutes."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
    rows = db.scalars(
        select(ExecutionAttemptRecord).where(
            ExecutionAttemptRecord.created_at >= cutoff,
            ExecutionAttemptRecord.carbon_kg.is_not(None),
        )
    ).all()
    total_kg = sum(a.carbon_kg or 0.0 for a in rows)
    return total_kg * 1000.0


def compute_metrics(
    db: Session,
    settings: Settings,
    available_models: set[str],
    dual_lambda: float = 0.0,
) -> MetricsResponse:
    """Aggregate dashboard metrics honestly from persisted SQLite tasks and attempts."""
    tasks = db.scalars(
        select(TaskRecord)
        .options(selectinload(TaskRecord.attempts))
        .order_by(TaskRecord.created_at.asc())
    ).all()

    total_tasks = len(tasks)
    completed_tasks = [t for t in tasks if t.status == TaskStatus.COMPLETED.value]
    failed_tasks = [t for t in tasks if t.status == TaskStatus.FAILED.value]
    in_progress_tasks = [
        t
        for t in tasks
        if t.status not in {TaskStatus.COMPLETED.value, TaskStatus.FAILED.value}
    ]

    total_energy_kwh = sum(t.energy_kwh or 0.0 for t in completed_tasks)
    total_carbon_kg = sum(t.carbon_kg or 0.0 for t in completed_tasks)
    latencies = [t.total_latency_ms for t in completed_tasks if t.total_latency_ms > 0]
    avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else None
    p95_latency_ms = _percentile(latencies, 95.0)

    escalation_rate = (
        round((sum(1 for t in completed_tasks if t.escalated) / len(completed_tasks)) * 100.0, 2)
        if completed_tasks
        else None
    )
    quality_success_rate = (
        round(
            (
                sum(
                    1
                    for t in completed_tasks
                    if t.quality_status == QualityStatus.ACCEPTED.value
                )
                / len(completed_tasks)
            )
            * 100.0,
            2,
        )
        if completed_tasks
        else None
    )

    # Fair paired baseline comparison (ONLY tasks where largest model actually ran on the same prompt)
    paired_adaptive_energy = 0.0
    paired_baseline_energy = 0.0
    paired_adaptive_carbon = 0.0
    paired_baseline_carbon = 0.0
    paired_latency_deltas: list[float] = []
    measured_baseline_count = 0

    measurement_counter: Counter[str] = Counter()
    complexity_counter: Counter[str] = Counter()
    category_counter: Counter[str] = Counter()
    timeseries: list[EnergyTimeseriesPoint] = []

    for task in tasks:
        if task.complexity_level:
            complexity_counter[task.complexity_level] += 1
        category_counter[task.category] += 1
        measurement_counter[task.measurement_type or "unavailable"] += 1

        if task.status != TaskStatus.COMPLETED.value:
            continue

        baseline_attempt = next(
            (a for a in task.attempts if a.is_baseline and a.status == "completed"),
            None,
        )
        if baseline_attempt is not None:
            measured_baseline_count += 1
            paired_latency_deltas.append(task.total_latency_ms - baseline_attempt.latency_ms)
            if task.energy_kwh is not None and baseline_attempt.energy_kwh is not None:
                paired_adaptive_energy += task.energy_kwh
                paired_baseline_energy += baseline_attempt.energy_kwh
            if task.carbon_kg is not None and baseline_attempt.carbon_kg is not None:
                paired_adaptive_carbon += task.carbon_kg
                paired_baseline_carbon += baseline_attempt.carbon_kg

        timeseries.append(
            EnergyTimeseriesPoint(
                task_id=task.task_id,
                timestamp=(task.completed_at or task.created_at).isoformat(),
                energy_kwh=round(task.energy_kwh, 10) if task.energy_kwh is not None else None,
                carbon_g=round((task.carbon_kg or 0.0) * 1000.0, 8)
                if task.carbon_kg is not None
                else None,
                baseline_energy_kwh=round(baseline_attempt.energy_kwh, 10)
                if baseline_attempt and baseline_attempt.energy_kwh is not None
                else None,
                latency_ms=round(task.total_latency_ms, 2),
                model=task.final_model,
                complexity=task.complexity_level,
            )
        )

    paired_energy_saved_kwh = None
    paired_energy_saved_pct = None
    paired_carbon_saved_kg = None
    paired_avg_latency_delta_ms = None
    if measured_baseline_count > 0:
        paired_avg_latency_delta_ms = round(
            sum(paired_latency_deltas) / len(paired_latency_deltas), 2
        )
        if paired_baseline_energy > 0:
            paired_energy_saved_kwh = round(paired_baseline_energy - paired_adaptive_energy, 10)
            paired_energy_saved_pct = round(
                ((paired_baseline_energy - paired_adaptive_energy) / paired_baseline_energy) * 100.0,
                2,
            )
            paired_carbon_saved_kg = round(paired_baseline_carbon - paired_adaptive_carbon, 12)

    # Model-level stats across all completed execution attempts (adaptive + baseline)
    all_attempts = db.scalars(select(ExecutionAttemptRecord)).all()
    grouped_attempts: dict[str, list[ExecutionAttemptRecord]] = defaultdict(list)
    for att in all_attempts:
        grouped_attempts[att.model].append(att)

    configured_tier_map = {name: tier for tier, name in settings.tier_models}
    ordered_models = list(dict.fromkeys([name for _, name in settings.tier_models] + sorted(grouped_attempts.keys())))

    model_stats: list[ModelPerformanceStat] = []
    for model in ordered_models:
        atts = [a for a in grouped_attempts.get(model, []) if a.status == "completed"]
        run_count = len(atts)
        accepted_count = sum(1 for a in atts if a.quality_status == QualityStatus.ACCEPTED.value)
        lats = [a.latency_ms for a in atts]
        ens = [a.energy_kwh for a in atts if a.energy_kwh is not None]
        carbs = [a.carbon_kg for a in atts if a.carbon_kg is not None]
        quals = [a.quality_score for a in atts if a.quality_score is not None]
        tps = [a.tokens_per_second for a in atts if a.tokens_per_second is not None]

        model_stats.append(
            ModelPerformanceStat(
                model=model,
                tier=configured_tier_map.get(model, "custom"),
                configured_tier=model in configured_tier_map,
                available=model in available_models,
                run_count=run_count,
                accepted_count=accepted_count,
                acceptance_rate=round((accepted_count / run_count) * 100.0, 2) if run_count else None,
                avg_latency_ms=round(sum(lats) / len(lats), 2) if lats else None,
                p95_latency_ms=_percentile(lats, 95.0),
                avg_energy_kwh=round(sum(ens) / len(ens), 10) if ens else None,
                avg_carbon_kg=round(sum(carbs) / len(carbs), 12) if carbs else None,
                avg_quality_score=round(sum(quals) / len(quals), 4) if quals else None,
                avg_tokens_per_second=round(sum(tps) / len(tps), 2) if tps else None,
                total_energy_kwh=round(sum(ens), 10) if ens else None,
                total_carbon_kg=round(sum(carbs), 12) if carbs else None,
            )
        )

    # Secondary reference estimate (clearly labeled): only if we have actual measured runs of MODEL_LARGE
    estimated_reference_savings_pct = None
    large_stat = next((m for m in model_stats if m.model == settings.model_large), None)
    adaptive_energy_tasks = [t for t in completed_tasks if t.energy_kwh is not None and t.routing_policy != "largest_baseline"]
    if large_stat and large_stat.avg_energy_kwh and large_stat.avg_energy_kwh > 0 and adaptive_energy_tasks:
        ref_total = large_stat.avg_energy_kwh * len(adaptive_energy_tasks)
        actual_total = sum(t.energy_kwh or 0.0 for t in adaptive_energy_tasks)
        estimated_reference_savings_pct = round(((ref_total - actual_total) / ref_total) * 100.0, 2)

    if measured_baseline_count > 0:
        baseline_note = (
            f"Paired savings compare GreenAgent adaptive execution against running '{settings.model_large}' "
            f"on the exact same {measured_baseline_count} task(s). "
            "Reference savings (when shown) use the observed average energy of completed "
            f"'{settings.model_large}' runs as an estimate — not a per-task paired measurement."
        )
    elif estimated_reference_savings_pct is not None:
        baseline_note = (
            f"No paired same-task baseline runs recorded yet. Reference savings compare adaptive tasks "
            f"against the observed average energy of '{settings.model_large}' ({large_stat.run_count} run(s)). "
            "Enable 'Run Baseline' on tasks for rigorous same-task comparisons."
        )
    else:
        baseline_note = (
            f"No measured baseline runs of '{settings.model_large}' recorded yet. "
            "Savings are omitted rather than estimated from hardcoded assumptions. "
            "Submit a task with 'Run Baseline' enabled to generate a defensible comparison."
        )

    carbon_used_1h_g = get_carbon_used_last_hour_g(db)
    budget_g = settings.carbon_budget_g_per_hour
    budget_pct = round((carbon_used_1h_g / budget_g) * 100.0, 2) if budget_g > 0 else 0.0

    return MetricsResponse(
        total_tasks=total_tasks,
        completed_tasks=len(completed_tasks),
        failed_tasks=len(failed_tasks),
        in_progress_tasks=len(in_progress_tasks),
        total_energy_kwh=round(total_energy_kwh, 10),
        total_carbon_kg=round(total_carbon_kg, 12),
        total_carbon_g=round(total_carbon_kg * 1000.0, 8),
        avg_latency_ms=avg_latency_ms,
        p95_latency_ms=p95_latency_ms,
        escalation_rate=escalation_rate,
        quality_success_rate=quality_success_rate,
        measured_baseline_count=measured_baseline_count,
        paired_energy_saved_kwh=paired_energy_saved_kwh,
        paired_energy_saved_pct=paired_energy_saved_pct,
        paired_carbon_saved_kg=paired_carbon_saved_kg,
        paired_avg_latency_delta_ms=paired_avg_latency_delta_ms,
        estimated_reference_savings_pct=estimated_reference_savings_pct,
        baseline_methodology_note=baseline_note,
        measurement_breakdown=dict(measurement_counter),
        complexity_distribution=dict(complexity_counter),
        category_distribution=dict(category_counter),
        model_stats=model_stats,
        timeseries=timeseries[-50:],
        carbon_budget={
            "budget_g_per_hour": budget_g,
            "used_last_hour_g": round(carbon_used_1h_g, 8),
            "utilization_pct": budget_pct,
            "dual_lambda": round(dual_lambda, 4),
            "note": "GreenAgent online soft carbon-budget pressure.",
        },
    )
