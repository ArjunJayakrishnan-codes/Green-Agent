"""Sustainability Receipt generator."""

from __future__ import annotations

from datetime import datetime, timezone

from app.db.models import ExecutionAttemptRecord, TaskRecord
from app.schemas import MeasurementConfidence, MeasurementType, QualityStatus, SustainabilityReceipt


def _aggregate_measurement_type(attempts: list[ExecutionAttemptRecord]) -> MeasurementType:
    if not attempts:
        return MeasurementType.UNAVAILABLE
    types = {a.measurement_type for a in attempts}
    if types == {MeasurementType.MEASURED.value}:
        return MeasurementType.MEASURED
    if MeasurementType.UNAVAILABLE.value in types and len(types) == 1:
        return MeasurementType.UNAVAILABLE
    return MeasurementType.ESTIMATED


def _aggregate_confidence(attempts: list[ExecutionAttemptRecord]) -> MeasurementConfidence:
    if not attempts:
        return MeasurementConfidence.NONE
    order = {
        MeasurementConfidence.NONE.value: 0,
        MeasurementConfidence.LOW.value: 1,
        MeasurementConfidence.MEDIUM.value: 2,
        MeasurementConfidence.HIGH.value: 3,
    }
    weakest = min(attempts, key=lambda a: order.get(a.measurement_confidence, 0))
    return MeasurementConfidence(weakest.measurement_confidence)


def generate_sustainability_receipt(
    task: TaskRecord,
    adaptive_attempts: list[ExecutionAttemptRecord],
    baseline_attempt: ExecutionAttemptRecord | None = None,
    default_carbon_intensity_g_per_kwh: float = 475.0,
    default_carbon_intensity_source: str = "configured_default",
) -> SustainabilityReceipt:
    """Build a transparent, reproducible sustainability receipt from actual execution records."""
    path = [a.model for a in adaptive_attempts]
    initial_model = task.initial_model or (path[0] if path else "none")
    final_model = task.final_model or (path[-1] if path else "none")

    measured_energies = [a.energy_kwh for a in adaptive_attempts if a.energy_kwh is not None]
    total_energy = sum(measured_energies) if measured_energies else None

    measured_carbons = [a.carbon_kg for a in adaptive_attempts if a.carbon_kg is not None]
    total_carbon_kg = sum(measured_carbons) if measured_carbons else None
    total_carbon_g = total_carbon_kg * 1000.0 if total_carbon_kg is not None else None

    in_tokens = [a.input_tokens for a in adaptive_attempts if a.input_tokens is not None]
    out_tokens = [a.output_tokens for a in adaptive_attempts if a.output_tokens is not None]

    intensity_values = [
        a.carbon_intensity_g_per_kwh
        for a in adaptive_attempts
        if a.carbon_intensity_g_per_kwh is not None
    ]
    intensity = intensity_values[-1] if intensity_values else default_carbon_intensity_g_per_kwh

    intensity_sources = [
        a.carbon_intensity_source for a in adaptive_attempts if a.carbon_intensity_source
    ]
    intensity_source = (
        intensity_sources[-1] if intensity_sources else default_carbon_intensity_source
    )

    methods = sorted({a.measurement_method for a in adaptive_attempts})
    method_str = " + ".join(methods) if methods else "unavailable"

    limitations_list = list(dict.fromkeys(a.measurement_limitations for a in adaptive_attempts))
    limitations_str = (
        " | ".join(limitations_list)
        if limitations_list
        else "No energy measurement was captured for this task."
    )

    quality_status = (
        QualityStatus(task.quality_status) if task.quality_status else QualityStatus.ERROR
    )

    # Fair same-task baseline comparison (only populated when baseline actually ran)
    baseline_model = None
    baseline_type = None
    baseline_energy = None
    baseline_carbon = None
    baseline_latency = None
    energy_saved_kwh = None
    energy_saved_pct = None
    carbon_saved_kg = None
    latency_delta_ms = None

    if baseline_attempt is not None and baseline_attempt.status == "completed":
        baseline_model = baseline_attempt.model
        baseline_type = "measured_same_task"
        baseline_energy = baseline_attempt.energy_kwh
        baseline_carbon = baseline_attempt.carbon_kg
        baseline_latency = baseline_attempt.latency_ms
        latency_delta_ms = round(task.total_latency_ms - baseline_latency, 2)

        if total_energy is not None and baseline_energy is not None:
            energy_saved_kwh = round(baseline_energy - total_energy, 10)
            if baseline_energy > 0:
                energy_saved_pct = round(((baseline_energy - total_energy) / baseline_energy) * 100.0, 2)
        if total_carbon_kg is not None and baseline_carbon is not None:
            carbon_saved_kg = round(baseline_carbon - total_carbon_kg, 12)

    timestamp = (task.completed_at or datetime.now(timezone.utc)).isoformat()

    return SustainabilityReceipt(
        task_id=task.task_id,
        task_category=task.category,
        complexity=task.complexity_level or "unknown",
        complexity_score=round(task.complexity_score or 0.0, 4),
        routing_policy=task.routing_policy,
        quality_requirement=task.quality_requirement,
        initial_model=initial_model,
        final_model=final_model,
        escalated=task.escalated,
        escalation_count=task.escalation_count,
        escalation_path=path,
        escalation_reason=task.escalation_reason,
        total_latency_ms=round(task.total_latency_ms, 2),
        total_queue_wait_ms=round(task.total_queue_wait_ms, 2),
        total_input_tokens=sum(in_tokens) if in_tokens else None,
        total_output_tokens=sum(out_tokens) if out_tokens else None,
        energy_kwh=round(total_energy, 10) if total_energy is not None else None,
        carbon_kg=round(total_carbon_kg, 12) if total_carbon_kg is not None else None,
        carbon_g=round(total_carbon_g, 8) if total_carbon_g is not None else None,
        carbon_intensity_g_per_kwh=round(intensity, 3),
        carbon_intensity_source=intensity_source,
        measurement_type=_aggregate_measurement_type(adaptive_attempts),
        measurement_method=method_str,
        measurement_confidence=_aggregate_confidence(adaptive_attempts),
        measurement_limitations=limitations_str,
        quality_status=quality_status,
        quality_score=round(task.quality_score, 4) if task.quality_score is not None else None,
        baseline_model=baseline_model,
        baseline_type=baseline_type,
        baseline_energy_kwh=round(baseline_energy, 10) if baseline_energy is not None else None,
        baseline_carbon_kg=round(baseline_carbon, 12) if baseline_carbon is not None else None,
        baseline_latency_ms=round(baseline_latency, 2) if baseline_latency is not None else None,
        energy_saved_kwh=energy_saved_kwh,
        energy_saved_pct=energy_saved_pct,
        carbon_saved_kg=carbon_saved_kg,
        latency_delta_ms=latency_delta_ms,
        timestamp=timestamp,
    )
