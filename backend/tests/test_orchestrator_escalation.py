"""Unit tests for orchestrator escalation, receipt generation, and SQLite persistence."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.db.database import DatabaseManager
from app.schemas import QualityRequirement, QualityStatus, TaskCategory, TaskCreateRequest, TaskStatus
from app.services.complexity import ComplexityClassifier
from app.services.ollama_client import OllamaModelNotFoundError
from app.services.orchestrator import GreenAgentOrchestrator, build_task_response
from app.services.quality import QualityEvaluator
from app.services.router import ModelRouter
from fakes import FakeEnergyService, FakeOllamaClient


def _make_orchestrator(settings: Settings, db: DatabaseManager, ollama: FakeOllamaClient) -> GreenAgentOrchestrator:
    return GreenAgentOrchestrator(
        settings=settings,
        db_manager=db,
        ollama_client=ollama,  # type: ignore[arg-type]
        classifier=ComplexityClassifier(),
        router=ModelRouter(settings),
        energy_service=FakeEnergyService(settings),
        quality_evaluator=QualityEvaluator(),
    )


@pytest.mark.asyncio
async def test_escalation_on_poor_initial_output(test_settings: Settings, db_manager: DatabaseManager) -> None:
    ollama = FakeOllamaClient(
        responses={
            "qwen2.5:0.5b": "I am not sure.",
            "qwen2.5:3b": (
                "The capital of France is Paris. Paris is located in northern France "
                "along the Seine River and has been the country's capital for centuries."
            ),
        }
    )
    orch = _make_orchestrator(test_settings, db_manager, ollama)
    created = orch.create_task_record(
        TaskCreateRequest(
            prompt="What is the capital of France?",
            category=TaskCategory.QA,
            quality_requirement=QualityRequirement.STANDARD,
            run_baseline=True,
        )
    )
    done = await orch.execute_task(created.task_id, run_baseline=True)
    resp = build_task_response(done)

    assert resp.status == TaskStatus.COMPLETED
    assert resp.initial_model == "qwen2.5:0.5b"
    assert resp.final_model == "qwen2.5:3b"
    assert resp.escalated is True
    assert resp.escalation_count == 1
    assert resp.quality_status == QualityStatus.ACCEPTED
    # Total adaptive energy = 0.000010 (0.5b) + 0.000040 (3b) = 0.000050
    assert resp.energy_kwh == pytest.approx(0.000050)
    # Paired baseline ran qwen2.5:7b (0.000100) -> 50% saved!
    assert resp.baseline_comparison is not None
    assert resp.baseline_comparison.baseline_model == "qwen2.5:7b"
    assert resp.baseline_comparison.energy_saved_pct == pytest.approx(50.0)
    # Receipt matches execution
    assert resp.receipt is not None
    assert resp.receipt.escalation_path == ["qwen2.5:0.5b", "qwen2.5:3b"]
    assert resp.receipt.energy_saved_pct == pytest.approx(50.0)

    # Verify persistence across a fresh DB session
    reloaded = orch.load_task(created.task_id)
    assert reloaded is not None
    assert reloaded.receipt is not None
    assert len(reloaded.attempts) == 3  # 2 adaptive + 1 baseline


@pytest.mark.asyncio
async def test_escalation_on_ollama_model_error(test_settings: Settings, db_manager: DatabaseManager) -> None:
    ollama = FakeOllamaClient(
        responses={
            "qwen2.5:0.5b": OllamaModelNotFoundError("model missing"),
            "qwen2.5:3b": (
                "Photosynthesis converts sunlight, water, and carbon dioxide into glucose "
                "and oxygen inside plant chloroplasts."
            ),
        }
    )
    orch = _make_orchestrator(test_settings, db_manager, ollama)
    created = orch.create_task_record(TaskCreateRequest(prompt="What is photosynthesis?"))
    done = await orch.execute_task(created.task_id)
    assert done.status == TaskStatus.COMPLETED.value
    assert done.escalated is True
    assert done.final_model == "qwen2.5:3b"
    assert "model missing" in (done.escalation_reason or "")


@pytest.mark.asyncio
async def test_max_escalation_stops_gracefully(test_settings: Settings, db_manager: DatabaseManager) -> None:
    ollama = FakeOllamaClient(
        responses={
            "qwen2.5:0.5b": "I cannot answer.",
            "qwen2.5:3b": "I cannot answer.",
            "qwen2.5:7b": "I cannot answer.",
        }
    )
    orch = _make_orchestrator(test_settings, db_manager, ollama)
    created = orch.create_task_record(
        TaskCreateRequest(prompt="What is the meaning of X?", max_escalations=1)
    )
    done = await orch.execute_task(created.task_id)
    assert done.status == TaskStatus.COMPLETED.value
    assert done.quality_status == QualityStatus.MAX_ESCALATION_REACHED.value
    assert done.escalation_count == 1
    assert done.final_model == "qwen2.5:3b"
