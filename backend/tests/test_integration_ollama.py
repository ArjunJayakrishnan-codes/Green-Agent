"""Integration tests executed against a REAL local Ollama instance and CodeCarbon.

Run explicitly with:
    pytest -m integration
"""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.db.database import DatabaseManager
from app.schemas import TaskCategory, TaskCreateRequest, TaskStatus
from app.services.complexity import ComplexityClassifier
from app.services.energy import EnergyMeasurementService
from app.services.ollama_client import OllamaClient, OllamaError
from app.services.orchestrator import GreenAgentOrchestrator, build_task_response
from app.services.quality import QualityEvaluator
from app.services.router import ModelRouter


@pytest.mark.integration
@pytest.mark.asyncio
async def test_live_ollama_and_codecarbon_end_to_end(tmp_path) -> None:
    settings = get_settings().model_copy(
        update={
            "database_url": f"sqlite:///{(tmp_path / 'integration.db').as_posix()}",
            "ollama_timeout_seconds": 90.0,
        }
    )
    ollama = OllamaClient(
        base_url=settings.ollama_base_url,
        timeout_seconds=settings.ollama_timeout_seconds,
    )
    try:
        models = await ollama.list_model_names(timeout=5.0)
    except OllamaError as exc:
        pytest.skip(f"Local Ollama server not reachable: {exc}")

    if not models:
        pytest.skip("No models installed in local Ollama.")

    db = DatabaseManager(settings.resolved_database_url())
    db.init_schema()
    energy = EnergyMeasurementService(settings)
    orchestrator = GreenAgentOrchestrator(
        settings=settings,
        db_manager=db,
        ollama_client=ollama,
        classifier=ComplexityClassifier(),
        router=ModelRouter(settings),
        energy_service=energy,
        quality_evaluator=QualityEvaluator(),
    )

    try:
        created = orchestrator.create_task_record(
            TaskCreateRequest(
                prompt="In two sentences, explain what greenhouse gases do.",
                category=TaskCategory.QA,
            )
        )
        done = await orchestrator.execute_task(created.task_id)
        resp = build_task_response(done)

        assert resp.status == TaskStatus.COMPLETED
        assert resp.final_response is not None and len(resp.final_response.strip()) > 0
        assert resp.total_latency_ms > 0
        assert resp.receipt is not None
        assert resp.receipt.energy_kwh is not None
        assert resp.receipt.carbon_kg is not None
    finally:
        db.dispose()
