"""GreenAgent constrained carbon-aware model router with empirical parameter-scaling law.

Zero-hardcode design:
  1. Model compute cost scales physically with real parameter count (parsed from
     Ollama `/api/tags` metadata) and empirical per-output-token energy/latency
     rates observed on the host machine.
  2. Cold-start / unobserved models inherit the empirical `(energy, latency)` per
     `(billion_params * output_token)` rate measured on other models, eliminating
     prior-vs-observed asymmetry (where an unmeasured 7B model could falsely look
     cheaper/faster than a measured 3B model!).
  3. Enforces strict monotonicity across model scale for uncalibrated estimates.
  4. Quality priors are derived continuously from model scale relative to task
     complexity and blended only with tier-scoped `(model|complexity)` history so
     easy QA successes never contaminate coding/analysis routing.

"""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass
from typing import Any

from app.config import Settings
from app.schemas import (
    CandidateModelEvaluation,
    ComplexityLevel,
    ComplexityResult,
    QualityRequirement,
    RoutingConstraintSnapshot,
    RoutingDecision,
    RoutingPolicy,
    TaskCategory,
)

QUALITY_FLOOR_BY_REQ: dict[QualityRequirement, float] = {
    QualityRequirement.LOW: 0.52,
    QualityRequirement.STANDARD: 0.66,
    QualityRequirement.HIGH: 0.78,
    QualityRequirement.STRICT: 0.88,
}

# Approximate output length expectations by complexity tier (used for relative scaling).
ESTIMATED_OUTPUT_TOKENS_BY_LEVEL: dict[ComplexityLevel, float] = {
    ComplexityLevel.LOW: 45.0,
    ComplexityLevel.MEDIUM: 280.0,
    ComplexityLevel.HIGH: 420.0,
}

# Category difficulty shift applied continuously relative to model capability gap
CATEGORY_DIFFICULTY_SHIFT: dict[TaskCategory, float] = {
    TaskCategory.SUMMARIZATION: -0.05,
    TaskCategory.QA: -0.04,
    TaskCategory.GENERAL: 0.0,
    TaskCategory.WRITING: 0.02,
    TaskCategory.CODING: 0.14,
    TaskCategory.MATH: 0.16,
    TaskCategory.REASONING: 0.15,
    TaskCategory.ANALYSIS: 0.13,
}

_PARAM_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([bm])", re.IGNORECASE)


def parse_model_scale_b(model_name: str, model_meta: dict[str, Any] | None = None) -> float:
    """Extract approximate parameter count (in billions) dynamically from Ollama metadata."""
    if model_meta:
        details = model_meta.get("details") or {}
        param_str = details.get("parameter_size")
        if isinstance(param_str, str):
            match = _PARAM_SIZE_RE.search(param_str)
            if match:
                val = float(match.group(1))
                unit = match.group(2).lower()
                return max(0.1, val / 1000.0 if unit == "m" else val)
        size_bytes = model_meta.get("size")
        if isinstance(size_bytes, (int, float)) and size_bytes > 0:
            # Typical Q4 quantized weights ≈ 0.58–0.65 GB per billion parameters
            return max(0.1, (float(size_bytes) / (1024**3)) / 0.60)

    # Fallback: parse tag string like `qwen2.5:0.5b`, `llama3:8b`, `phi3:3.8b`
    match = _PARAM_SIZE_RE.search(model_name)
    if match:
        val = float(match.group(1))
        unit = match.group(2).lower()
        return max(0.1, val / 1000.0 if unit == "m" else val)

    # Unknown custom tag fallback (neutral 3B-class assumption)
    return 3.0


@dataclass
class ObservedModelStats:
    model: str
    run_count: int
    accepted_count: int
    avg_quality_score: float | None = None
    avg_energy_kwh: float | None = None
    p95_latency_ms: float | None = None
    avg_energy_kwh_per_output_token: float | None = None
    avg_ms_per_output_token: float | None = None


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, x))))


class ModelRouter:
    """Decoupled, scale-aware model routing engine independent of the FastAPI layer."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._dual_lambda: float = 0.0

    @property
    def configured_tiers(self) -> list[tuple[str, str]]:
        return self.settings.tier_models

    def tier_for_model(self, model: str) -> str:
        for tier, name in self.configured_tiers:
            if name == model:
                return tier
        return "custom"

    def ordered_escalation_chain(
        self, available_models: set[str], current_model: str
    ) -> list[str]:
        """Return ordered higher-capability available models after `current_model`."""
        chain: list[str] = []
        seen: set[str] = set()
        for _tier, name in self.configured_tiers:
            if name in available_models and name not in seen:
                chain.append(name)
                seen.add(name)
        for name in self.settings.fallback_models:
            if name in available_models and name not in seen:
                chain.append(name)
                seen.add(name)

        if current_model in chain:
            return chain[chain.index(current_model) + 1 :]
        return [m for m in chain if m != current_model]

    def largest_available_model(self, available_models: set[str]) -> str | None:
        """Select the largest configured tier model available for fair baselines."""
        for _tier, name in reversed(self.configured_tiers):
            if name in available_models:
                return name
        for name in reversed(self.settings.fallback_models):
            if name in available_models:
                return name
        if available_models:
            return sorted(available_models)[-1]
        return None

    def update_carbon_dual(self, carbon_used_last_hour_g: float) -> float:
        """Primal-dual-inspired update for online carbon budget pressure (heuristic)."""
        budget = self.settings.carbon_budget_g_per_hour
        if budget <= 0:
            self._dual_lambda = 0.0
            return 0.0
        utilization = carbon_used_last_hour_g / budget
        excess = utilization - 0.70
        step = self.settings.carbon_budget_dual_step
        if excess > 0:
            self._dual_lambda = min(3.0, max(0.0, self._dual_lambda + step * excess))
        else:
            self._dual_lambda = max(0.0, self._dual_lambda * 0.8 + step * excess)
        return round(self._dual_lambda, 4)

    def _estimate_host_scaling_rates(
        self,
        stats_map: dict[str, ObservedModelStats],
        scale_by_model: dict[str, float],
    ) -> tuple[float | None, float | None]:
        """Compute empirical host energy/latency per `(billion_params * output_token)`."""
        e_rates: list[float] = []
        ms_rates: list[float] = []
        for key, st in stats_map.items():
            # Use plain model keys (not tier-qualified duplicates) to avoid double counting
            if "|" in key or st.run_count < 1:
                continue
            scale_b = scale_by_model.get(st.model) or parse_model_scale_b(st.model)
            if scale_b <= 0:
                continue
            if st.avg_energy_kwh_per_output_token and st.avg_energy_kwh_per_output_token > 0:
                e_rates.append(st.avg_energy_kwh_per_output_token / scale_b)
            if st.avg_ms_per_output_token and st.avg_ms_per_output_token > 0:
                ms_rates.append(st.avg_ms_per_output_token / scale_b)

        ref_e = statistics.median(e_rates) if e_rates else None
        ref_ms = statistics.median(ms_rates) if ms_rates else None
        return ref_e, ref_ms

    def _prior_quality_from_scale(
        self,
        scale_b: float,
        complexity: ComplexityResult,
        category: TaskCategory,
    ) -> float:
        """Smooth capability curve from log parameter count vs. task complexity."""
        # Map parameter count logarithmically: 0.5B -> ~0.30, 1.5B -> ~0.78, 3B -> ~1.08, 7B -> ~1.48
        log_cap = math.log10(max(0.1, scale_b) * 4.0)
        difficulty = 0.25 + 1.15 * complexity.score + CATEGORY_DIFFICULTY_SHIFT.get(category, 0.0)
        # Logistic curve anchored so:
        #   - 0.5B clears STANDARD (0.66) on LOW QA/summarization, drops below on MEDIUM coding/math
        #   - 3B clears STANDARD (0.66) on MEDIUM coding/math, drops slightly below HIGH (0.78) on hard analysis
        #   - 7B clears HIGH (0.78) on hard analysis/reasoning
        margin = (log_cap - difficulty) * 2.5 + 0.85
        q = _sigmoid(margin)
        return max(0.25, min(0.95, q))

    def route(
        self,
        complexity: ComplexityResult,
        category: TaskCategory,
        quality_requirement: QualityRequirement,
        available_models: set[str],
        carbon_intensity_g_per_kwh: float,
        policy: RoutingPolicy | None = None,
        observed_stats: dict[str, ObservedModelStats] | None = None,
        carbon_used_last_hour_g: float = 0.0,
        p95_latency_slo_ms: float | None = None,
        exclude_models: set[str] | None = None,
        model_metadata: dict[str, dict[str, Any]] | None = None,
    ) -> RoutingDecision:
        """Choose the best eligible model under quality, latency, and carbon constraints."""
        active_policy = policy or RoutingPolicy(self.settings.default_routing_policy)
        slo_ms = p95_latency_slo_ms or self.settings.default_p95_latency_slo_ms
        quality_floor = QUALITY_FLOOR_BY_REQ[quality_requirement]
        excluded = exclude_models or set()
        stats_map = observed_stats or {}
        meta_map = model_metadata or {}

        dual_lambda = self.update_carbon_dual(carbon_used_last_hour_g)
        constraints = RoutingConstraintSnapshot(
            policy=active_policy,
            quality_floor=quality_floor,
            p95_latency_slo_ms=slo_ms,
            carbon_intensity_g_per_kwh=round(carbon_intensity_g_per_kwh, 3),
            carbon_budget_g_per_hour=self.settings.carbon_budget_g_per_hour,
            carbon_used_last_hour_g=round(carbon_used_last_hour_g, 6),
            dual_multiplier_lambda=dual_lambda,
        )

        # Build deduplicated ordered candidate list from configured tiers
        tier_entries: list[tuple[str, str]] = []
        seen: set[str] = set()
        for tier, name in self.configured_tiers:
            if name not in seen:
                tier_entries.append((tier, name))
                seen.add(name)

        if not any(name in available_models and name not in excluded for _t, name in tier_entries):
            for name in self.settings.fallback_models:
                if name not in seen:
                    tier_entries.append(("fallback", name))
                    seen.add(name)

        if not any(name in available_models and name not in excluded for _t, name in tier_entries):
            for name in sorted(available_models):
                if name not in excluded and name not in seen:
                    tier_entries.append(("custom", name))
                    seen.add(name)

        if not any(name in available_models and name not in excluded for _t, name in tier_entries):
            raise RuntimeError(
                "No compatible local Ollama models are available for routing. "
                f"Configured tiers: {dict(self.configured_tiers)}. "
                f"Installed: {sorted(available_models)}."
            )

        scale_by_model = {
            name: parse_model_scale_b(name, meta_map.get(name))
            for _t, name in tier_entries
        }
        ref_e_per_b_tok, ref_ms_per_b_tok = self._estimate_host_scaling_rates(stats_map, scale_by_model)
        est_out_tokens = ESTIMATED_OUTPUT_TOKENS_BY_LEVEL[complexity.level]
        min_scale = min(scale_by_model.values())

        # Step 1: Build raw candidate estimates
        raw_estimates: list[dict[str, Any]] = []
        for tier, model in tier_entries:
            scale_b = scale_by_model[model]
            tier_stats = stats_map.get(f"{model}|{complexity.level.value}")
            model_stats = stats_map.get(model)

            # Quality estimation: smooth scale-complexity prior with empirical-Bayes shrinkage
            # toward tier-scoped `(model|complexity)` observed quality & acceptance rate.
            prior_q = self._prior_quality_from_scale(scale_b, complexity, category)
            q_source = "scale_capability_curve"
            if tier_stats is not None and tier_stats.run_count >= 2 and tier_stats.avg_quality_score is not None:
                obs_acc = tier_stats.accepted_count / float(tier_stats.run_count)
                obs_q = 0.6 * tier_stats.avg_quality_score + 0.4 * obs_acc
                obs_weight = tier_stats.run_count / float(tier_stats.run_count + 5.0)
                est_q = max(0.20, min(0.98, (1.0 - obs_weight) * prior_q + obs_weight * obs_q))
                q_source = "observed_tier_history"
            else:
                est_q = prior_q

            # Energy & latency estimation:
            #   Priority 1: Direct tier-scoped observed stats (real local measurements!)
            #   Priority 2: Model's own empirical per-token rate * expected output tokens
            #   Priority 3: Host empirical `(energy, ms) / (B * tok)` * scale_b * expected output tokens
            #   Priority 4: Pure dimensionless relative scaling (`scale_b / min_scale`) on cold boot
            if tier_stats is not None and tier_stats.run_count >= 2 and tier_stats.avg_energy_kwh and tier_stats.p95_latency_ms:
                est_energy_kwh = tier_stats.avg_energy_kwh
                est_p95_ms = tier_stats.p95_latency_ms
                cost_source = "observed_history"
            elif model_stats is not None and model_stats.avg_energy_kwh_per_output_token and model_stats.avg_ms_per_output_token:
                est_energy_kwh = model_stats.avg_energy_kwh_per_output_token * est_out_tokens
                est_p95_ms = max(
                    model_stats.avg_ms_per_output_token * est_out_tokens * 1.15,
                    (model_stats.p95_latency_ms or 0.0) if (complexity.level == ComplexityLevel.HIGH and model_stats.run_count >= 3) else 0.0,
                )
                cost_source = "observed_per_token"
            elif model_stats is not None and model_stats.run_count >= 2 and model_stats.avg_energy_kwh and model_stats.p95_latency_ms:
                est_energy_kwh = model_stats.avg_energy_kwh
                est_p95_ms = model_stats.p95_latency_ms
                cost_source = "observed_model_history"
            elif ref_e_per_b_tok is not None and ref_ms_per_b_tok is not None:
                est_energy_kwh = ref_e_per_b_tok * scale_b * est_out_tokens
                est_p95_ms = ref_ms_per_b_tok * scale_b * est_out_tokens * 1.15
                cost_source = "parameter_scaling_anchored"
            else:
                rel_scale = scale_b / max(0.1, min_scale)
                # Dimensionless relative placeholder normalized around task output length
                # (only used on the very first run before any hardware telemetry exists).
                est_energy_kwh = 1e-6 * rel_scale * (est_out_tokens / 45.0)
                est_p95_ms = 1000.0 * rel_scale * (est_out_tokens / 45.0)
                cost_source = "relative_scale_prior"

            # Escalation-aware note (informational): if tier_stats exists, reflect direct success prob
            raw_estimates.append(
                {
                    "tier": tier,
                    "model": model,
                    "scale_b": scale_b,
                    "available": model in available_models and model not in excluded,
                    "excluded": model in excluded,
                    "est_q": est_q,
                    "est_energy_kwh": max(1e-8, est_energy_kwh),
                    "est_p95_ms": max(100.0, est_p95_ms),
                    "cost_source": cost_source,
                    "q_source": q_source,
                    "direct_tier_obs": tier_stats is not None and tier_stats.run_count >= 2,
                }
            )

        # Step 2: Enforce strict monotonicity across model scale for uncalibrated estimates.
        # NEVER overwrite a directly observed model's real telemetry with an unmeasured placeholder.
        ordered_by_scale = sorted(raw_estimates, key=lambda r: r["scale_b"])
        for i in range(1, len(ordered_by_scale)):
            prev = ordered_by_scale[i - 1]
            curr = ordered_by_scale[i]
            if not curr["direct_tier_obs"]:
                ratio = max(1.05, curr["scale_b"] / max(0.1, prev["scale_b"]))
                if curr["est_energy_kwh"] < prev["est_energy_kwh"]:
                    curr["est_energy_kwh"] = prev["est_energy_kwh"] * min(ratio, 2.5)
                if curr["est_p95_ms"] < prev["est_p95_ms"]:
                    curr["est_p95_ms"] = prev["est_p95_ms"] * min(ratio, 2.5)

        # Step 3: Evaluate constraints and compute normalized carbon-aware objective
        max_energy_g = max(r["est_energy_kwh"] * carbon_intensity_g_per_kwh for r in raw_estimates)
        candidates: list[CandidateModelEvaluation] = []
        for r in raw_estimates:
            model = r["model"]
            tier = r["tier"]
            is_avail = r["available"]
            est_q = r["est_q"]
            est_energy_kwh = r["est_energy_kwh"]
            est_p95_ms = r["est_p95_ms"]
            est_carbon_g = est_energy_kwh * carbon_intensity_g_per_kwh
            q_met = est_q >= quality_floor
            l_met = est_p95_ms <= slo_ms

            skip_reason: str | None = None
            if r["excluded"]:
                skip_reason = "Already attempted for this task"
            elif not is_avail:
                skip_reason = "Model not installed in local Ollama"
            elif not q_met:
                skip_reason = f"Estimated quality {est_q:.2f} below floor {quality_floor:.2f}"
            elif not l_met:
                skip_reason = f"Expected p95 latency {est_p95_ms:.0f}ms exceeds SLO {slo_ms:.0f}ms"

            norm_carbon = est_carbon_g / max(1e-9, max_energy_g)
            norm_latency = est_p95_ms / max(1.0, slo_ms)
            carbon_weight = 1.0 + dual_lambda
            objective = round(
                carbon_weight * norm_carbon + 0.20 * norm_latency - 0.15 * est_q,
                4,
            )

            candidates.append(
                CandidateModelEvaluation(
                    model=model,
                    tier=tier,
                    available=is_avail,
                    estimated_quality=round(est_q, 3),
                    expected_energy_kwh=round(est_energy_kwh, 8),
                    expected_carbon_g=round(est_carbon_g, 6),
                    expected_p95_latency_ms=round(est_p95_ms, 1),
                    quality_constraint_met=q_met,
                    latency_constraint_met=l_met,
                    data_source=r["cost_source"],
                    objective_score=objective if is_avail else None,
                    skip_reason=skip_reason,
                )
            )

        available_candidates = [c for c in candidates if c.available]

        # ── Policy 0: Always Smallest Ablation (no escalation) ──────────────
        if active_policy == RoutingPolicy.SMALLEST_ONLY:
            chosen = available_candidates[0]
            return RoutingDecision(
                selected_model=chosen.model,
                selected_tier=chosen.tier,
                routing_reason=(
                    f"Smallest-only ablation policy selected '{chosen.model}' "
                    f"(tier={chosen.tier}) without quality escalation."
                ),
                expected_quality=chosen.estimated_quality,
                expected_energy_kwh=chosen.expected_energy_kwh,
                expected_carbon_kg=chosen.expected_carbon_g / 1000.0,
                expected_p95_latency_ms=chosen.expected_p95_latency_ms,
                constraints=constraints,
                candidates=candidates,
            )

        # ── Policy 0b: Cascade-from-Small (FrugalGPT-style: always start small, escalate on failure) ──
        if active_policy == RoutingPolicy.CASCADE_SMALL:
            chosen = available_candidates[0]
            return RoutingDecision(
                selected_model=chosen.model,
                selected_tier=chosen.tier,
                routing_reason=(
                    f"Cascade-from-Small baseline started at smallest model '{chosen.model}' "
                    f"(tier={chosen.tier}) and will escalate on quality failure."
                ),
                expected_quality=chosen.estimated_quality,
                expected_energy_kwh=chosen.expected_energy_kwh,
                expected_carbon_kg=chosen.expected_carbon_g / 1000.0,
                expected_p95_latency_ms=chosen.expected_p95_latency_ms,
                constraints=constraints,
                candidates=candidates,
            )

        # ── Policy 1: Always Largest Baseline ───────────────────────────────
        if active_policy == RoutingPolicy.LARGEST_BASELINE:
            chosen = available_candidates[-1]
            return RoutingDecision(
                selected_model=chosen.model,
                selected_tier=chosen.tier,
                routing_reason=(
                    f"Baseline policy selected largest available model '{chosen.model}' "
                    f"(tier={chosen.tier}) without adaptive downgrading."
                ),
                expected_quality=chosen.estimated_quality,
                expected_energy_kwh=chosen.expected_energy_kwh,
                expected_carbon_kg=chosen.expected_carbon_g / 1000.0,
                expected_p95_latency_ms=chosen.expected_p95_latency_ms,
                constraints=constraints,
                candidates=candidates,
            )

        # ── Policy 2: Pure Complexity Rule ──────────────────────────────────
        if active_policy == RoutingPolicy.COMPLEXITY_RULE:
            target_tier = {
                ComplexityLevel.LOW: "small",
                ComplexityLevel.MEDIUM: "medium",
                ComplexityLevel.HIGH: "large",
            }[complexity.level]
            chosen = next((c for c in available_candidates if c.tier == target_tier), None)
            if chosen is None:
                chosen = available_candidates[0] if complexity.level == ComplexityLevel.LOW else available_candidates[-1]
                reason = (
                    f"Complexity-rule policy targeted tier '{target_tier}' for {complexity.level.value} task, "
                    f"but it was unavailable; fell back to '{chosen.model}' ({chosen.tier})."
                )
            else:
                reason = (
                    f"Complexity-rule policy mapped {complexity.level.value.upper()} task "
                    f"(score={complexity.score:.2f}) directly to '{chosen.model}' ({chosen.tier})."
                )
            return RoutingDecision(
                selected_model=chosen.model,
                selected_tier=chosen.tier,
                routing_reason=reason,
                expected_quality=chosen.estimated_quality,
                expected_energy_kwh=chosen.expected_energy_kwh,
                expected_carbon_kg=chosen.expected_carbon_g / 1000.0,
                expected_p95_latency_ms=chosen.expected_p95_latency_ms,
                constraints=constraints,
                candidates=candidates,
            )

        # ── Policy 3: GreenAgent Constrained Adaptive Router ────────────────
        feasible = [
            c
            for c in available_candidates
            if c.quality_constraint_met and c.latency_constraint_met
        ]

        if feasible:
            chosen = min(feasible, key=lambda c: (c.objective_score or 0.0, c.expected_energy_kwh))
            pressure_note = (
                f" (carbon budget pressure λ={dual_lambda:.2f})"
                if dual_lambda > 0.05
                else ""
            )
            reason = (
                f"Selected '{chosen.model}' ({chosen.tier}) as the lowest-carbon feasible model "
                f"for {complexity.level.value.upper()} {category.value} task: "
                f"est. quality {chosen.estimated_quality:.2f} ≥ {quality_floor:.2f}, "
                f"est. p95 latency {chosen.expected_p95_latency_ms:.0f}ms ≤ {slo_ms:.0f}ms, "
                f"est. carbon {chosen.expected_carbon_g:.4f}g CO2eq{pressure_note} "
                f"[source={chosen.data_source}]."
            )
        else:
            q_only = [c for c in available_candidates if c.quality_constraint_met]
            if q_only:
                chosen = min(q_only, key=lambda c: c.expected_p95_latency_ms)
                reason = (
                    f"No model met both quality ({quality_floor:.2f}) and p95 latency ({slo_ms:.0f}ms) constraints. "
                    f"Selected '{chosen.model}' ({chosen.tier}) prioritizing quality floor with lowest expected latency "
                    f"({chosen.expected_p95_latency_ms:.0f}ms)."
                )
            else:
                chosen = max(available_candidates, key=lambda c: c.estimated_quality)
                reason = (
                    f"No model's estimated quality met floor {quality_floor:.2f}; "
                    f"selected highest-capability available model '{chosen.model}' ({chosen.tier}, "
                    f"est. quality {chosen.estimated_quality:.2f})."
                )

        return RoutingDecision(
            selected_model=chosen.model,
            selected_tier=chosen.tier,
            routing_reason=reason,
            expected_quality=chosen.estimated_quality,
            expected_energy_kwh=chosen.expected_energy_kwh,
            expected_carbon_kg=chosen.expected_carbon_g / 1000.0,
            expected_p95_latency_ms=chosen.expected_p95_latency_ms,
            constraints=constraints,
            candidates=candidates,
        )
