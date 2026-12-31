"""Standalone CLI runner to execute controlled GreenAgent research benchmarks.

Example:
    python scripts/run_benchmark.py --suite balanced_6 --name "Paper Table 1" --out exports/
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings
from app.db.database import DatabaseManager
from app.schemas import ExperimentCreateRequest, RoutingPolicy
from app.services.benchmark import BenchmarkService
from app.services.complexity import ComplexityClassifier
from app.services.energy import EnergyMeasurementService
from app.services.ollama_client import OllamaClient
from app.services.orchestrator import GreenAgentOrchestrator
from app.services.quality import QualityEvaluator
from app.services.router import ModelRouter


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run a controlled GreenAgent research benchmark.")
    parser.add_argument("--name", default="CLI Research Benchmark", help="Experiment name")
    parser.add_argument("--suite", default="quick_3", choices=["quick_3", "balanced_6", "full_9"])
    parser.add_argument(
        "--policies",
        default="smallest_only,green_adaptive,complexity_rule,largest_baseline",
        help="Comma-separated routing policies",
    )
    parser.add_argument("--out", default="./exports", help="Directory for CSV/LaTeX/JSON exports")
    args = parser.parse_args()

    settings = get_settings()
    db = DatabaseManager(settings.resolved_database_url())
    db.init_schema()
    orch = GreenAgentOrchestrator(
        settings=settings,
        db_manager=db,
        ollama_client=OllamaClient(settings.ollama_base_url, settings.ollama_timeout_seconds),
        classifier=ComplexityClassifier(),
        router=ModelRouter(settings),
        energy_service=EnergyMeasurementService(settings),
        quality_evaluator=QualityEvaluator(),
    )
    svc = BenchmarkService(orch)
    policies = [RoutingPolicy(p.strip()) for p in args.policies.split(",") if p.strip()]
    exp = svc.create_experiment(
        ExperimentCreateRequest(name=args.name, suite_id=args.suite, policies=policies, async_mode=False)
    )
    print(f"Running experiment {exp.experiment_id} ({exp.total_runs} runs)...")
    await svc.execute_experiment(exp.experiment_id)
    detail = svc.get_experiment_detail(exp.experiment_id)
    assert detail is not None

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = out_dir / f"greenagent_{exp.experiment_id[:8]}"
    (prefix.with_name(prefix.name + "_full.json")).write_text(
        json.dumps(detail.model_dump(mode="json"), indent=2), encoding="utf-8"
    )
    (prefix.with_name(prefix.name + "_table.tex")).write_text(detail.latex_table, encoding="utf-8")
    (prefix.with_name(prefix.name + "_summary.md")).write_text(detail.markdown_table, encoding="utf-8")
    tasks_csv, _ = svc.export_csv(exp.experiment_id, "tasks")
    summary_csv, _ = svc.export_csv(exp.experiment_id, "summary")
    (prefix.with_name(prefix.name + "_tasks.csv")).write_text(tasks_csv, encoding="utf-8")
    (prefix.with_name(prefix.name + "_summary.csv")).write_text(summary_csv, encoding="utf-8")

    print("\n" + detail.markdown_table + "\n")
    print("Findings:")
    for f in detail.research_findings:
        print(f"  - {f}")
    print(f"\nExported paper artifacts to: {out_dir.resolve()}")
    db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
