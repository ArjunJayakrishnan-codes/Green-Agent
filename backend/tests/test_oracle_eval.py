"""Unit tests for the verifiable Oracle-Gap evaluation dataset, graders, and replay API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.data.eval_dataset import EVAL_PROBLEMS, EVAL_SUITES, grade_problem
from app.db.database import DatabaseManager
from app.main import create_app
from app.services.ollama_client import OllamaGenerateResult
from fakes import FakeEnergyService, FakeOllamaClient


def test_graders_math_coding_mcq() -> None:
    pmap = {p.problem_id: p for p in EVAL_PROBLEMS}

    ok, _ = grade_problem("Energy is 0.48 kWh -> 321.6 g.\nFINAL_ANSWER: 321.6", pmap["math_m1"])
    assert ok
    ok, _ = grade_problem("FINAL_ANSWER: 99.0", pmap["math_m1"])
    assert not ok

    good_code = (
        "```python\n"
        "def is_valid_palindrome(s: str) -> bool:\n"
        "    c = ''.join(ch.lower() for ch in s if ch.isalnum())\n"
        "    return c == c[::-1]\n"
        "```"
    )
    bad_code = (
        "```python\n"
        "def is_valid_palindrome(s: str) -> bool:\n"
        "    c = ''.join(ch.lower() if ch.isalnum() else ' ' for ch in s)\n"
        "    return c == c[::-1]\n"
        "```"
    )
    assert grade_problem(good_code, pmap["code_m1"])[0] is True
    assert grade_problem(bad_code, pmap["code_m1"])[0] is False

    assert grade_problem("Therefore Bayes theorem gives ~50%.\nFINAL_ANSWER: B", pmap["mcq_h1"])[0] is True
    assert grade_problem("FINAL_ANSWER: D", pmap["mcq_h1"])[0] is False


def test_oracle_matrix_replay_and_exports(test_settings: Settings, db_manager: DatabaseManager) -> None:
    pmap = {p.problem_id: p for p in EVAL_PROBLEMS}

    def smart_model(model: str, prompt: str):
        # Match problem cleanly
        prob = next(p for p in EVAL_PROBLEMS if p.prompt == prompt)
        # Simulate realistic capability gap:
        #   0.5b passes easy only; 3b passes easy+medium; 7b passes all
        should_pass = (
            prob.difficulty == "easy"
            or (prob.difficulty == "medium" and model in {"qwen2.5:3b", "qwen2.5:7b"})
            or (prob.difficulty == "hard" and model == "qwen2.5:7b")
        )
        if should_pass:
            if prob.domain == "math":
                txt = f"FINAL_ANSWER: {prob.expected_number:g}"
            elif prob.domain == "mcq":
                txt = f"FINAL_ANSWER: {prob.expected_choice}"
            else:
                # Provide working function implementations for quick_12
                impls = {
                    "code_e1": "def sum_evens(nums): return sum(x for x in nums if x % 2 == 0)",
                    "code_m1": "def is_valid_palindrome(s): c=''.join(ch.lower() for ch in s if ch.isalnum()); return c==c[::-1]",
                    "code_m2": "def merge_intervals(iv):\n iv=sorted(iv); out=[]\n for a,b in iv:\n  if not out or a>out[-1][1]: out.append([a,b])\n  else: out[-1][1]=max(out[-1][1],b)\n return out",
                    "code_h2": "def coin_change(coins, amt):\n dp=[0]+[10**9]*amt\n for i in range(1,amt+1):\n  for c in coins:\n   if c<=i: dp[i]=min(dp[i],dp[i-c]+1)\n return -1 if dp[amt]>=10**9 else dp[amt]",
                }
                txt = f"```python\n{impls.get(prob.problem_id, 'pass')}\n```"
        else:
            if prob.domain == "math":
                txt = "FINAL_ANSWER: -999"
            elif prob.domain == "mcq":
                txt = "FINAL_ANSWER: D" if prob.expected_choice != "D" else "FINAL_ANSWER: A"
            else:
                txt = "```python\ndef wrong(): return 0\n```"

        return OllamaGenerateResult(
            model=model,
            response_text=txt,
            latency_ms=100.0 if "0.5b" in model else (400.0 if "3b" in model else 900.0),
            input_tokens=20,
            output_tokens=25,
            total_duration_ns=100_000_000,
            load_duration_ns=0,
            eval_duration_ns=100_000_000,
            done_reason="stop",
            raw_meta={},
        )

    fake = FakeOllamaClient(
        responses={"qwen2.5:0.5b": smart_model, "qwen2.5:3b": smart_model, "qwen2.5:7b": smart_model}
    )
    app = create_app(
        settings=test_settings,
        ollama_client=fake,  # type: ignore[arg-type]
        energy_service=FakeEnergyService(test_settings),
        db_manager=db_manager,
    )
    with TestClient(app) as client:
        suites = client.get("/api/eval/suites")
        assert suites.status_code == 200
        assert len(suites.json()) == 3
        assert len(EVAL_SUITES["full_30"][2]) == 30

        res = client.post(
            "/api/eval/matrices",
            json={"name": "Test Oracle Matrix", "suite_id": "quick_12", "async_mode": False},
        )
        assert res.status_code == 201
        data = res.json()
        mid = data["matrix_id"]
        assert data["status"] == "completed"
        assert data["complete_problem_count"] == 12
        assert len(data["model_overview"]) == 3
        assert len(data["sweep_curve"]) == 10
        assert len(data["grid_sensitivity"]) == 6
        assert "\\begin{table*}[t]" in data["latex_table"]

        by_pol = {p["policy"]: p for p in data["policies"]}
        assert by_pol["oracle"]["accuracy_pct"] == 100.0
        assert by_pol["oracle"]["oracle_energy_ratio"] == 1.0
        assert by_pol["largest_baseline"]["accuracy_pct"] == 100.0
        assert by_pol["smallest_only"]["accuracy_pct"] < by_pol["largest_baseline"]["accuracy_pct"]

        # Verify threshold replay & exports
        det = client.get(f"/api/eval/matrices/{mid}?threshold=0.75")
        assert det.status_code == 200
        assert det.json()["quality_threshold"] == 0.75

        csv_res = client.get(f"/api/eval/matrices/{mid}/export?format=csv")
        assert csv_res.status_code == 200
        assert len(csv_res.text.strip().splitlines()) == 37  # header + 12 * 3

        tex_res = client.get(f"/api/eval/matrices/{mid}/export?format=latex")
        assert tex_res.status_code == 200
        assert "Best Possible" in tex_res.text

    assert pmap["math_e1"].expected_number == 22.0
