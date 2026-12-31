"""FastAPI routes for the Verifiable Paper Benchmark Evaluation Studio."""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.services.oracle_eval import OracleEvalService, list_eval_suites

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/eval", tags=["Benchmark Evaluation"])

_eval_bg_tasks: set[asyncio.Task[object]] = set()


class EvalMatrixCreateRequest(BaseModel):
    name: str = Field(default="Paper Evaluation Matrix", min_length=1, max_length=140)
    suite_id: str = Field(default="quick_12")
    models: list[str] | None = None
    async_mode: bool = True


def get_oracle_service(request: Request) -> OracleEvalService:
    return request.app.state.oracle_eval_service


async def _run_matrix_bg(service: OracleEvalService, matrix_id: str) -> None:
    try:
        await service.execute_matrix(matrix_id)
    except Exception as exc:
        logger.exception("Background eval matrix %s failed: %s", matrix_id, exc)


@router.get("/suites")
def get_eval_suites():
    """List verifiable ground-truth problem suites (exact math, Python unit tests, MCQ)."""
    return list_eval_suites()


@router.post("/matrices")
async def create_matrix(
    payload: EvalMatrixCreateRequest,
    response: Response,
    service: OracleEvalService = Depends(get_oracle_service),
):
    try:
        rec = service.create_matrix(name=payload.name, suite_id=payload.suite_id, models=payload.models)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.async_mode:
        response.status_code = status.HTTP_202_ACCEPTED
        t = asyncio.create_task(_run_matrix_bg(service, rec.matrix_id))
        _eval_bg_tasks.add(t)
        t.add_done_callback(_eval_bg_tasks.discard)
    else:
        await service.execute_matrix(rec.matrix_id)
        response.status_code = status.HTTP_201_CREATED

    return service.get_matrix_analysis(rec.matrix_id)


@router.get("/matrices")
def get_matrices(service: OracleEvalService = Depends(get_oracle_service)):
    return service.list_matrices()


@router.get("/matrices/{matrix_id}")
def get_matrix_detail(
    matrix_id: str,
    threshold: float = Query(default=0.65, ge=0.1, le=1.0),
    grid_intensity: float | None = Query(default=None, gt=0),
    service: OracleEvalService = Depends(get_oracle_service),
):
    analysis = service.get_matrix_analysis(
        matrix_id,
        quality_threshold=threshold,
        grid_intensity_g_per_kwh=grid_intensity,
    )
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Evaluation matrix '{matrix_id}' not found.")
    return analysis


@router.get("/matrices/{matrix_id}/export")
def export_matrix(
    matrix_id: str,
    fmt: str = Query(default="csv", alias="format"),
    threshold: float = Query(default=0.65, ge=0.1, le=1.0),
    service: OracleEvalService = Depends(get_oracle_service),
):
    if fmt == "csv":
        try:
            content, filename = service.export_csv(matrix_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return PlainTextResponse(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    analysis = service.get_matrix_analysis(matrix_id, quality_threshold=threshold)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Evaluation matrix '{matrix_id}' not found.")
    if fmt == "latex":
        return PlainTextResponse(
            content=analysis["latex_table"],
            media_type="application/x-tex",
            headers={"Content-Disposition": f'attachment; filename="greenagent_benchmark_{matrix_id[:8]}.tex"'},
        )
    if fmt == "json":
        return PlainTextResponse(
            content=json.dumps(analysis, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="greenagent_benchmark_{matrix_id[:8]}.json"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported format. Use csv, latex, or json.")
