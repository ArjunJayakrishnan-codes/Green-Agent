"""Main orchestration engine for GreenAgent task lifecycle."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.db.database import DatabaseManager
from app.db.models import ExecutionAttemptRecord, SustainabilityReceiptRecord, TaskRecord
from app.schemas import (
    BaselineComparison,
    ComplexityLevel,
    ComplexityResult,
    ExecutionAttemptResponse,
    MeasurementConfidence,
    MeasurementType,
    QualityRequirement,
    QualityStatus,
    RoutingDecision,
    RoutingPolicy,
    SustainabilityReceipt,
    TaskCategory,
    TaskCreateRequest,
    TaskResponse,
    TaskStatus,
)
from app.services.complexity import ComplexityClassifier
from app.services.energy import EnergyMeasurementService
from app.services.metrics import get_carbon_used_last_hour_g, get_observed_model_stats
from app.services.ollama_client import OllamaClient, OllamaError
from app.services.quality import QualityEvaluator
from app.services.receipt import generate_sustainability_receipt
from app.services.router import ModelRouter

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _attempt_to_schema(row: ExecutionAttemptRecord) -> ExecutionAttemptResponse:
    return ExecutionAttemptResponse(
        id=row.id,
        attempt_number=row.attempt_number,
        is_baseline=row.is_baseline,
        model=row.model,
        tier=row.tier,
        routing_reason=row.routing_reason,
        status=row.status,
        response_text=row.response_text,
        error_message=row.error_message,
        latency_ms=row.latency_ms,
        queue_wait_ms=row.queue_wait_ms,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        tokens_per_second=row.tokens_per_second,
        energy_kwh=row.energy_kwh,
        carbon_kg=row.carbon_kg,
        measurement_type=MeasurementType(row.measurement_type),
        measurement_method=row.measurement_method,
        measurement_confidence=MeasurementConfidence(row.measurement_confidence),
        measurement_limitations=row.measurement_limitations,
        carbon_intensity_g_per_kwh=row.carbon_intensity_g_per_kwh,
        quality_score=row.quality_score,
        quality_status=QualityStatus(row.quality_status) if row.quality_status else None,
        quality_reason=row.quality_reason,
        quality_details=row.quality_details,
        escalated_after=row.escalated_after,
        escalation_reason=row.escalation_reason,
        created_at=row.created_at,
    )


def build_task_response(task: TaskRecord) -> TaskResponse:
    adaptive_attempts = [a for a in task.attempts if not a.is_baseline]
    baseline_attempt = next((a for a in task.attempts if a.is_baseline), None)
    receipt = (
        SustainabilityReceipt.model_validate(task.receipt.receipt_json)
        if task.receipt is not None
        else None
    )

    baseline_comparison: BaselineComparison | None = None
    if baseline_attempt is not None and baseline_attempt.status == "completed" and task.status == TaskStatus.COMPLETED.value:
        adaptive_energy = task.energy_kwh
        base_energy = baseline_attempt.energy_kwh
        saved_kwh = None
        saved_pct = None
        if adaptive_energy is not None and base_energy is not None:
            saved_kwh = round(base_energy - adaptive_energy, 10)
            if base_energy > 0:
                saved_pct = round(((base_energy - adaptive_energy) / base_energy) * 100.0, 2)
        saved_carbon = None
        if task.carbon_kg is not None and baseline_attempt.carbon_kg is not None:
            saved_carbon = round(baseline_attempt.carbon_kg - task.carbon_kg, 12)
        final_adaptive = adaptive_attempts[-1] if adaptive_attempts else None
        baseline_comparison = BaselineComparison(
            baseline_type="measured_same_task",
            baseline_model=baseline_attempt.model,
            adaptive_final_model=task.final_model or "none",
            adaptive_escalation_path=[a.model for a in adaptive_attempts],
            adaptive_energy_kwh=adaptive_energy,
            baseline_energy_kwh=base_energy,
            energy_saved_kwh=saved_kwh,
            energy_saved_pct=saved_pct,
            adaptive_carbon_kg=task.carbon_kg,
            baseline_carbon_kg=baseline_attempt.carbon_kg,
            carbon_saved_kg=saved_carbon,
            adaptive_latency_ms=task.total_latency_ms,
            baseline_latency_ms=baseline_attempt.latency_ms,
            latency_delta_ms=round(task.total_latency_ms - baseline_attempt.latency_ms, 2),
            adaptive_quality_score=task.quality_score,
            baseline_quality_score=baseline_attempt.quality_score,
            adaptive_quality_status=QualityStatus(task.quality_status) if task.quality_status else None,
            baseline_quality_status=QualityStatus(baseline_attempt.quality_status)
            if baseline_attempt.quality_status
            else None,
            adaptive_response_text=final_adaptive.response_text if final_adaptive else None,
            baseline_response_text=baseline_attempt.response_text,
        )

    return TaskResponse(
        task_id=task.task_id,
        status=TaskStatus(task.status),
        status_detail=task.status_detail,
        prompt=task.prompt,
        category=TaskCategory(task.category),
        category_inferred=task.category_inferred,
        quality_requirement=QualityRequirement(task.quality_requirement),
        routing_policy=RoutingPolicy(task.routing_policy),
        complexity=ComplexityResult.model_validate(task.complexity_json)
        if task.complexity_json
        else None,
        routing_decision=RoutingDecision.model_validate(task.routing_json)
        if task.routing_json
        else None,
        initial_model=task.initial_model,
        final_model=task.final_model,
        final_response=task.final_response,
        escalated=task.escalated,
        escalation_count=task.escalation_count,
        escalation_reason=task.escalation_reason,
        total_latency_ms=round(task.total_latency_ms, 2),
        total_queue_wait_ms=round(task.total_queue_wait_ms, 2),
        total_input_tokens=task.total_input_tokens,
        total_output_tokens=task.total_output_tokens,
        energy_kwh=task.energy_kwh,
        carbon_kg=task.carbon_kg,
        measurement_type=MeasurementType(task.measurement_type),
        measurement_method=task.measurement_method,
        measurement_confidence=MeasurementConfidence(task.measurement_confidence),
        quality_status=QualityStatus(task.quality_status) if task.quality_status else None,
        quality_score=task.quality_score,
        error_message=task.error_message,
        attempts=[_attempt_to_schema(a) for a in adaptive_attempts],
        baseline_attempt=_attempt_to_schema(baseline_attempt) if baseline_attempt else None,
        baseline_comparison=baseline_comparison,
        receipt=receipt,
        created_at=task.created_at,
        updated_at=task.updated_at,
        completed_at=task.completed_at,
    )


class GreenAgentOrchestrator:
    """Coordinates intake, classification, routing, measured inference, quality escalation, and receipts."""

    def __init__(
        self,
        settings: Settings,
        db_manager: DatabaseManager,
        ollama_client: OllamaClient,
        classifier: ComplexityClassifier,
        router: ModelRouter,
        energy_service: EnergyMeasurementService,
        quality_evaluator: QualityEvaluator,
    ) -> None:
        self.settings = settings
        self.db_manager = db_manager
        self.ollama = ollama_client
        self.classifier = classifier
        self.router = router
        self.energy = energy_service
        self.quality = quality_evaluator

    def create_task_record(self, req: TaskCreateRequest) -> TaskRecord:
        """Validate intake, classify immediately, and persist the queued TaskRecord."""
        complexity, resolved_category, inferred = self.classifier.classify(
            prompt=req.prompt,
            category=req.category,
        )
        task_id = str(uuid.uuid4())
        quality_req = req.quality_requirement or QualityRequirement(
            self.settings.default_quality_requirement
        )
        policy = req.routing_policy or RoutingPolicy(self.settings.default_routing_policy)
        max_esc = req.max_escalations if req.max_escalations is not None else self.settings.max_escalations

        record = TaskRecord(
            task_id=task_id,
            status=TaskStatus.QUEUED.value,
            status_detail="Task accepted and queued for orchestration.",
            prompt=req.prompt.strip(),
            category=resolved_category.value,
            category_inferred=inferred,
            quality_requirement=quality_req.value,
            routing_policy=policy.value,
            max_escalations=max_esc,
            complexity_score=complexity.score,
            complexity_level=complexity.level.value,
            complexity_json=complexity.model_dump(mode="json"),
        )
        with self.db_manager.session() as db:
            db.add(record)
            db.commit()
            db.refresh(record)
        logger.info(
            "Created task %s (category=%s, complexity=%s score=%.2f, policy=%s)",
            task_id,
            resolved_category.value,
            complexity.level.value,
            complexity.score,
            policy.value,
        )
        return record

    def _update_status(self, task_id: str, status: TaskStatus, detail: str) -> None:
        with self.db_manager.session() as db:
            task = db.get(TaskRecord, task_id)
            if task is not None:
                task.status = status.value
                task.status_detail = detail
                task.updated_at = _utcnow()
                db.commit()

    def load_task(self, task_id: str) -> TaskRecord | None:
        with self.db_manager.session() as db:
            stmt = (
                select(TaskRecord)
                .where(TaskRecord.task_id == task_id)
                .options(selectinload(TaskRecord.attempts), selectinload(TaskRecord.receipt))
            )
            return db.scalars(stmt).first()

    async def execute_task(
        self,
        task_id: str,
        run_baseline: bool = False,
        expected_substrings: list[str] | None = None,
    ) -> TaskRecord:
        """Execute full adaptive pipeline (+ optional measured same-task baseline)."""
        task = self.load_task(task_id)
        if task is None:
            raise KeyError(f"Task '{task_id}' not found")

        complexity = ComplexityResult.model_validate(task.complexity_json)
        category = TaskCategory(task.category)
        quality_req = QualityRequirement(task.quality_requirement)
        policy = RoutingPolicy(task.routing_policy)
        max_escalations = task.max_escalations

        # 1. Discover available models AND real parameter metadata from Ollama
        self._update_status(task_id, TaskStatus.ROUTING, "Querying local Ollama models and constraints...")
        try:
            raw_models = await self.ollama.list_models()
        except OllamaError as exc:
            return self._fail_task(task_id, str(exc))

        model_metadata = {
            m["name"]: m
            for m in raw_models
            if isinstance(m, dict) and isinstance(m.get("name"), str) and m["name"]
        }
        available_models = set(model_metadata.keys())

        if not available_models:
            return self._fail_task(
                task_id,
                "Ollama is reachable, but no local models are installed. Pull models with `ollama pull qwen2.5:0.5b`.",
            )

        # 2. Initial routing decision using constrained carbon-aware routing & observed SQLite history
        with self.db_manager.session() as db:
            observed_stats = get_observed_model_stats(db)
            carbon_last_hour_g = get_carbon_used_last_hour_g(db)
        intensity_g, _intensity_src = self.energy.get_carbon_intensity()

        try:
            decision = self.router.route(
                complexity=complexity,
                category=category,
                quality_requirement=quality_req,
                available_models=available_models,
                carbon_intensity_g_per_kwh=intensity_g,
                policy=policy,
                observed_stats=observed_stats,
                carbon_used_last_hour_g=carbon_last_hour_g,
                model_metadata=model_metadata,
            )
        except Exception as exc:
            return self._fail_task(task_id, f"Routing failed: {exc}")

        with self.db_manager.session() as db:
            rec = db.get(TaskRecord, task_id)
            if rec is not None:
                rec.routing_json = decision.model_dump(mode="json")
                rec.initial_model = decision.selected_model
                rec.status = TaskStatus.RUNNING.value
                rec.status_detail = f"Running initial model '{decision.selected_model}' ({decision.selected_tier})."
                db.commit()

        # 3. Execute + Evaluate + Escalate loop
        current_model = decision.selected_model
        current_tier = decision.selected_tier
        current_reason = decision.routing_reason
        attempted_models: set[str] = set()
        escalation_reasons: list[str] = []
        attempt_number = 0
        final_response_text: str | None = None
        final_quality_status: QualityStatus = QualityStatus.ERROR
        final_quality_score: float | None = None
        last_error: str | None = None

        while True:
            attempt_number += 1
            attempted_models.add(current_model)
            self._update_status(
                task_id,
                TaskStatus.RUNNING if attempt_number == 1 else TaskStatus.ESCALATING,
                f"Attempt {attempt_number}: running '{current_model}' ({current_tier}) with energy tracking...",
            )

            attempt_rec = await self._run_single_attempt(
                task_id=task_id,
                attempt_number=attempt_number,
                is_baseline=False,
                model=current_model,
                tier=current_tier,
                routing_reason=current_reason,
                prompt=task.prompt,
                category=category,
                complexity=complexity.level,
                quality_requirement=quality_req,
                expected_substrings=expected_substrings,
            )

            if attempt_rec.status == "completed":
                final_response_text = attempt_rec.response_text
                final_quality_score = attempt_rec.quality_score
                eval_status = QualityStatus(attempt_rec.quality_status or QualityStatus.REJECTED.value)
                self._update_status(
                    task_id,
                    TaskStatus.EVALUATING,
                    f"Evaluated '{current_model}': score={attempt_rec.quality_score:.2f} ({eval_status.value}).",
                )
                if eval_status == QualityStatus.ACCEPTED:
                    final_quality_status = QualityStatus.ACCEPTED
                    break
                reason_for_esc = attempt_rec.quality_reason or "Output did not meet quality criteria."
            else:
                last_error = attempt_rec.error_message
                reason_for_esc = f"Model '{current_model}' failed: {attempt_rec.error_message}"

            # Check whether we can escalate
            escalations_done = attempt_number - 1
            can_escalate = (
                escalations_done < max_escalations
                and policy not in {RoutingPolicy.LARGEST_BASELINE, RoutingPolicy.SMALLEST_ONLY}
            )
            remaining_chain = [
                m
                for m in self.router.ordered_escalation_chain(available_models, current_model)
                if m not in attempted_models
            ]

            if can_escalate and remaining_chain:
                next_model = remaining_chain[0]
                next_tier = self.router.tier_for_model(next_model)
                esc_msg = f"Escalated from '{current_model}' to '{next_model}': {reason_for_esc}"
                escalation_reasons.append(esc_msg)
                with self.db_manager.session() as db:
                    att = db.get(ExecutionAttemptRecord, attempt_rec.id)
                    if att is not None:
                        att.escalated_after = True
                        att.escalation_reason = esc_msg
                        db.commit()
                logger.info("Task %s: %s", task_id, esc_msg)
                current_model = next_model
                current_tier = next_tier
                current_reason = esc_msg
                continue

            # No further escalation possible
            if final_response_text is not None:
                final_quality_status = QualityStatus.MAX_ESCALATION_REACHED
            else:
                return self._fail_task(task_id, last_error or "All attempted models failed.")
            break

        # 4. Aggregate adaptive metrics and save completed status
        self._finalize_task_summary(
            task_id=task_id,
            final_response=final_response_text,
            final_quality_status=final_quality_status,
            final_quality_score=final_quality_score,
            escalation_reasons=escalation_reasons,
        )

        # 5. Optional fair same-task baseline run using largest available model
        if run_baseline:
            await self.run_baseline_for_task(task_id, available_models=available_models)
        else:
            self._persist_receipt(task_id)

        updated = self.load_task(task_id)
        assert updated is not None
        return updated

    async def run_baseline_for_task(
        self,
        task_id: str,
        available_models: set[str] | None = None,
    ) -> TaskRecord:
        """Run the largest available model on the exact same task prompt for a fair baseline."""
        task = self.load_task(task_id)
        if task is None:
            raise KeyError(f"Task '{task_id}' not found")
        if task.status != TaskStatus.COMPLETED.value:
            raise ValueError("Baseline comparison can only run on completed tasks.")

        existing_baseline = next((a for a in task.attempts if a.is_baseline and a.status == "completed"), None)
        if existing_baseline is not None:
            return task

        if available_models is None:
            available_models = await self.ollama.list_model_names()

        baseline_model = self.router.largest_available_model(available_models)
        if baseline_model is None:
            raise RuntimeError("No available Ollama model found to run baseline comparison.")

        complexity = ComplexityResult.model_validate(task.complexity_json)
        category = TaskCategory(task.category)
        quality_req = QualityRequirement(task.quality_requirement)

        prev_detail = task.status_detail or "Completed."
        self._update_status(
            task_id,
            TaskStatus.RUNNING_BASELINE,
            f"Running fair same-task baseline with largest model '{baseline_model}'...",
        )

        baseline_attempt_num = max((a.attempt_number for a in task.attempts), default=0) + 1
        try:
            await self._run_single_attempt(
                task_id=task_id,
                attempt_number=baseline_attempt_num,
                is_baseline=True,
                model=baseline_model,
                tier=self.router.tier_for_model(baseline_model),
                routing_reason=(
                    f"Fair same-task baseline: executed largest available model '{baseline_model}' "
                    "on the identical prompt for comparison against GreenAgent adaptive routing."
                ),
                prompt=task.prompt,
                category=category,
                complexity=complexity.level,
                quality_requirement=quality_req,
            )
        finally:
            self._update_status(task_id, TaskStatus.COMPLETED, prev_detail)

        self._persist_receipt(task_id)
        updated = self.load_task(task_id)
        assert updated is not None
        return updated

    async def _run_single_attempt(
        self,
        task_id: str,
        attempt_number: int,
        is_baseline: bool,
        model: str,
        tier: str,
        routing_reason: str,
        prompt: str,
        category: TaskCategory,
        complexity: ComplexityLevel,
        quality_requirement: QualityRequirement,
        expected_substrings: list[str] | None = None,
    ) -> ExecutionAttemptRecord:
        intensity_default, intensity_src_default = self.energy.get_carbon_intensity()
        try:
            gen_result, measurement = await self.energy.measure(
                model=model,
                coro_factory=lambda: self.ollama.generate(model=model, prompt=prompt),
            )
            quality_eval = self.quality.evaluate(
                prompt=prompt,
                response_text=gen_result.response_text,
                category=category,
                complexity=complexity,
                quality_requirement=quality_requirement,
                done_reason=gen_result.done_reason,
                expected_substrings=expected_substrings,
            )
            tps = None
            if gen_result.output_tokens is not None and gen_result.latency_ms > 0:
                tps = round(gen_result.output_tokens / (gen_result.latency_ms / 1000.0), 2)

            record = ExecutionAttemptRecord(
                task_id=task_id,
                attempt_number=attempt_number,
                is_baseline=is_baseline,
                model=model,
                tier=tier,
                routing_reason=routing_reason,
                status="completed",
                response_text=gen_result.response_text,
                latency_ms=gen_result.latency_ms,
                queue_wait_ms=measurement.queue_wait_ms,
                input_tokens=gen_result.input_tokens,
                output_tokens=gen_result.output_tokens,
                tokens_per_second=tps,
                energy_kwh=measurement.energy_kwh,
                carbon_kg=measurement.carbon_kg,
                cpu_energy_kwh=measurement.cpu_energy_kwh,
                ram_energy_kwh=measurement.ram_energy_kwh,
                gpu_energy_kwh=measurement.gpu_energy_kwh,
                cpu_power_w=measurement.cpu_power_w,
                carbon_intensity_g_per_kwh=measurement.carbon_intensity_g_per_kwh,
                carbon_intensity_source=measurement.carbon_intensity_source,
                measurement_type=measurement.measurement_type.value,
                measurement_method=measurement.measurement_method,
                measurement_confidence=measurement.measurement_confidence.value,
                measurement_limitations=measurement.limitations,
                energy_raw_json=measurement.raw_metadata,
                quality_score=quality_eval.score,
                quality_status=quality_eval.status.value,
                quality_reason=quality_eval.reason,
                quality_details=quality_eval.model_dump(mode="json"),
            )
        except OllamaError as exc:
            logger.error("Task %s attempt %d model=%s failed: %s", task_id, attempt_number, model, exc)
            record = ExecutionAttemptRecord(
                task_id=task_id,
                attempt_number=attempt_number,
                is_baseline=is_baseline,
                model=model,
                tier=tier,
                routing_reason=routing_reason,
                status="error",
                error_message=str(exc),
                latency_ms=0.0,
                queue_wait_ms=0.0,
                carbon_intensity_g_per_kwh=intensity_default,
                carbon_intensity_source=intensity_src_default,
                measurement_type=MeasurementType.UNAVAILABLE.value,
                measurement_method="unavailable_due_to_error",
                measurement_confidence=MeasurementConfidence.NONE.value,
                measurement_limitations="Inference failed before completion; no valid energy measurement recorded.",
                quality_status=QualityStatus.ERROR.value,
                quality_reason=str(exc),
            )

        with self.db_manager.session() as db:
            db.add(record)
            db.commit()
            db.refresh(record)
        return record

    def _finalize_task_summary(
        self,
        task_id: str,
        final_response: str | None,
        final_quality_status: QualityStatus,
        final_quality_score: float | None,
        escalation_reasons: list[str],
    ) -> None:
        with self.db_manager.session() as db:
            task = db.scalars(
                select(TaskRecord)
                .where(TaskRecord.task_id == task_id)
                .options(selectinload(TaskRecord.attempts))
            ).first()
            if task is None:
                return
            adaptive = [a for a in task.attempts if not a.is_baseline]
            if not adaptive:
                return
            last = adaptive[-1]

            energies = [a.energy_kwh for a in adaptive if a.energy_kwh is not None]
            carbons = [a.carbon_kg for a in adaptive if a.carbon_kg is not None]
            in_toks = [a.input_tokens for a in adaptive if a.input_tokens is not None]
            out_toks = [a.output_tokens for a in adaptive if a.output_tokens is not None]

            m_types = {a.measurement_type for a in adaptive}
            if m_types == {MeasurementType.MEASURED.value}:
                agg_type = MeasurementType.MEASURED.value
            elif m_types == {MeasurementType.UNAVAILABLE.value}:
                agg_type = MeasurementType.UNAVAILABLE.value
            else:
                agg_type = MeasurementType.ESTIMATED.value

            conf_order = {"none": 0, "low": 1, "medium": 2, "high": 3}
            weakest_conf = min((a.measurement_confidence for a in adaptive), key=lambda c: conf_order.get(c, 0))
            methods = sorted({a.measurement_method for a in adaptive})

            task.status = TaskStatus.COMPLETED.value
            task.status_detail = (
                f"Completed with '{last.model}' ({final_quality_status.value})."
            )
            task.final_model = last.model
            task.final_response = final_response
            task.escalated = len(escalation_reasons) > 0
            task.escalation_count = len(escalation_reasons)
            task.escalation_reason = " | ".join(escalation_reasons) if escalation_reasons else None
            task.total_latency_ms = round(sum(a.latency_ms for a in adaptive), 2)
            task.total_queue_wait_ms = round(sum(a.queue_wait_ms for a in adaptive), 2)
            task.total_input_tokens = sum(in_toks) if in_toks else None
            task.total_output_tokens = sum(out_toks) if out_toks else None
            task.energy_kwh = round(sum(energies), 10) if energies else None
            task.carbon_kg = round(sum(carbons), 12) if carbons else None
            task.measurement_type = agg_type
            task.measurement_method = " + ".join(methods)
            task.measurement_confidence = weakest_conf
            task.quality_status = final_quality_status.value
            task.quality_score = final_quality_score
            task.completed_at = _utcnow()
            task.updated_at = _utcnow()
            db.commit()

    def _fail_task(self, task_id: str, error_message: str) -> TaskRecord:
        logger.error("Task %s failed: %s", task_id, error_message)
        with self.db_manager.session() as db:
            task = db.scalars(
                select(TaskRecord)
                .where(TaskRecord.task_id == task_id)
                .options(selectinload(TaskRecord.attempts), selectinload(TaskRecord.receipt))
            ).first()
            if task is None:
                raise KeyError(task_id)
            task.status = TaskStatus.FAILED.value
            task.status_detail = error_message
            task.error_message = error_message
            task.quality_status = QualityStatus.ERROR.value
            task.completed_at = _utcnow()
            task.updated_at = _utcnow()
            db.commit()
            db.refresh(task)
            return task

    def _persist_receipt(self, task_id: str) -> SustainabilityReceipt | None:
        intensity, intensity_source = self.energy.get_carbon_intensity()
        with self.db_manager.session() as db:
            task = db.scalars(
                select(TaskRecord)
                .where(TaskRecord.task_id == task_id)
                .options(selectinload(TaskRecord.attempts), selectinload(TaskRecord.receipt))
            ).first()
            if task is None:
                return None
            adaptive = [a for a in task.attempts if not a.is_baseline]
            baseline = next((a for a in task.attempts if a.is_baseline and a.status == "completed"), None)
            receipt = generate_sustainability_receipt(
                task=task,
                adaptive_attempts=adaptive,
                baseline_attempt=baseline,
                default_carbon_intensity_g_per_kwh=intensity,
                default_carbon_intensity_source=intensity_source,
            )
            payload = receipt.model_dump(mode="json")
            existing = db.get(SustainabilityReceiptRecord, task_id)
            if existing is not None:
                existing.receipt_json = payload
                existing.generated_at = _utcnow()
            else:
                db.add(SustainabilityReceiptRecord(task_id=task_id, receipt_json=payload))
            db.commit()
            return receipt
