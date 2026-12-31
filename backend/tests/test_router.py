"""Unit tests for ModelRouter and GAR-inspired constraints."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.schemas import ComplexityLevel, QualityRequirement, RoutingPolicy, TaskCategory
from app.services.complexity import ComplexityClassifier
from app.services.router import ModelRouter, ObservedModelStats


def _make_complexity(level: ComplexityLevel):
    clf = ComplexityClassifier()
    if level == ComplexityLevel.LOW:
        prompt = "What is the capital of France?"
        cat = TaskCategory.QA
    elif level == ComplexityLevel.MEDIUM:
        prompt = "Write a Python function to sort intervals and explain its algorithm and edge cases."
        cat = TaskCategory.CODING
    else:
        prompt = (
            "Analyze trade-offs and prove optimality step-by-step:\n"
            "1. Compare algorithms with math derivation and variance equation.\n"
            "2. Write Python FastAPI code with unit tests.\n"
            "3. Evaluate architecture failure modes and edge cases.\n"
            + " ".join(["detailed systems requirement"] * 45)
        )
        cat = TaskCategory.ANALYSIS
    res, resolved_cat, _ = clf.classify(prompt, category=cat)
    return res, resolved_cat


def test_complexity_rule_routes_by_tier(test_settings: Settings) -> None:
    router = ModelRouter(test_settings)
    avail = {"qwen2.5:0.5b", "qwen2.5:3b", "qwen2.5:7b"}

    low_c, low_cat = _make_complexity(ComplexityLevel.LOW)
    d_low = router.route(low_c, low_cat, QualityRequirement.STANDARD, avail, 500.0, policy=RoutingPolicy.COMPLEXITY_RULE)
    assert d_low.selected_model == "qwen2.5:0.5b"

    med_c, med_cat = _make_complexity(ComplexityLevel.MEDIUM)
    d_med = router.route(med_c, med_cat, QualityRequirement.STANDARD, avail, 500.0, policy=RoutingPolicy.COMPLEXITY_RULE)
    assert d_med.selected_model == "qwen2.5:3b"

    high_c, high_cat = _make_complexity(ComplexityLevel.HIGH)
    d_high = router.route(high_c, high_cat, QualityRequirement.STANDARD, avail, 500.0, policy=RoutingPolicy.COMPLEXITY_RULE)
    assert d_high.selected_model == "qwen2.5:7b"


def test_green_adaptive_prefers_smallest_feasible_model(test_settings: Settings) -> None:
    router = ModelRouter(test_settings)
    avail = {"qwen2.5:0.5b", "qwen2.5:3b", "qwen2.5:7b"}
    low_c, low_cat = _make_complexity(ComplexityLevel.LOW)

    decision = router.route(
        low_c, low_cat, QualityRequirement.STANDARD, avail, 500.0, policy=RoutingPolicy.GREEN_ADAPTIVE
    )
    assert decision.selected_model == "qwen2.5:0.5b"
    assert decision.expected_energy_kwh is not None
    assert decision.expected_carbon_kg is not None
    assert "lowest-carbon feasible" in decision.routing_reason


def test_strict_quality_constraint_routes_to_larger_model(test_settings: Settings) -> None:
    router = ModelRouter(test_settings)
    avail = {"qwen2.5:0.5b", "qwen2.5:3b", "qwen2.5:7b"}
    med_c, med_cat = _make_complexity(ComplexityLevel.MEDIUM)

    decision = router.route(
        med_c, med_cat, QualityRequirement.STRICT, avail, 500.0, policy=RoutingPolicy.GREEN_ADAPTIVE
    )
    assert decision.selected_model == "qwen2.5:7b"


def test_latency_slo_excludes_slow_observed_model(test_settings: Settings) -> None:
    router = ModelRouter(test_settings)
    avail = {"qwen2.5:0.5b", "qwen2.5:3b", "qwen2.5:7b"}
    high_c, high_cat = _make_complexity(ComplexityLevel.HIGH)

    stats = {
        "qwen2.5:7b|high": ObservedModelStats(
            model="qwen2.5:7b", run_count=10, accepted_count=10, avg_quality_score=0.95, avg_energy_kwh=0.0002, p95_latency_ms=60000.0
        ),
        "qwen2.5:3b|high": ObservedModelStats(
            model="qwen2.5:3b", run_count=10, accepted_count=9, avg_quality_score=0.84, avg_energy_kwh=0.00006, p95_latency_ms=9000.0
        ),
    }
    decision = router.route(
        high_c,
        high_cat,
        QualityRequirement.STANDARD,
        avail,
        500.0,
        policy=RoutingPolicy.GREEN_ADAPTIVE,
        observed_stats=stats,
        p95_latency_slo_ms=20000.0,
    )
    assert decision.selected_model == "qwen2.5:3b"


def test_dual_multiplier_increases_under_carbon_budget_pressure(test_settings: Settings) -> None:
    router = ModelRouter(test_settings)
    budget = test_settings.carbon_budget_g_per_hour
    lam_low = router.update_carbon_dual(budget * 0.1)
    lam_high = router.update_carbon_dual(budget * 1.5)
    assert lam_high > lam_low


def test_no_available_models_raises(test_settings: Settings) -> None:
    router = ModelRouter(test_settings)
    low_c, low_cat = _make_complexity(ComplexityLevel.LOW)
    with pytest.raises(RuntimeError, match="No compatible local Ollama models"):
        router.route(low_c, low_cat, QualityRequirement.STANDARD, set(), 500.0)


def test_unavailable_tier_falls_back_gracefully(test_settings: Settings) -> None:
    router = ModelRouter(test_settings)
    low_c, low_cat = _make_complexity(ComplexityLevel.LOW)
    decision = router.route(
        low_c, low_cat, QualityRequirement.STANDARD, {"qwen2.5:3b"}, 500.0
    )
    assert decision.selected_model == "qwen2.5:3b"


def test_monotonic_scaling_prevents_prior_vs_observed_inversion(test_settings: Settings) -> None:
    """An unmeasured larger model MUST NEVER look cheaper/faster than an observed smaller model."""
    router = ModelRouter(test_settings)
    avail = {"qwen2.5:0.5b", "qwen2.5:3b", "qwen2.5:7b"}
    low_c, low_cat = _make_complexity(ComplexityLevel.LOW)
    med_c, med_cat = _make_complexity(ComplexityLevel.MEDIUM)

    # Real-world scenario that broke the old router:
    # 0.5b & 3b have slower real CPU observations; 7b has NO observations yet!
    stats = {
        "qwen2.5:0.5b": ObservedModelStats(
            model="qwen2.5:0.5b",
            run_count=5,
            accepted_count=5,
            avg_quality_score=0.90,
            avg_energy_kwh=0.000057,
            p95_latency_ms=18600.0,
            avg_energy_kwh_per_output_token=0.00000025,
            avg_ms_per_output_token=30.0,
        ),
        "qwen2.5:0.5b|low": ObservedModelStats(
            model="qwen2.5:0.5b",
            run_count=3,
            accepted_count=3,
            avg_quality_score=0.95,
            avg_energy_kwh=0.000057,
            p95_latency_ms=18600.0,
            avg_energy_kwh_per_output_token=0.00000025,
            avg_ms_per_output_token=30.0,
        ),
        "qwen2.5:3b": ObservedModelStats(
            model="qwen2.5:3b",
            run_count=4,
            accepted_count=4,
            avg_quality_score=0.92,
            avg_energy_kwh=0.000242,
            p95_latency_ms=31700.0,
            avg_energy_kwh_per_output_token=0.0000012,
            avg_ms_per_output_token=120.0,
        ),
        "qwen2.5:3b|medium": ObservedModelStats(
            model="qwen2.5:3b",
            run_count=3,
            accepted_count=3,
            avg_quality_score=0.92,
            avg_energy_kwh=0.000242,
            p95_latency_ms=31700.0,
            avg_energy_kwh_per_output_token=0.0000012,
            avg_ms_per_output_token=120.0,
        ),
    }
    meta = {
        "qwen2.5:0.5b": {"name": "qwen2.5:0.5b", "size": 397_000_000, "details": {"parameter_size": "494M"}},
        "qwen2.5:3b": {"name": "qwen2.5:3b", "size": 1_900_000_000, "details": {"parameter_size": "3.1B"}},
        "qwen2.5:7b": {"name": "qwen2.5:7b", "size": 4_700_000_000, "details": {"parameter_size": "7.6B"}},
    }

    d_low = router.route(
        low_c, low_cat, QualityRequirement.STANDARD, avail, 670.0,
        observed_stats=stats, model_metadata=meta,
    )
    assert d_low.selected_model == "qwen2.5:0.5b"
    e_low = [c.expected_energy_kwh for c in d_low.candidates]
    assert e_low[0] < e_low[1] < e_low[2]

    d_med = router.route(
        med_c, med_cat, QualityRequirement.STANDARD, avail, 670.0,
        observed_stats=stats, model_metadata=meta,
    )
    assert d_med.selected_model == "qwen2.5:3b"
    e_med = [c.expected_energy_kwh for c in d_med.candidates]
    assert e_med[0] < e_med[1] < e_med[2]
