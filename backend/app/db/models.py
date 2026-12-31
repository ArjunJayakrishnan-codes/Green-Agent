"""SQLAlchemy ORM models for GreenAgent persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TaskRecord(Base):
    __tablename__ = "tasks"

    task_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    status_detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    category_inferred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quality_requirement: Mapped[str] = mapped_column(String(32), nullable=False)
    routing_policy: Mapped[str] = mapped_column(String(32), nullable=False)
    max_escalations: Mapped[int] = mapped_column(Integer, default=2, nullable=False)

    # Classification
    complexity_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    complexity_level: Mapped[str | None] = mapped_column(String(16), index=True, nullable=True)
    complexity_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Routing
    routing_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Execution summary (adaptive path only; baseline stored in attempts with is_baseline=True)
    initial_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    final_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    final_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    escalation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    total_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_queue_wait_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Energy & Carbon summary (adaptive path)
    energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbon_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    measurement_type: Mapped[str] = mapped_column(String(32), default="unavailable", nullable=False)
    measurement_method: Mapped[str | None] = mapped_column(String(128), nullable=True)
    measurement_confidence: Mapped[str] = mapped_column(String(32), default="none", nullable=False)

    # Quality summary
    quality_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    attempts: Mapped[list["ExecutionAttemptRecord"]] = relationship(
        "ExecutionAttemptRecord",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="ExecutionAttemptRecord.attempt_number",
    )
    receipt: Mapped["SustainabilityReceiptRecord | None"] = relationship(
        "SustainabilityReceiptRecord",
        back_populates="task",
        uselist=False,
        cascade="all, delete-orphan",
    )


class ExecutionAttemptRecord(Base):
    __tablename__ = "execution_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("tasks.task_id", ondelete="CASCADE"), index=True, nullable=False
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    is_baseline: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)

    model: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    tier: Mapped[str] = mapped_column(String(32), nullable=False)
    routing_reason: Mapped[str] = mapped_column(Text, nullable=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False)  # completed | error
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    queue_wait_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_per_second: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Energy & Carbon
    energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbon_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    cpu_energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    ram_energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu_energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    cpu_power_w: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbon_intensity_g_per_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbon_intensity_source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    measurement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    measurement_method: Mapped[str] = mapped_column(String(128), nullable=False)
    measurement_confidence: Mapped[str] = mapped_column(String(32), nullable=False)
    measurement_limitations: Mapped[str] = mapped_column(Text, nullable=False)
    energy_raw_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Quality
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    quality_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Escalation
    escalated_after: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    task: Mapped["TaskRecord"] = relationship("TaskRecord", back_populates="attempts")


class SustainabilityReceiptRecord(Base):
    __tablename__ = "sustainability_receipts"

    task_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("tasks.task_id", ondelete="CASCADE"), primary_key=True
    )
    receipt_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    task: Mapped["TaskRecord"] = relationship("TaskRecord", back_populates="receipt")


class ExperimentRecord(Base):
    __tablename__ = "experiments"

    experiment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    suite_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    status_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    policies_json: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    prompts_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    environment_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    total_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[list["ExperimentItemRecord"]] = relationship(
        "ExperimentItemRecord",
        back_populates="experiment",
        cascade="all, delete-orphan",
        order_by="ExperimentItemRecord.id",
    )


class ExperimentItemRecord(Base):
    __tablename__ = "experiment_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiments.experiment_id", ondelete="CASCADE"), index=True, nullable=False
    )
    prompt_id: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_tier: Mapped[str | None] = mapped_column(String(16), nullable=True)
    policy: Mapped[str] = mapped_column(String(32), nullable=False)
    task_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("tasks.task_id", ondelete="CASCADE"), index=True, nullable=False
    )

    experiment: Mapped["ExperimentRecord"] = relationship("ExperimentRecord", back_populates="items")
    task: Mapped["TaskRecord"] = relationship("TaskRecord")


class EvalMatrixRecord(Base):
    """Stores a one-time measured `(problem x model)` ground-truth evaluation matrix."""

    __tablename__ = "eval_matrices"

    matrix_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    suite_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    status_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    models_json: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    problem_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    environment_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    total_cells: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_cells: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_cells: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    cells: Mapped[list["EvalMatrixCellRecord"]] = relationship(
        "EvalMatrixCellRecord",
        back_populates="matrix",
        cascade="all, delete-orphan",
        order_by="EvalMatrixCellRecord.id",
    )


class EvalMatrixCellRecord(Base):
    __tablename__ = "eval_matrix_cells"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    matrix_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("eval_matrices.matrix_id", ondelete="CASCADE"), index=True, nullable=False
    )
    problem_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(32), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # completed | error
    correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    grader_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbon_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    measurement_type: Mapped[str] = mapped_column(String(32), default="unavailable", nullable=False)
    measurement_method: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    matrix: Mapped["EvalMatrixRecord"] = relationship("EvalMatrixRecord", back_populates="cells")
