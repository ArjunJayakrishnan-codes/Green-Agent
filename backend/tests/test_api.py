"""API endpoint tests using FastAPI TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db.database import DatabaseManager
from app.main import create_app
from fakes import FakeEnergyService, FakeOllamaClient


def _build_client(test_settings: Settings, db_manager: DatabaseManager) -> TestClient:
    app = create_app(
        settings=test_settings,
        ollama_client=FakeOllamaClient(),  # type: ignore[arg-type]
        energy_service=FakeEnergyService(test_settings),
        db_manager=db_manager,
    )
    return TestClient(app)


def test_health_and_models_endpoints(test_settings: Settings, db_manager: DatabaseManager) -> None:
    with _build_client(test_settings, db_manager) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        h = health.json()
        assert h["status"] == "ok"
        assert h["ollama_reachable"] is True
        assert h["database_ok"] is True

        models = client.get("/api/models")
        assert models.status_code == 200
        m = models.json()
        assert m["ollama_reachable"] is True
        assert m["configured_tiers"]["small"] == "qwen2.5:0.5b"
        assert m["missing_configured_models"] == []


def test_full_task_receipt_history_metrics_flow(test_settings: Settings, db_manager: DatabaseManager) -> None:
    with _build_client(test_settings, db_manager) as client:
        res = client.post(
            "/api/tasks",
            json={
                "prompt": "What is renewable energy?",
                "category": "qa",
                "quality_requirement": "standard",
                "run_baseline": True,
            },
        )
        assert res.status_code == 201
        task = res.json()
        task_id = task["task_id"]
        assert task["status"] == "completed"
        assert task["receipt"]["task_id"] == task_id
        assert task["baseline_comparison"]["baseline_type"] == "measured_same_task"

        got = client.get(f"/api/tasks/{task_id}")
        assert got.status_code == 200
        assert got.json()["final_model"] == task["final_model"]

        rec = client.get(f"/api/tasks/{task_id}/receipt")
        assert rec.status_code == 200
        assert rec.json()["energy_kwh"] == task["energy_kwh"]

        hist = client.get("/api/history")
        assert hist.status_code == 200
        assert hist.json()["total"] == 1
        assert hist.json()["items"][0]["has_measured_baseline"] is True

        metrics = client.get("/api/metrics")
        assert metrics.status_code == 200
        mt = metrics.json()
        assert mt["total_tasks"] == 1
        assert mt["completed_tasks"] == 1
        assert mt["measured_baseline_count"] == 1
        assert mt["paired_energy_saved_pct"] is not None


def test_validation_and_404_errors(test_settings: Settings, db_manager: DatabaseManager) -> None:
    with _build_client(test_settings, db_manager) as client:
        bad = client.post("/api/tasks", json={"prompt": ""})
        assert bad.status_code == 422

        missing = client.get("/api/tasks/nonexistent-id")
        assert missing.status_code == 404

        missing_rec = client.get("/api/tasks/nonexistent-id/receipt")
        assert missing_rec.status_code == 404
