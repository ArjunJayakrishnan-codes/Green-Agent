"""Unit tests for controlled multi-policy research benchmarks and paper exports."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db.database import DatabaseManager
from app.main import create_app
from app.schemas import RoutingPolicy
from fakes import FakeEnergyService, FakeOllamaClient


def _smart_fake_ollama(fail_hard_on_7b: bool = False) -> FakeOllamaClient:
    """Return a FakeOllamaClient whose responses satisfy benchmark verifiable checks."""
    from app.services.ollama_client import OllamaGenerateResult, OllamaTimeoutError

    def respond(model: str, prompt: str):
        if fail_hard_on_7b and model == "qwen2.5:7b" and ("SQLite" in prompt or "palindrome" in prompt):
            raise OllamaTimeoutError("timeout on hard prompt")
        lower = prompt.lower()
        if "japan" in lower:
            text = "The capital of Japan is Tokyo, and its official currency is the Japanese yen."
        elif "palindrome" in lower:
            text = (
                "Here is a clean Python solution running in O(n) time and O(n) space:\n\n"
                "```python\n"
                "def is_palindrome(s: str) -> bool:\n"
                "    cleaned = ''.join(ch.lower() for ch in s if ch.isalnum())\n"
                "    return cleaned == cleaned[::-1]\n"
                "assert is_palindrome('A man, a plan, a canal: Panama')\n"
                "assert not is_palindrome('hello')\n"
                "```\n"
                "Therefore it handles punctuation and casing cleanly."
            )
        elif "sqlite" in lower:
            text = (
                "1. Concurrency and durability: SQLite uses WAL mode with single-writer locks, whereas PostgreSQL supports MVCC.\n"
                "2. Memory and CPU energy trade-offs: SQLite avoids a separate server process and therefore lowers idle energy.\n"
                "3. Migration criteria: Move from SQLite to PostgreSQL when concurrent multi-user writes dominate."
            )
        else:
            text = "Here is a clear, complete, and well-structured response. Because factors interact, we conclude clearly."
        return OllamaGenerateResult(
            model=model,
            response_text=text,
            latency_ms=120.0 if "0.5b" in model else (450.0 if "3b" in model else 950.0),
            input_tokens=20,
            output_tokens=45,
            total_duration_ns=120_000_000,
            load_duration_ns=0,
            eval_duration_ns=120_000_000,
            done_reason="stop",
            raw_meta={"done": True, "done_reason": "stop"},
        )

    return FakeOllamaClient(
        responses={
            "qwen2.5:0.5b": respond,
            "qwen2.5:3b": respond,
            "qwen2.5:7b": respond,
        }
    )


def _build_client(test_settings: Settings, db_manager: DatabaseManager) -> TestClient:
    app = create_app(
        settings=test_settings,
        ollama_client=_smart_fake_ollama(),  # type: ignore[arg-type]
        energy_service=FakeEnergyService(test_settings),
        db_manager=db_manager,
    )
    return TestClient(app)


def test_benchmark_suites_listed(test_settings: Settings, db_manager: DatabaseManager) -> None:
    with _build_client(test_settings, db_manager) as client:
        res = client.get("/api/benchmarks/suites")
        assert res.status_code == 200
        suites = res.json()
        ids = {s["suite_id"] for s in suites}
        assert {"quick_3", "balanced_6", "full_9"}.issubset(ids)
        assert next(s for s in suites if s["suite_id"] == "full_9")["prompt_count"] == 9


def test_experiment_end_to_end_and_paper_exports(
    test_settings: Settings, db_manager: DatabaseManager
) -> None:
    with _build_client(test_settings, db_manager) as client:
        res = client.post(
            "/api/experiments",
            json={
                "name": "Test Table 1",
                "suite_id": "quick_3",
                "policies": [
                    RoutingPolicy.GREEN_ADAPTIVE.value,
                    RoutingPolicy.COMPLEXITY_RULE.value,
                    RoutingPolicy.CASCADE_SMALL.value,
                    RoutingPolicy.LARGEST_BASELINE.value,
                ],
                "async_mode": False,
            },
        )
        assert res.status_code == 201
        exp = res.json()
        exp_id = exp["experiment_id"]
        assert exp["status"] == "completed"
        assert exp["total_runs"] == 12
        assert exp["completed_runs"] == 12
        assert exp["failed_runs"] == 0
        assert len(exp["policy_summaries"]) == 4
        assert len(exp["pareto_points"]) == 12
        assert len(exp["tier_breakdown"]) >= 3
        assert "\\begin{table*}[t]" in exp["latex_table"]
        assert "\\bottomrule" in exp["latex_table"]
        assert "| Policy |" in exp["markdown_table"]
        assert exp["research_findings"]
        assert "Experimental Setup" in exp["methodology_paragraph"]

        # Verify adaptive saved energy relative to largest baseline and populated new paper metrics
        by_policy = {s["policy"]: s for s in exp["policy_summaries"]}
        assert by_policy["green_adaptive"]["energy_saved_vs_largest_pct"] > 0
        assert by_policy["green_adaptive"]["energy_per_accepted_uwh"] is not None
        assert by_policy["green_adaptive"]["quality_energy_efficiency"] is not None
        assert by_policy["green_adaptive"]["first_pass_acceptance_pct"] is not None
        assert by_policy["cascade_small"]["runs_completed"] == 3

        # Verify listing & exports
        listed = client.get("/api/experiments")
        assert listed.status_code == 200
        assert listed.json()[0]["experiment_id"] == exp_id

        csv_tasks = client.get(f"/api/experiments/{exp_id}/export?format=csv_tasks")
        assert csv_tasks.status_code == 200
        assert "text/csv" in csv_tasks.headers["content-type"]
        assert len(csv_tasks.text.strip().splitlines()) == 13  # header + 12 runs

        csv_sum = client.get(f"/api/experiments/{exp_id}/export?format=csv_summary")
        assert csv_sum.status_code == 200
        assert len(csv_sum.text.strip().splitlines()) == 5  # header + 4 policies

        tex = client.get(f"/api/experiments/{exp_id}/export?format=latex")
        assert tex.status_code == 200
        assert "\\begin{tabular}" in tex.text

        md = client.get(f"/api/experiments/{exp_id}/export?format=markdown")
        assert md.status_code == 200
        assert "| GreenAgent Adaptive |" in md.text

        js = client.get(f"/api/experiments/{exp_id}/export?format=json")
        assert js.status_code == 200
        assert exp_id in js.text

        bad_fmt = client.get(f"/api/experiments/{exp_id}/export?format=xml")
        assert bad_fmt.status_code == 400


def test_paired_only_comparison_prevents_survivorship_bias(
    test_settings: Settings, db_manager: DatabaseManager
) -> None:
    """If Always-Largest times out on hard prompts, savings must only compare shared completed prompts."""
    from app.services.benchmark import BENCHMARK_SUITES
    from app.services.complexity import ComplexityClassifier
    from app.services.ollama_client import OllamaTimeoutError

    clf = ComplexityClassifier()
    # Verify balanced_6 suite prompts classify cleanly into expected LOW/MEDIUM/HIGH tiers
    for p in BENCHMARK_SUITES["balanced_6"].prompts:
        res, _, _ = clf.classify(p.prompt, category=p.category)
        assert res.level == p.expected_tier, (
            f"Prompt {p.prompt_id} expected {p.expected_tier.value}, got {res.level.value} (score={res.score})"
        )

    # Simulate qwen2.5:7b timing out on coding/analysis prompts while 0.5b/3b succeed cleanly
    app = create_app(
        settings=test_settings,
        ollama_client=_smart_fake_ollama(fail_hard_on_7b=True),  # type: ignore[arg-type]
        energy_service=FakeEnergyService(test_settings),
        db_manager=db_manager,
    )
    with TestClient(app) as client:
        res = client.post(
            "/api/experiments",
            json={
                "name": "Survivorship Bias Test",
                "suite_id": "quick_3",
                "policies": [
                    RoutingPolicy.GREEN_ADAPTIVE.value,
                    RoutingPolicy.LARGEST_BASELINE.value,
                ],
                "async_mode": False,
            },
        )
        assert res.status_code == 201
        exp = res.json()
        by_pol = {s["policy"]: s for s in exp["policy_summaries"]}
        assert by_pol["largest_baseline"]["runs_completed"] == 1
        assert by_pol["largest_baseline"]["runs_failed"] == 2
        assert by_pol["green_adaptive"]["paired_runs_vs_largest"] == 1
        # On the single shared prompt (low_qa_1): 0.5b (10 µWh) vs 7b (100 µWh) = +90% saved!
        assert by_pol["green_adaptive"]["energy_saved_vs_largest_pct"] == 90.0
        assert any("Incomplete run warning" in f for f in exp["research_findings"])
