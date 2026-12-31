"""FastAPI route definitions for GreenAgent."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import TaskRecord
from app.schemas import (
    BenchmarkSuiteInfo,
    ComplexityLevel,
    ExperimentCreateRequest,
    ExperimentDetailResponse,
    ExperimentSummaryItem,
    HealthResponse,
    HistoryResponse,
    MeasurementType,
    MetricsResponse,
    ModelsResponse,
    OllamaModelInfo,
    QualityStatus,
    RoutingPolicy,
    SustainabilityReceipt,
    TaskCategory,
    TaskCreateRequest,
    TaskResponse,
    TaskStatus,
    TaskSummaryItem,
)
from app.services.benchmark import BenchmarkService, list_benchmark_suites
from app.services.metrics import compute_metrics
from app.services.ollama_client import OllamaError
from app.services.orchestrator import GreenAgentOrchestrator, build_task_response

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["GreenAgent"])

# Retain references to background asyncio tasks so they aren't garbage-collected mid-run
_background_tasks: set[asyncio.Task[object]] = set()


def get_orchestrator(request: Request) -> GreenAgentOrchestrator:
    return request.app.state.orchestrator


def get_benchmark_service(request: Request) -> BenchmarkService:
    return request.app.state.benchmark_service


def get_db(request: Request):
    yield from request.app.state.db_manager.get_session()


async def _run_in_background(orchestrator: GreenAgentOrchestrator, task_id: str, run_baseline: bool) -> None:
    try:
        await orchestrator.execute_task(task_id, run_baseline=run_baseline)
    except Exception as exc:
        logger.exception("Unhandled background execution error for task %s: %s", task_id, exc)


@router.post("/tasks", response_model=TaskResponse)
async def create_task(
    payload: TaskCreateRequest,
    response: Response,
    orchestrator: GreenAgentOrchestrator = Depends(get_orchestrator),
) -> TaskResponse:
    """Submit a new task for complexity classification, routing, measured inference, and quality escalation."""
    record = orchestrator.create_task_record(payload)

    if payload.async_mode:
        response.status_code = status.HTTP_202_ACCEPTED
        bg = asyncio.create_task(_run_in_background(orchestrator, record.task_id, payload.run_baseline))
        _background_tasks.add(bg)
        bg.add_done_callback(_background_tasks.discard)
        loaded = orchestrator.load_task(record.task_id)
        assert loaded is not None
        return build_task_response(loaded)

    executed = await orchestrator.execute_task(record.task_id, run_baseline=payload.run_baseline)
    response.status_code = status.HTTP_201_CREATED
    return build_task_response(executed)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: str,
    orchestrator: GreenAgentOrchestrator = Depends(get_orchestrator),
) -> TaskResponse:
    """Fetch complete details, live execution status, attempts, baseline comparison, and receipt for a task."""
    task = orchestrator.load_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return build_task_response(task)


@router.get("/tasks/{task_id}/receipt", response_model=SustainabilityReceipt)
def get_task_receipt(
    task_id: str,
    orchestrator: GreenAgentOrchestrator = Depends(get_orchestrator),
) -> SustainabilityReceipt:
    """Return the structured sustainability receipt for a completed task."""
    task = orchestrator.load_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    if task.receipt is None:
        raise HTTPException(
            status_code=409,
            detail=f"Sustainability receipt is not yet available for task '{task_id}' (status={task.status}).",
        )
    return SustainabilityReceipt.model_validate(task.receipt.receipt_json)


@router.post("/tasks/{task_id}/baseline", response_model=TaskResponse)
async def trigger_task_baseline(
    task_id: str,
    orchestrator: GreenAgentOrchestrator = Depends(get_orchestrator),
) -> TaskResponse:
    """Run the largest available local model on the exact same task prompt for a fair paired baseline."""
    try:
        updated = await orchestrator.run_baseline_for_task(task_id)
        return build_task_response(updated)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (OllamaError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/history", response_model=HistoryResponse)
def get_history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    category: TaskCategory | None = None,
    complexity: ComplexityLevel | None = None,
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> HistoryResponse:
    """Return paginated task execution history persisted in SQLite."""
    filters = []
    if category is not None:
        filters.append(TaskRecord.category == category.value)
    if complexity is not None:
        filters.append(TaskRecord.complexity_level == complexity.value)
    if task_status is not None:
        filters.append(TaskRecord.status == task_status.value)

    count_stmt = select(func.count(TaskRecord.task_id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = db.scalar(count_stmt) or 0

    stmt = (
        select(TaskRecord)
        .options(selectinload(TaskRecord.attempts))
        .order_by(desc(TaskRecord.created_at))
        .offset(offset)
        .limit(limit)
    )
    if filters:
        stmt = stmt.where(*filters)
    rows = db.scalars(stmt).all()

    items: list[TaskSummaryItem] = []
    for row in rows:
        base_att = next((a for a in row.attempts if a.is_baseline and a.status == "completed"), None)
        saved_pct = None
        if base_att and base_att.energy_kwh and base_att.energy_kwh > 0 and row.energy_kwh is not None:
            saved_pct = round(((base_att.energy_kwh - row.energy_kwh) / base_att.energy_kwh) * 100.0, 2)

        preview = row.prompt if len(row.prompt) <= 110 else row.prompt[:107] + "..."
        items.append(
            TaskSummaryItem(
                task_id=row.task_id,
                status=TaskStatus(row.status),
                prompt_preview=preview,
                category=TaskCategory(row.category),
                complexity_level=ComplexityLevel(row.complexity_level) if row.complexity_level else None,
                complexity_score=row.complexity_score,
                routing_policy=RoutingPolicy(row.routing_policy),
                initial_model=row.initial_model,
                final_model=row.final_model,
                escalated=row.escalated,
                escalation_count=row.escalation_count,
                total_latency_ms=round(row.total_latency_ms, 2),
                energy_kwh=row.energy_kwh,
                carbon_kg=row.carbon_kg,
                measurement_type=MeasurementType(row.measurement_type),
                quality_status=QualityStatus(row.quality_status) if row.quality_status else None,
                quality_score=row.quality_score,
                has_measured_baseline=base_att is not None,
                energy_saved_pct=saved_pct,
                created_at=row.created_at,
                completed_at=row.completed_at,
            )
        )

    return HistoryResponse(total=total, limit=limit, offset=offset, items=items)


@router.get("/metrics", response_model=MetricsResponse)
async def get_metrics(
    orchestrator: GreenAgentOrchestrator = Depends(get_orchestrator),
    db: Session = Depends(get_db),
) -> MetricsResponse:
    """Return aggregate sustainability, latency, quality, escalation, and baseline metrics."""
    try:
        available_models = await orchestrator.ollama.list_model_names(timeout=3.0)
    except OllamaError:
        available_models = set()
    return compute_metrics(
        db=db,
        settings=orchestrator.settings,
        available_models=available_models,
        dual_lambda=orchestrator.router._dual_lambda,
    )


@router.get("/models", response_model=ModelsResponse)
async def get_models(
    orchestrator: GreenAgentOrchestrator = Depends(get_orchestrator),
) -> ModelsResponse:
    """Inspect locally installed Ollama models and compare against configured tiers."""
    settings = orchestrator.settings
    tier_map = {name: tier for tier, name in settings.tier_models}
    configured_tiers = {tier: name for tier, name in settings.tier_models}
    try:
        raw_models = await orchestrator.ollama.list_models(timeout=5.0)
        infos: list[OllamaModelInfo] = []
        installed_names: set[str] = set()
        for m in raw_models:
            name = m.get("name", "")
            installed_names.add(name)
            size_bytes = m.get("size")
            details = m.get("details") or {}
            infos.append(
                OllamaModelInfo(
                    name=name,
                    size_bytes=size_bytes if isinstance(size_bytes, int) else None,
                    size_gb=round(size_bytes / (1024**3), 2) if isinstance(size_bytes, int) else None,
                    parameter_size=details.get("parameter_size"),
                    quantization_level=details.get("quantization_level"),
                    family=details.get("family"),
                    modified_at=m.get("modified_at"),
                    configured_tier=tier_map.get(name),
                )
            )
        missing = [name for _t, name in settings.tier_models if name not in installed_names]
        return ModelsResponse(
            ollama_reachable=True,
            ollama_base_url=settings.ollama_base_url,
            configured_tiers=configured_tiers,
            available_models=infos,
            missing_configured_models=missing,
        )
    except OllamaError as exc:
        return ModelsResponse(
            ollama_reachable=False,
            ollama_base_url=settings.ollama_base_url,
            configured_tiers=configured_tiers,
            available_models=[],
            missing_configured_models=[name for _t, name in settings.tier_models],
            error=str(exc),
        )


@router.get("/health", response_model=HealthResponse)
async def get_health(
    orchestrator: GreenAgentOrchestrator = Depends(get_orchestrator),
) -> HealthResponse:
    """Return live health status for FastAPI, SQLite, Ollama, and CodeCarbon."""
    settings = orchestrator.settings
    db_ok = orchestrator.db_manager.ping()
    cc_avail, cc_mode, intensity, intensity_src = orchestrator.energy.probe_capabilities()

    notes: list[str] = []
    installed_names: set[str] = set()
    ollama_ok = False
    try:
        installed_names = await orchestrator.ollama.list_model_names(timeout=3.0)
        ollama_ok = True
    except OllamaError as exc:
        notes.append(f"Ollama unreachable: {exc}")

    missing = [name for _t, name in settings.tier_models if name not in installed_names]
    if ollama_ok and missing:
        notes.append(f"Missing configured tier model(s): {', '.join(missing)}")
    if not cc_avail:
        notes.append("CodeCarbon unavailable or disabled; using psutil TDP fallback estimator.")

    overall = "ok" if (db_ok and ollama_ok) else "degraded"
    return HealthResponse(
        status=overall,
        ollama_reachable=ollama_ok,
        ollama_base_url=settings.ollama_base_url,
        ollama_models_count=len(installed_names),
        database_ok=db_ok,
        codecarbon_available=cc_avail,
        codecarbon_mode=cc_mode,
        carbon_intensity_g_per_kwh=intensity,
        carbon_intensity_source=intensity_src,
        configured_tiers={t: n for t, n in settings.tier_models},
        missing_configured_models=missing,
        notes=notes,
    )


# ── Research Benchmark & Export Endpoints ────────────────────────────────────


async def _run_experiment_in_background(
    benchmark_service: BenchmarkService,
    experiment_id: str,
    quality_override,
    max_escalations: int,
) -> None:
    try:
        await benchmark_service.execute_experiment(
            experiment_id,
            quality_override=quality_override,
            max_escalations=max_escalations,
        )
    except Exception as exc:
        logger.exception("Unhandled background error in experiment %s: %s", experiment_id, exc)


@router.get("/benchmarks/suites", response_model=list[BenchmarkSuiteInfo])
def get_benchmark_suites() -> list[BenchmarkSuiteInfo]:
    """Return built-in reproducible prompt suites for research comparisons."""
    return list_benchmark_suites()


@router.post("/experiments", response_model=ExperimentDetailResponse)
async def create_experiment(
    payload: ExperimentCreateRequest,
    response: Response,
    benchmark_service: BenchmarkService = Depends(get_benchmark_service),
) -> ExperimentDetailResponse:
    """Create and run a controlled multi-policy comparison experiment."""
    try:
        record = benchmark_service.create_experiment(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.async_mode:
        response.status_code = status.HTTP_202_ACCEPTED
        bg = asyncio.create_task(
            _run_experiment_in_background(
                benchmark_service,
                record.experiment_id,
                payload.quality_requirement,
                payload.max_escalations,
            )
        )
        _background_tasks.add(bg)
        bg.add_done_callback(_background_tasks.discard)
    else:
        await benchmark_service.execute_experiment(
            record.experiment_id,
            quality_override=payload.quality_requirement,
            max_escalations=payload.max_escalations,
        )
        response.status_code = status.HTTP_201_CREATED

    detail = benchmark_service.get_experiment_detail(record.experiment_id)
    assert detail is not None
    return detail


@router.get("/experiments", response_model=list[ExperimentSummaryItem])
def list_experiments(
    limit: int = Query(default=25, ge=1, le=100),
    benchmark_service: BenchmarkService = Depends(get_benchmark_service),
) -> list[ExperimentSummaryItem]:
    """List saved research benchmark experiments."""
    return benchmark_service.list_experiments(limit=limit)


@router.get("/experiments/{experiment_id}", response_model=ExperimentDetailResponse)
def get_experiment(
    experiment_id: str,
    benchmark_service: BenchmarkService = Depends(get_benchmark_service),
) -> ExperimentDetailResponse:
    """Return full aggregated statistics, Pareto data, LaTeX, Markdown, and findings for an experiment."""
    detail = benchmark_service.get_experiment_detail(experiment_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    return detail


@router.get("/experiments/{experiment_id}/export")
def export_experiment(
    experiment_id: str,
    fmt: str = Query(default="csv_tasks", alias="format"),
    benchmark_service: BenchmarkService = Depends(get_benchmark_service),
):
    """Download experiment results as CSV, LaTeX table, Markdown table, or JSON."""
    if fmt in {"csv_tasks", "csv_summary"}:
        kind = "summary" if fmt == "csv_summary" else "tasks"
        try:
            content, filename = benchmark_service.export_csv(experiment_id, kind=kind)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return PlainTextResponse(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    detail = benchmark_service.get_experiment_detail(experiment_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")

    safe_id = experiment_id[:8]
    if fmt == "latex":
        return PlainTextResponse(
            content=detail.latex_table,
            media_type="application/x-tex",
            headers={"Content-Disposition": f'attachment; filename="greenagent_{safe_id}_table.tex"'},
        )
    if fmt == "markdown":
        return PlainTextResponse(
            content=detail.markdown_table,
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="greenagent_{safe_id}_summary.md"'},
        )
    if fmt == "json":
        return PlainTextResponse(
            content=detail.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="greenagent_{safe_id}_full.json"'},
        )
    raise HTTPException(
        status_code=400,
        detail=f"Unsupported export format '{fmt}'. Use csv_tasks, csv_summary, latex, markdown, or json.",
    )
