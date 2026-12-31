"""FastAPI application entrypoint for GreenAgent."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.oracle_routes import router as oracle_router
from app.api.routes import router as api_router
from app.config import Settings, get_settings
from app.db.database import DatabaseManager
from app.services.benchmark import BenchmarkService
from app.services.complexity import ComplexityClassifier
from app.services.energy import EnergyMeasurementService
from app.services.ollama_client import OllamaClient
from app.services.oracle_eval import OracleEvalService
from app.services.orchestrator import GreenAgentOrchestrator
from app.services.quality import QualityEvaluator
from app.services.router import ModelRouter


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    )


def create_app(
    settings: Settings | None = None,
    ollama_client: OllamaClient | None = None,
    energy_service: EnergyMeasurementService | None = None,
    db_manager: DatabaseManager | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.greenagent_log_level)
    logger = logging.getLogger(__name__)

    db_mgr = db_manager or DatabaseManager(cfg.resolved_database_url())
    ollama = ollama_client or OllamaClient(
        base_url=cfg.ollama_base_url,
        timeout_seconds=cfg.ollama_timeout_seconds,
        num_ctx=cfg.ollama_num_ctx,
        num_predict=cfg.ollama_num_predict,
        keep_alive=cfg.ollama_keep_alive,
    )
    classifier = ComplexityClassifier()
    model_router = ModelRouter(cfg)
    energy = energy_service or EnergyMeasurementService(cfg)
    quality = QualityEvaluator()
    orchestrator = GreenAgentOrchestrator(
        settings=cfg,
        db_manager=db_mgr,
        ollama_client=ollama,
        classifier=classifier,
        router=model_router,
        energy_service=energy,
        quality_evaluator=quality,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db_mgr.init_schema()
        # Recover any orphaned in-flight records left behind by an abrupt server restart
        from app.db.models import EvalMatrixRecord, ExperimentRecord, TaskRecord
        from app.schemas import TaskStatus
        with db_mgr.session() as db:
            stale_tasks = db.query(TaskRecord).filter(
                TaskRecord.status.notin_([TaskStatus.COMPLETED.value, TaskStatus.FAILED.value])
            ).all()
            for t in stale_tasks:
                t.status = TaskStatus.FAILED.value
                t.status_detail = "Interrupted by server restart."
                t.error_message = "Interrupted by server restart."
            stale_exps = db.query(ExperimentRecord).filter(
                ExperimentRecord.status.in_(["queued", "running"])
            ).all()
            for e in stale_exps:
                e.status = "failed"
                e.status_detail = "Interrupted by server restart. Please start a fresh run."
            stale_mats = db.query(EvalMatrixRecord).filter(
                EvalMatrixRecord.status.in_(["queued", "running"])
            ).all()
            for m in stale_mats:
                m.status = "failed"
                m.status_detail = "Interrupted by server restart. Please start a fresh run."
            if stale_tasks or stale_exps or stale_mats:
                db.commit()
                logger.warning(
                    "Recovered %d task(s), %d experiment(s), and %d matrix(es).",
                    len(stale_tasks),
                    len(stale_exps),
                    len(stale_mats),
                )
        cc_avail, cc_mode, intensity, src = energy.probe_capabilities()
        logger.info(
            "GreenAgent started (tiers=%s, codecarbon=%s [%s], carbon_intensity=%.2f gCO2/kWh [%s])",
            dict(cfg.tier_models),
            cc_avail,
            cc_mode,
            intensity,
            src,
        )
        yield
        db_mgr.dispose()
        logger.info("GreenAgent shut down cleanly.")

    app = FastAPI(
        title="GreenAgent API",
        description=(
            "Energy-Transparent, Complexity-Aware Local LLM Orchestration "
            "with CodeCarbon measurement, quality-driven escalation, and sustainability receipts."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.db_manager = db_mgr
    app.state.orchestrator = orchestrator
    app.state.benchmark_service = BenchmarkService(orchestrator)
    app.state.oracle_eval_service = OracleEvalService(orchestrator)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error while processing request."},
        )

    app.include_router(api_router)
    app.include_router(oracle_router)

    static_env = os.environ.get("GREENAGENT_STATIC_DIR")
    static_dir = Path(static_env).resolve() if static_env else None
    if static_dir and (static_dir / "index.html").is_file():
        assets_dir = static_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path in {"docs", "openapi.json", "redoc"}:
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (static_dir / full_path).resolve()
            if full_path and candidate.is_file() and static_dir in candidate.parents:
                return FileResponse(str(candidate))
            return FileResponse(str(static_dir / "index.html"))
    else:
        @app.get("/")
        def root() -> dict[str, str]:
            return {
                "app": "GreenAgent",
                "docs": "/docs",
                "health": "/api/health",
            }

    return app


app = create_app()
