"""Controlled multi-policy benchmark runner and research-paper export generator.

Produces reproducible, paired comparisons across routing policies on identical
prompt suites, storing every individual task execution in SQLite with hardware
and CodeCarbon metadata. Generates:
  - Per-policy aggregate statistics (mean, std, median, p95, savings %, speedup)
  - Complexity-tier stratified breakdowns (LOW / MEDIUM / HIGH)
  - Energy vs. Quality Pareto-frontier points
  - Auto-generated plain-English findings (strictly grounded in measured rows)
  - Paper-ready LaTeX (`booktabs`), Markdown, and CSV exports
"""

from __future__ import annotations

import csv
import io
import logging
import math
import platform
import statistics
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import psutil
from sqlalchemy import desc, select
from sqlalchemy.orm import selectinload

from app.db.models import ExperimentItemRecord, ExperimentRecord, TaskRecord
from app.schemas import (
    BenchmarkPromptItem,
    BenchmarkSuiteInfo,
    ComplexityLevel,
    ExperimentCreateRequest,
    ExperimentDetailResponse,
    ExperimentRowResult,
    ExperimentSummaryItem,
    ParetoPoint,
    PolicyAggregateSummary,
    QualityRequirement,
    QualityStatus,
    RoutingPolicy,
    TaskCategory,
    TaskCreateRequest,
    TaskStatus,
    TierPolicyMetric,
)
from app.services.orchestrator import GreenAgentOrchestrator

logger = logging.getLogger(__name__)

POLICY_LABELS: dict[str, str] = {
    RoutingPolicy.GREEN_ADAPTIVE.value: "GreenAgent Adaptive",
    RoutingPolicy.COMPLEXITY_RULE.value: "Complexity Rule (L/M/H)",
    RoutingPolicy.CASCADE_SMALL.value: "Cascade-from-Small",
    RoutingPolicy.SMALLEST_ONLY.value: "Smallest-Only (Ablation)",
    RoutingPolicy.LARGEST_BASELINE.value: "Always-Largest (Ref.)",
}

# Balanced, reproducible prompt suites across LOW / MEDIUM / HIGH tasks
_FULL_9_PROMPTS: list[BenchmarkPromptItem] = [
    # LOW (3)
    BenchmarkPromptItem(
        prompt_id="low_qa_1",
        prompt="What is the capital of Japan and what currency is used there?",
        category=TaskCategory.QA,
        expected_tier=ComplexityLevel.LOW,
        quality_requirement=QualityRequirement.STANDARD,
        expected_substrings=["tokyo", "yen"],
    ),
    BenchmarkPromptItem(
        prompt_id="low_sum_1",
        prompt=(
            "Summarize in two sentences: Solar photovoltaic panels convert sunlight directly into "
            "direct current electricity using semiconductor cells, and inverters convert that DC power "
            "into alternating current suitable for homes and power grids."
        ),
        category=TaskCategory.SUMMARIZATION,
        expected_tier=ComplexityLevel.LOW,
        quality_requirement=QualityRequirement.STANDARD,
        expected_substrings=["solar", "inverter"],
    ),
    BenchmarkPromptItem(
        prompt_id="low_qa_2",
        prompt="Define latency and throughput in computer systems in two concise sentences.",
        category=TaskCategory.QA,
        expected_tier=ComplexityLevel.LOW,
        quality_requirement=QualityRequirement.STANDARD,
        expected_substrings=["latency", "throughput"],
    ),
    # MEDIUM (3)
    BenchmarkPromptItem(
        prompt_id="med_code_1",
        prompt=(
            "Write a Python function to check whether a string is a valid palindrome ignoring punctuation "
            "and case, explain its time and space complexity, and provide two example assertions."
        ),
        category=TaskCategory.CODING,
        expected_tier=ComplexityLevel.MEDIUM,
        quality_requirement=QualityRequirement.STANDARD,
        expected_substrings=["def ", "assert", "o(n)"],
    ),
    BenchmarkPromptItem(
        prompt_id="med_math_1",
        prompt=(
            "A server draws 120 W while running continuously for 4 hours. Calculate the total energy "
            "consumed in kWh and the resulting CO2 emissions in grams assuming a grid carbon intensity "
            "of 670 gCO2/kWh. Show each step clearly."
        ),
        category=TaskCategory.MATH,
        expected_tier=ComplexityLevel.MEDIUM,
        quality_requirement=QualityRequirement.STANDARD,
        expected_substrings=["0.48", "321.6"],
    ),
    BenchmarkPromptItem(
        prompt_id="med_code_2",
        prompt=(
            "Write a Python FastAPI endpoint using Pydantic that accepts a JSON list of floats and "
            "returns their mean and median, handling empty lists with an HTTP 400 error."
        ),
        category=TaskCategory.CODING,
        expected_tier=ComplexityLevel.MEDIUM,
        quality_requirement=QualityRequirement.STANDARD,
        expected_substrings=["def ", "400", "mean", "median"],
    ),
    # HIGH (3)
    BenchmarkPromptItem(
        prompt_id="high_analysis_1",
        prompt=(
            "Compare SQLite and PostgreSQL for a local-first AI agent orchestration platform:\n"
            "1. First, analyze concurrency, write durability, and failure modes step-by-step.\n"
            "2. Second, evaluate memory footprint and CPU energy trade-offs on a laptop.\n"
            "3. Third, explain concrete migration criteria and architecture implications when scaling to multiple users."
        ),
        category=TaskCategory.ANALYSIS,
        expected_tier=ComplexityLevel.HIGH,
        quality_requirement=QualityRequirement.HIGH,
        expected_substrings=["sqlite", "postgresql", "concurrency"],
    ),
    BenchmarkPromptItem(
        prompt_id="high_reason_1",
        prompt=(
            "Analyze the trade-offs of carbon-aware LLM routing across small, medium, and large local models:\n"
            "1. Explain why escalating a failed small-model attempt can sometimes consume more energy than routing directly to a medium model.\n"
            "2. Derive a simple expected-energy equation E[energy] = E_s + p_fail * E_l and solve for the break-even failure probability p_fail.\n"
            "3. Discuss edge cases under strict p95 latency SLOs and grid carbon-intensity fluctuations."
        ),
        category=TaskCategory.REASONING,
        expected_tier=ComplexityLevel.HIGH,
        quality_requirement=QualityRequirement.HIGH,
        expected_substrings=["p_fail", "latency"],
    ),
    BenchmarkPromptItem(
        prompt_id="high_code_1",
        prompt=(
            "Design and implement a thread-safe Python token-bucket rate limiter class:\n"
            "1. Provide complete Python code with type hints and clear docstrings.\n"
            "2. Explain edge cases including clock skew, burst capacity, and concurrent refill.\n"
            "3. Compare token-bucket versus sliding-window log algorithms in terms of memory complexity and latency variance."
        ),
        category=TaskCategory.CODING,
        expected_tier=ComplexityLevel.HIGH,
        quality_requirement=QualityRequirement.HIGH,
        expected_substrings=["class ", "lock", "sliding"],
    ),
]

BENCHMARK_SUITES: dict[str, BenchmarkSuiteInfo] = {
    "quick_3": BenchmarkSuiteInfo(
        suite_id="quick_3",
        name="Quick Suite (3 prompts)",
        description="1 LOW (QA), 1 MEDIUM (coding), 1 HIGH (analysis) — fast CPU smoke comparison (~2–4 min for all policies).",
        prompt_count=3,
        prompts=[_FULL_9_PROMPTS[0], _FULL_9_PROMPTS[3], _FULL_9_PROMPTS[6]],
    ),
    "balanced_6": BenchmarkSuiteInfo(
        suite_id="balanced_6",
        name="Balanced Suite (6 prompts)",
        description="2 LOW, 2 MEDIUM, 2 HIGH across QA, summarization, coding, math, analysis, and reasoning (~5–9 min).",
        prompt_count=6,
        prompts=[
            _FULL_9_PROMPTS[0],
            _FULL_9_PROMPTS[1],
            _FULL_9_PROMPTS[3],
            _FULL_9_PROMPTS[4],
            _FULL_9_PROMPTS[6],
            _FULL_9_PROMPTS[7],
        ],
    ),
    "full_9": BenchmarkSuiteInfo(
        suite_id="full_9",
        name="Paper Suite (9 prompts)",
        description="3 LOW, 3 MEDIUM, 3 HIGH balanced across domains — recommended for statistical tables and Pareto plots.",
        prompt_count=9,
        prompts=_FULL_9_PROMPTS,
    ),
}


def list_benchmark_suites() -> list[BenchmarkSuiteInfo]:
    return list(BENCHMARK_SUITES.values())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    sorted_vals = sorted(values)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 3)
    return round(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f), 3)


def _mean_or_none(values: list[float], ndigits: int = 3) -> float | None:
    return round(statistics.fmean(values), ndigits) if values else None


def _std_or_none(values: list[float], ndigits: int = 3) -> float | None:
    return round(statistics.stdev(values), ndigits) if len(values) >= 2 else None


def _collect_environment(orchestrator: GreenAgentOrchestrator) -> dict[str, Any]:
    cc_avail, cc_mode, intensity, intensity_src = orchestrator.energy.probe_capabilities()
    return {
        "os": f"{platform.system()} {platform.release()}",
        "python_version": platform.python_version(),
        "cpu_processor": platform.processor() or "unknown",
        "cpu_cores_logical": psutil.cpu_count(logical=True),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
        "configured_tiers": {t: n for t, n in orchestrator.settings.tier_models},
        "codecarbon_available": cc_avail,
        "codecarbon_mode": cc_mode,
        "carbon_intensity_g_per_kwh": intensity,
        "carbon_intensity_source": intensity_src,
        "captured_at": _utcnow().isoformat(),
    }


def _latex_escape(text: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "_": r"\_",
        "%": r"\%",
        "&": r"\&",
        "#": r"\#",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text


def _build_latex_table(
    name: str,
    summaries: list[PolicyAggregateSummary],
    env: dict[str, Any],
    prompt_count: int,
) -> str:
    tier_cfg = env.get("configured_tiers") or {}
    large_name = tier_cfg.get("large", "largest model")
    meter = env.get("codecarbon_mode", "CodeCarbon")
    intensity = env.get("carbon_intensity_g_per_kwh", "N/A")

    # Identify best values for bolding
    valid_e = [s.energy_per_accepted_uwh for s in summaries if s.energy_per_accepted_uwh is not None]
    min_e = min(valid_e) if valid_e else None
    valid_qee = [s.quality_energy_efficiency for s in summaries if s.quality_energy_efficiency is not None]
    max_qee = max(valid_qee) if valid_qee else None
    valid_fp = [s.first_pass_acceptance_pct for s in summaries if s.first_pass_acceptance_pct is not None]
    max_fp = max(valid_fp) if valid_fp else None

    ref_policy = next((s.reference_policy for s in summaries if s.reference_policy), None)
    ref_label = POLICY_LABELS.get(ref_policy, ref_policy) if ref_policy else "Reference"

    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\begin{tabular}{lrrrrrrr}",
        r"\toprule",
        r"\textbf{Policy} & \textbf{E/Acc. ($\mu$Wh)} & \textbf{CO$_2$/Acc. (mg)} & \textbf{QEE (Q/mWh)} & \textbf{1st-Pass (\%)} & \textbf{Wasted E (\%)} & \textbf{Latency (s)} & \textbf{Saved (\%)} \\",
        r"\midrule",
    ]
    for s in summaries:
        e_str = f"{s.energy_per_accepted_uwh:.1f}" if s.energy_per_accepted_uwh is not None else "--"
        if min_e is not None and s.energy_per_accepted_uwh == min_e:
            e_str = rf"\textbf{{{e_str}}}"
        c_str = f"{s.carbon_per_accepted_mg:.2f}" if s.carbon_per_accepted_mg is not None else "--"
        qee_str = f"{s.quality_energy_efficiency:.2f}" if s.quality_energy_efficiency is not None else "--"
        if max_qee is not None and s.quality_energy_efficiency == max_qee:
            qee_str = rf"\textbf{{{qee_str}}}"
        fp_str = f"{s.first_pass_acceptance_pct:.0f}\\%" if s.first_pass_acceptance_pct is not None else "--"
        if max_fp is not None and s.first_pass_acceptance_pct == max_fp:
            fp_str = rf"\textbf{{{fp_str}}}"
        waste_str = f"{s.wasted_escalation_energy_pct:.1f}\\%" if s.wasted_escalation_energy_pct is not None else "0.0\\%"
        l_str = f"{s.mean_latency_s:.1f}" if s.mean_latency_s is not None else "--"
        sav_str = (
            f"{s.energy_saved_vs_largest_pct:+.1f}\\%"
            if s.energy_saved_vs_largest_pct is not None
            else ("Ref." if ref_policy and s.policy.value == ref_policy else "--")
        )
        lines.append(
            f"{_latex_escape(s.label)} & {e_str} & {c_str} & {qee_str} & {fp_str} & {waste_str} & {l_str} & {sav_str} \\\\"
        )

    caption = (
        f"Efficiency and routing comparison for experiment ``{_latex_escape(name)}'' across $n={prompt_count}$ identical prompts "
        f"(savings reference: {_latex_escape(str(ref_label))}). "
        "E/Acc. and CO$_2$/Acc. measure total energy/carbon per accepted task; "
        "QEE (Quality-Adjusted Energy Efficiency) is mean quality divided by mean energy in mWh (higher is better); "
        "1st-Pass is the share of tasks accepted without escalation; Wasted E is the share of energy spent on rejected attempts. "
        f"Measured via {_latex_escape(str(meter))} (whole-machine scope, serialized) at {_latex_escape(str(intensity))} gCO$_2$eq/kWh."
    )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            rf"\caption{{{caption}}}",
            r"\label{tab:greenagent_comparison}",
            r"\end{table*}",
        ]
    )
    return "\n".join(lines)


def _build_markdown_table(summaries: list[PolicyAggregateSummary]) -> str:
    ref_policy = next((s.reference_policy for s in summaries if s.reference_policy), None)
    header = (
        "| Policy | E/Accepted (µWh) | CO₂/Accepted (mg) | QEE (Q/mWh) | 1st-Pass Accept | Wasted Esc. Energy | Mean Latency (s) | Saved vs Ref. |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|"
    )
    rows = []
    for s in summaries:
        e_str = f"{s.energy_per_accepted_uwh:.1f}" if s.energy_per_accepted_uwh is not None else "—"
        c_str = f"{s.carbon_per_accepted_mg:.2f}" if s.carbon_per_accepted_mg is not None else "—"
        qee_str = f"{s.quality_energy_efficiency:.2f}" if s.quality_energy_efficiency is not None else "—"
        fp_str = f"{s.first_pass_acceptance_pct:.0f}%" if s.first_pass_acceptance_pct is not None else "—"
        w_str = f"{s.wasted_escalation_energy_pct:.1f}%" if s.wasted_escalation_energy_pct is not None else "0.0%"
        l_str = f"{s.mean_latency_s:.2f}" if s.mean_latency_s is not None else "—"
        sav_str = (
            f"{s.energy_saved_vs_largest_pct:+.1f}%"
            if s.energy_saved_vs_largest_pct is not None
            else ("Ref." if ref_policy and s.policy.value == ref_policy else "—")
        )
        rows.append(f"| {s.label} | {e_str} | {c_str} | {qee_str} | {fp_str} | {w_str} | {l_str} | {sav_str} |")
    return header + "\n" + "\n".join(rows)


def _build_research_findings(
    summaries: list[PolicyAggregateSummary],
    env: dict[str, Any],
    prompt_count: int,
) -> list[str]:
    findings: list[str] = []
    by_policy = {s.policy.value: s for s in summaries}
    ga = by_policy.get(RoutingPolicy.GREEN_ADAPTIVE.value)
    cr = by_policy.get(RoutingPolicy.COMPLEXITY_RULE.value)
    lg = by_policy.get(RoutingPolicy.LARGEST_BASELINE.value)
    sm = by_policy.get(RoutingPolicy.SMALLEST_ONLY.value)

    # Warn loudly if any policy had failed/timed-out runs (prevent hidden survivorship bias)
    failed_policies = [s for s in summaries if s.runs_failed > 0]
    if failed_policies:
        detail = ", ".join(f"{s.label} ({s.runs_failed} failed)" for s in failed_policies)
        findings.append(
            f"⚠ Incomplete run warning: {detail}. All savings/speedup percentages below are strictly "
            "computed over paired prompt_ids completed by BOTH the policy and Always-Largest Baseline "
            "to prevent survivorship bias."
        )

    # Identify comparison reference cleanly (prefer largest_baseline if run, else complexity_rule)
    ref_pol = by_policy.get(RoutingPolicy.LARGEST_BASELINE.value) or by_policy.get(RoutingPolicy.COMPLEXITY_RULE.value)
    ref_name = ref_pol.label if ref_pol else "reference"

    if ga and ref_pol and ga.policy != ref_pol.policy and ga.runs_completed > 0 and ref_pol.runs_completed > 0:
        paired_n = ga.paired_runs_vs_largest
        parts = [f"Across {paired_n} paired prompt(s) vs {ref_name}"]
        if ga.energy_saved_vs_largest_pct is not None:
            verb = "reduced" if ga.energy_saved_vs_largest_pct >= 0 else "increased"
            parts.append(f"GreenAgent Adaptive {verb} paired energy by {abs(ga.energy_saved_vs_largest_pct):.1f}%")
        if ga.speedup_vs_largest_x is not None:
            parts.append(f"with a {ga.speedup_vs_largest_x:.2f}× speedup")
        if ga.energy_per_accepted_uwh is not None:
            parts.append(
                f"(Energy/Accepted: {ga.energy_per_accepted_uwh:.1f} µWh, "
                f"QEE: {(ga.quality_energy_efficiency or 0):.2f} Q/mWh, "
                f"1st-pass accept: {(ga.first_pass_acceptance_pct or 0):.0f}%)."
            )
        findings.append(", ".join(parts))

    cas = by_policy.get(RoutingPolicy.CASCADE_SMALL.value)
    if cas and ga and cas.runs_completed > 0 and ga.runs_completed > 0:
        findings.append(
            f"Adaptive routing vs Cascade-from-Small: GreenAgent wasted "
            f"{(ga.wasted_escalation_energy_pct or 0):.1f}% energy on escalations "
            f"vs {(cas.wasted_escalation_energy_pct or 0):.1f}% for Cascade-from-Small "
            f"(1st-pass accept: {(ga.first_pass_acceptance_pct or 0):.0f}% vs {(cas.first_pass_acceptance_pct or 0):.0f}%)."
        )

    if cr and ga and ref_pol and ref_pol.policy != cr.policy and cr.runs_completed > 0 and ga.runs_completed > 0:
        if ga.energy_per_accepted_uwh is not None and cr.energy_per_accepted_uwh is not None:
            diff = cr.energy_per_accepted_uwh - ga.energy_per_accepted_uwh
            cmp_word = "less" if diff >= 0 else "more"
            findings.append(
                f"Adaptive vs Complexity Rule: GreenAgent used {abs(diff):.1f} µWh/accepted task {cmp_word} "
                f"({ga.energy_per_accepted_uwh:.1f} vs {cr.energy_per_accepted_uwh:.1f} µWh/ok)."
            )

    if not findings:
        findings.append(
            "Run both an adaptive policy and the Always-Largest Baseline to generate grounded comparative findings."
        )

    meter = env.get("codecarbon_mode", "CodeCarbon")
    findings.append(
        f"Measurement caveat: energy values come from {meter} at whole-machine scope "
        f"(serialized requests) and quality scores reflect lightweight heuristics rather than human-graded semantics."
    )
    return findings


def _build_methodology_paragraph(env: dict[str, Any], name: str, prompt_count: int, policies: list[str]) -> str:
    tiers = env.get("configured_tiers") or {}
    return (
        f"Experimental Setup ({name}): All experiments were executed locally on a CPU-only machine "
        f"({env.get('os', 'unknown')}, {env.get('cpu_cores_logical', '?')} logical cores, "
        f"{env.get('ram_total_gb', '?')} GB RAM) running Python {env.get('python_version', '?')} and Ollama "
        f"with three configurable model tiers: small ({tiers.get('small', '?')}), medium ({tiers.get('medium', '?')}), "
        f"and large ({tiers.get('large', '?')}). Each of the {prompt_count} benchmark prompts was evaluated sequentially "
        f"across {len(policies)} policies ({', '.join(policies)}). To avoid overlapping counter attribution, "
        f"inference measurements were serialized behind a lock using {env.get('codecarbon_mode', 'CodeCarbon')} "
        f"(whole-machine scope, offline grid intensity {env.get('carbon_intensity_g_per_kwh', '?')} gCO₂eq/kWh "
        f"from {env.get('carbon_intensity_source', 'configured source')}). Quality evaluation used GreenAgent's "
        "explainable heuristic gate (completeness, truncation, repetition, Python AST syntax when applicable, "
        "structural markers, and refusal detection), which serves as a low-overhead runtime proxy rather than "
        "a guarantee of semantic correctness."
    )


class BenchmarkService:
    """Manages controlled multi-policy benchmark experiments backed by SQLite."""

    def __init__(self, orchestrator: GreenAgentOrchestrator) -> None:
        self.orchestrator = orchestrator

    def create_experiment(self, req: ExperimentCreateRequest) -> ExperimentRecord:
        if req.suite_id == "custom":
            if not req.custom_prompts:
                raise ValueError("custom_prompts must be non-empty when suite_id='custom'.")
            prompts = req.custom_prompts
        else:
            suite = BENCHMARK_SUITES.get(req.suite_id)
            if suite is None:
                raise ValueError(
                    f"Unknown benchmark suite '{req.suite_id}'. Available: {list(BENCHMARK_SUITES.keys())} or 'custom'."
                )
            prompts = suite.prompts

        # Preserve order and deduplicate policies
        policies = list(dict.fromkeys(p.value for p in req.policies))
        total_runs = len(prompts) * len(policies)
        exp_id = str(uuid.uuid4())
        env = _collect_environment(self.orchestrator)

        record = ExperimentRecord(
            experiment_id=exp_id,
            name=req.name.strip(),
            suite_id=req.suite_id,
            status="queued",
            status_detail=f"Queued {total_runs} controlled run(s) across {len(policies)} policies.",
            policies_json=policies,
            prompts_json=[p.model_dump(mode="json") for p in prompts],
            environment_json=env,
            total_runs=total_runs,
            completed_runs=0,
            failed_runs=0,
        )
        with self.orchestrator.db_manager.session() as db:
            db.add(record)
            db.commit()
            db.refresh(record)
        logger.info("Created benchmark experiment %s (%s): %d runs", exp_id, req.name, total_runs)
        return record

    async def execute_experiment(
        self,
        experiment_id: str,
        quality_override: QualityRequirement | None = None,
        max_escalations: int = 2,
    ) -> ExperimentRecord:
        with self.orchestrator.db_manager.session() as db:
            exp = db.get(ExperimentRecord, experiment_id)
            if exp is None:
                raise KeyError(f"Experiment '{experiment_id}' not found.")
            prompts = [BenchmarkPromptItem.model_validate(p) for p in exp.prompts_json]
            policies = [RoutingPolicy(p) for p in exp.policies_json]
            exp.status = "running"
            exp.status_detail = "Starting controlled multi-policy evaluation..."
            db.commit()

        completed = 0
        failed = 0
        run_idx = 0

        # Group by policy so models stay warm in RAM on CPU laptops and avoid swap thrashing.
        for policy in policies:
            for prompt_item in prompts:
                run_idx += 1
                with self.orchestrator.db_manager.session() as db:
                    exp = db.get(ExperimentRecord, experiment_id)
                    if exp is not None:
                        exp.status_detail = (
                            f"Run {run_idx}/{len(prompts) * len(policies)}: "
                            f"{policy.value} × {prompt_item.prompt_id}"
                        )
                        db.commit()

                try:
                    task_req = TaskCreateRequest(
                        prompt=prompt_item.prompt,
                        category=prompt_item.category,
                        quality_requirement=quality_override or prompt_item.quality_requirement,
                        routing_policy=policy,
                        run_baseline=False,
                        async_mode=False,
                        max_escalations=0 if policy in {RoutingPolicy.SMALLEST_ONLY, RoutingPolicy.LARGEST_BASELINE} else max_escalations,
                    )
                    task_rec = self.orchestrator.create_task_record(task_req)
                    with self.orchestrator.db_manager.session() as db:
                        db.add(
                            ExperimentItemRecord(
                                experiment_id=experiment_id,
                                prompt_id=prompt_item.prompt_id,
                                expected_tier=prompt_item.expected_tier.value if prompt_item.expected_tier else None,
                                policy=policy.value,
                                task_id=task_rec.task_id,
                            )
                        )
                        db.commit()

                    done_task = await self.orchestrator.execute_task(
                        task_rec.task_id,
                        run_baseline=False,
                        expected_substrings=prompt_item.expected_substrings or None,
                    )
                    if done_task.status == TaskStatus.COMPLETED.value:
                        completed += 1
                    else:
                        failed += 1
                except Exception as exc:
                    logger.exception(
                        "Experiment %s run %s × %s crashed: %s",
                        experiment_id,
                        prompt_item.prompt_id,
                        policy.value,
                        exc,
                    )
                    failed += 1

                with self.orchestrator.db_manager.session() as db:
                    exp = db.get(ExperimentRecord, experiment_id)
                    if exp is not None:
                        exp.completed_runs = completed
                        exp.failed_runs = failed
                        db.commit()

        with self.orchestrator.db_manager.session() as db:
            exp = db.get(ExperimentRecord, experiment_id)
            if exp is None:
                raise KeyError(experiment_id)
            exp.status = "completed" if completed > 0 else "failed"
            exp.status_detail = f"Finished {completed} completed, {failed} failed out of {len(prompts) * len(policies)} runs."
            exp.completed_at = _utcnow()
            db.commit()
            db.refresh(exp)
            return exp

    def list_experiments(self, limit: int = 25) -> list[ExperimentSummaryItem]:
        with self.orchestrator.db_manager.session() as db:
            rows = db.scalars(
                select(ExperimentRecord)
                .order_by(desc(ExperimentRecord.created_at))
                .limit(limit)
            ).all()
            return [
                ExperimentSummaryItem(
                    experiment_id=r.experiment_id,
                    name=r.name,
                    suite_id=r.suite_id,
                    status=r.status,
                    policies=list(r.policies_json or []),
                    total_runs=r.total_runs,
                    completed_runs=r.completed_runs,
                    failed_runs=r.failed_runs,
                    created_at=r.created_at,
                    completed_at=r.completed_at,
                )
                for r in rows
            ]

    def get_experiment_detail(self, experiment_id: str) -> ExperimentDetailResponse | None:
        with self.orchestrator.db_manager.session() as db:
            exp = db.scalars(
                select(ExperimentRecord)
                .where(ExperimentRecord.experiment_id == experiment_id)
                .options(
                    selectinload(ExperimentRecord.items)
                    .selectinload(ExperimentItemRecord.task)
                    .selectinload(TaskRecord.attempts)
                )
            ).first()
            if exp is None:
                return None

            prompt_lookup = {
                p.get("prompt_id"): p for p in (exp.prompts_json or [])
            }
            rows: list[ExperimentRowResult] = []
            by_policy: dict[str, list[TaskRecord]] = defaultdict(list)
            by_policy_prompt: dict[tuple[str, str], TaskRecord] = {}
            by_tier_policy: dict[tuple[str, str], list[TaskRecord]] = defaultdict(list)
            pareto_points: list[ParetoPoint] = []

            for item in exp.items:
                task = item.task
                if task is None:
                    continue
                prompt_meta = prompt_lookup.get(item.prompt_id, {})
                preview = task.prompt if len(task.prompt) <= 95 else task.prompt[:92] + "..."
                energy_uwh = (task.energy_kwh * 1_000_000.0) if task.energy_kwh is not None else None
                carbon_mg = (task.carbon_kg * 1_000_000.0) if task.carbon_kg is not None else None

                rows.append(
                    ExperimentRowResult(
                        prompt_id=item.prompt_id,
                        prompt_preview=preview,
                        category=task.category,
                        expected_tier=item.expected_tier or prompt_meta.get("expected_tier"),
                        detected_complexity=task.complexity_level,
                        policy=item.policy,
                        task_id=task.task_id,
                        status=task.status,
                        initial_model=task.initial_model,
                        final_model=task.final_model,
                        escalated=task.escalated,
                        escalation_count=task.escalation_count,
                        latency_ms=round(task.total_latency_ms, 2),
                        energy_kwh=task.energy_kwh,
                        energy_uwh=round(energy_uwh, 3) if energy_uwh is not None else None,
                        carbon_mg=round(carbon_mg, 4) if carbon_mg is not None else None,
                        input_tokens=task.total_input_tokens,
                        output_tokens=task.total_output_tokens,
                        quality_score=task.quality_score,
                        quality_status=task.quality_status,
                        measurement_type=task.measurement_type,
                        measurement_method=task.measurement_method,
                    )
                )

                by_policy[item.policy].append(task)
                if task.status == TaskStatus.COMPLETED.value:
                    by_policy_prompt[(item.policy, item.prompt_id)] = task
                tier_key = item.expected_tier or task.complexity_level or "unknown"
                if task.status == TaskStatus.COMPLETED.value:
                    by_tier_policy[(tier_key, item.policy)].append(task)
                    if energy_uwh is not None and task.quality_score is not None:
                        pareto_points.append(
                            ParetoPoint(
                                task_id=task.task_id,
                                prompt_id=item.prompt_id,
                                policy=item.policy,
                                policy_label=POLICY_LABELS.get(item.policy, item.policy),
                                complexity_tier=tier_key,
                                energy_uwh=round(energy_uwh, 3),
                                carbon_mg=round(carbon_mg or 0.0, 4),
                                latency_s=round(task.total_latency_ms / 1000.0, 3),
                                quality_score=round(task.quality_score, 3),
                                accepted=task.quality_status == QualityStatus.ACCEPTED.value,
                                final_model=task.final_model or "none",
                                escalated=task.escalated,
                            )
                        )

            # Strictly paired apples-to-apples comparisons against reference policy:
            # prefer `largest_baseline` if included & completed; else `complexity_rule`.
            ordered_policies = list(exp.policies_json or [])
            lg_key = RoutingPolicy.LARGEST_BASELINE.value
            cr_key = RoutingPolicy.COMPLEXITY_RULE.value
            if any(pol == lg_key for (pol, _pid) in by_policy_prompt.keys()):
                ref_key = lg_key
            elif any(pol == cr_key for (pol, _pid) in by_policy_prompt.keys()):
                ref_key = cr_key
            else:
                ref_key = None

            ref_prompt_ids = (
                {pid for (pol, pid) in by_policy_prompt.keys() if pol == ref_key}
                if ref_key
                else set()
            )

            summaries: list[PolicyAggregateSummary] = []
            for p_str in ordered_policies:
                all_p = by_policy.get(p_str, [])
                done_p = [t for t in all_p if t.status == TaskStatus.COMPLETED.value]
                fail_p = [t for t in all_p if t.status == TaskStatus.FAILED.value]
                energies_uwh = [(t.energy_kwh or 0.0) * 1_000_000.0 for t in done_p if t.energy_kwh is not None]
                carbons_mg = [(t.carbon_kg or 0.0) * 1_000_000.0 for t in done_p if t.carbon_kg is not None]
                lats_s = [t.total_latency_ms / 1000.0 for t in done_p if t.total_latency_ms > 0]
                quals = [t.quality_score for t in done_p if t.quality_score is not None]
                out_toks = [float(t.total_output_tokens) for t in done_p if t.total_output_tokens is not None]

                mean_e = _mean_or_none(energies_uwh, 3)
                mean_c = _mean_or_none(carbons_mg, 4)
                mean_l = _mean_or_none(lats_s, 3)
                mean_q = _mean_or_none(quals, 4)

                # Paper-grade routing & sustainability efficiency metrics
                accepted_tasks = [t for t in done_p if t.quality_status == QualityStatus.ACCEPTED.value]
                accepted_count = len(accepted_tasks)
                first_pass_count = sum(1 for t in accepted_tasks if not t.escalated)
                first_pass_pct = round((first_pass_count / len(done_p)) * 100.0, 2) if done_p else None

                total_e_uwh = sum(energies_uwh)
                total_c_mg = sum(carbons_mg)
                e_per_acc = round(total_e_uwh / accepted_count, 2) if accepted_count > 0 and total_e_uwh > 0 else None
                c_per_acc = round(total_c_mg / accepted_count, 3) if accepted_count > 0 and total_c_mg > 0 else None

                # Quality-Adjusted Energy Efficiency (QEE = mean_quality / mean_energy_mWh; higher is better)
                mean_e_mwh = (mean_e / 1000.0) if (mean_e is not None and mean_e > 0) else None
                qee = round(mean_q / mean_e_mwh, 3) if (mean_q is not None and mean_e_mwh and mean_e_mwh > 0) else None

                # Wasted escalation energy: energy spent on rejected intermediate attempts
                wasted_uwh = 0.0
                for t in done_p:
                    adaptive_atts = [a for a in (t.attempts or []) if not a.is_baseline]
                    for a in adaptive_atts:
                        if a.escalated_after and a.energy_kwh is not None:
                            wasted_uwh += a.energy_kwh * 1_000_000.0
                wasted_pct = round((wasted_uwh / total_e_uwh) * 100.0, 2) if total_e_uwh > 0 else 0.0

                # Compute deltas strictly over shared completed prompt_ids vs reference
                shared_pids = sorted(
                    pid
                    for (pol, pid) in by_policy_prompt.keys()
                    if pol == p_str and ref_key and pid in ref_prompt_ids
                )
                paired_n = len(shared_pids)
                sav_e = None
                sav_c = None
                speedup = None
                q_delta = None

                if ref_key and p_str != ref_key and paired_n > 0:
                    p_shared = [by_policy_prompt[(p_str, pid)] for pid in shared_pids]
                    l_shared = [by_policy_prompt[(ref_key, pid)] for pid in shared_pids]

                    p_e_vals = [(t.energy_kwh or 0.0) * 1_000_000.0 for t in p_shared if t.energy_kwh is not None]
                    l_e_vals = [(t.energy_kwh or 0.0) * 1_000_000.0 for t in l_shared if t.energy_kwh is not None]
                    if len(p_e_vals) == len(l_e_vals) and l_e_vals and sum(l_e_vals) > 0:
                        sav_e = round(((sum(l_e_vals) - sum(p_e_vals)) / sum(l_e_vals)) * 100.0, 2)

                    p_c_vals = [(t.carbon_kg or 0.0) * 1_000_000.0 for t in p_shared if t.carbon_kg is not None]
                    l_c_vals = [(t.carbon_kg or 0.0) * 1_000_000.0 for t in l_shared if t.carbon_kg is not None]
                    if len(p_c_vals) == len(l_c_vals) and l_c_vals and sum(l_c_vals) > 0:
                        sav_c = round(((sum(l_c_vals) - sum(p_c_vals)) / sum(l_c_vals)) * 100.0, 2)

                    p_l_sum = sum(t.total_latency_ms for t in p_shared)
                    l_l_sum = sum(t.total_latency_ms for t in l_shared)
                    if p_l_sum > 0 and l_l_sum > 0:
                        speedup = round(l_l_sum / p_l_sum, 2)

                    p_q_vals = [t.quality_score for t in p_shared if t.quality_score is not None]
                    l_q_vals = [t.quality_score for t in l_shared if t.quality_score is not None]
                    if p_q_vals and l_q_vals:
                        q_delta = round(statistics.fmean(p_q_vals) - statistics.fmean(l_q_vals), 4)

                accept_pct = round((accepted_count / len(done_p)) * 100.0, 2) if done_p else None
                esc_pct = (
                    round((sum(1 for t in done_p if t.escalated) / len(done_p)) * 100.0, 2)
                    if done_p
                    else None
                )

                summaries.append(
                    PolicyAggregateSummary(
                        policy=RoutingPolicy(p_str),
                        label=POLICY_LABELS.get(p_str, p_str),
                        runs_completed=len(done_p),
                        runs_failed=len(fail_p),
                        total_energy_kwh=round(sum(t.energy_kwh or 0.0 for t in done_p), 10),
                        mean_energy_uwh=mean_e,
                        std_energy_uwh=_std_or_none(energies_uwh, 3),
                        total_carbon_mg=round(total_c_mg, 4),
                        mean_carbon_mg=mean_c,
                        mean_latency_s=mean_l,
                        median_latency_s=round(statistics.median(lats_s), 3) if lats_s else None,
                        p95_latency_s=_percentile(lats_s, 95.0),
                        mean_quality_score=mean_q,
                        std_quality_score=_std_or_none(quals, 4),
                        acceptance_rate_pct=accept_pct,
                        escalation_rate_pct=esc_pct,
                        mean_output_tokens=_mean_or_none(out_toks, 1),
                        first_pass_acceptance_pct=first_pass_pct,
                        energy_per_accepted_uwh=e_per_acc,
                        carbon_per_accepted_mg=c_per_acc,
                        quality_energy_efficiency=qee,
                        wasted_escalation_energy_pct=wasted_pct,
                        reference_policy=ref_key,
                        paired_runs_vs_largest=paired_n,
                        energy_saved_vs_largest_pct=sav_e,
                        carbon_saved_vs_largest_pct=sav_c,
                        speedup_vs_largest_x=speedup,
                        quality_delta_vs_largest=q_delta,
                    )
                )

            # Tier-stratified breakdown
            tier_order = ["low", "medium", "high"]
            observed_tiers = sorted(
                {k[0] for k in by_tier_policy.keys()},
                key=lambda x: tier_order.index(x) if x in tier_order else 99,
            )
            tier_breakdown: list[TierPolicyMetric] = []
            for tier in observed_tiers:
                lg_tier_tasks = by_tier_policy.get((tier, RoutingPolicy.LARGEST_BASELINE.value), [])
                lg_tier_e = _mean_or_none(
                    [(t.energy_kwh or 0.0) * 1_000_000.0 for t in lg_tier_tasks if t.energy_kwh is not None],
                    4,
                )
                for p_str in ordered_policies:
                    tasks_tp = by_tier_policy.get((tier, p_str), [])
                    if not tasks_tp:
                        continue
                    t_e = _mean_or_none([(t.energy_kwh or 0.0) * 1_000_000.0 for t in tasks_tp if t.energy_kwh is not None], 3)
                    t_c = _mean_or_none([(t.carbon_kg or 0.0) * 1_000_000.0 for t in tasks_tp if t.carbon_kg is not None], 4)
                    t_l = _mean_or_none([t.total_latency_ms / 1000.0 for t in tasks_tp if t.total_latency_ms > 0], 3)
                    t_q = _mean_or_none([t.quality_score for t in tasks_tp if t.quality_score is not None], 3)
                    t_acc = round((sum(1 for t in tasks_tp if t.quality_status == QualityStatus.ACCEPTED.value) / len(tasks_tp)) * 100.0, 1)
                    t_sav = (
                        round(((lg_tier_e - t_e) / lg_tier_e) * 100.0, 2)
                        if (p_str != RoutingPolicy.LARGEST_BASELINE.value and t_e is not None and lg_tier_e and lg_tier_e > 0)
                        else None
                    )
                    tier_breakdown.append(
                        TierPolicyMetric(
                            complexity_tier=tier,
                            policy=p_str,
                            runs=len(tasks_tp),
                            mean_energy_uwh=t_e,
                            mean_carbon_mg=t_c,
                            mean_latency_s=t_l,
                            mean_quality_score=t_q,
                            acceptance_rate_pct=t_acc,
                            energy_saved_vs_largest_pct=t_sav,
                        )
                    )

            env = dict(exp.environment_json or {})
            prompt_count = len(exp.prompts_json or [])
            return ExperimentDetailResponse(
                experiment_id=exp.experiment_id,
                name=exp.name,
                suite_id=exp.suite_id,
                status=exp.status,
                status_detail=exp.status_detail,
                policies=ordered_policies,
                total_runs=exp.total_runs,
                completed_runs=exp.completed_runs,
                failed_runs=exp.failed_runs,
                environment=env,
                policy_summaries=summaries,
                tier_breakdown=tier_breakdown,
                pareto_points=pareto_points,
                rows=rows,
                research_findings=_build_research_findings(summaries, env, prompt_count),
                methodology_paragraph=_build_methodology_paragraph(env, exp.name, prompt_count, ordered_policies),
                latex_table=_build_latex_table(exp.name, summaries, env, prompt_count),
                markdown_table=_build_markdown_table(summaries),
                created_at=exp.created_at,
                completed_at=exp.completed_at,
            )

    def export_csv(self, experiment_id: str, kind: str = "tasks") -> tuple[str, str]:
        detail = self.get_experiment_detail(experiment_id)
        if detail is None:
            raise KeyError(f"Experiment '{experiment_id}' not found.")

        buf = io.StringIO()
        writer = csv.writer(buf)
        safe_id = experiment_id[:8]

        if kind == "summary":
            writer.writerow([
                "experiment_id",
                "policy",
                "label",
                "runs_completed",
                "runs_failed",
                "total_energy_kwh",
                "mean_energy_uwh",
                "std_energy_uwh",
                "total_carbon_mg",
                "mean_carbon_mg",
                "mean_latency_s",
                "median_latency_s",
                "p95_latency_s",
                "mean_quality_score",
                "std_quality_score",
                "acceptance_rate_pct",
                "escalation_rate_pct",
                "mean_output_tokens",
                "first_pass_acceptance_pct",
                "energy_per_accepted_uwh",
                "carbon_per_accepted_mg",
                "quality_energy_efficiency",
                "wasted_escalation_energy_pct",
                "reference_policy",
                "paired_runs_vs_ref",
                "energy_saved_vs_largest_pct",
                "carbon_saved_vs_largest_pct",
                "speedup_vs_largest_x",
                "quality_delta_vs_largest",
            ])
            for s in detail.policy_summaries:
                writer.writerow([
                    experiment_id,
                    s.policy.value,
                    s.label,
                    s.runs_completed,
                    s.runs_failed,
                    s.total_energy_kwh,
                    s.mean_energy_uwh,
                    s.std_energy_uwh,
                    s.total_carbon_mg,
                    s.mean_carbon_mg,
                    s.mean_latency_s,
                    s.median_latency_s,
                    s.p95_latency_s,
                    s.mean_quality_score,
                    s.std_quality_score,
                    s.acceptance_rate_pct,
                    s.escalation_rate_pct,
                    s.mean_output_tokens,
                    s.first_pass_acceptance_pct,
                    s.energy_per_accepted_uwh,
                    s.carbon_per_accepted_mg,
                    s.quality_energy_efficiency,
                    s.wasted_escalation_energy_pct,
                    s.reference_policy,
                    s.paired_runs_vs_largest,
                    s.energy_saved_vs_largest_pct,
                    s.carbon_saved_vs_largest_pct,
                    s.speedup_vs_largest_x,
                    s.quality_delta_vs_largest,
                ])
            return buf.getvalue(), f"greenagent_{safe_id}_summary.csv"

        writer.writerow([
            "experiment_id",
            "prompt_id",
            "category",
            "expected_tier",
            "detected_complexity",
            "policy",
            "task_id",
            "status",
            "initial_model",
            "final_model",
            "escalated",
            "escalation_count",
            "latency_ms",
            "energy_kwh",
            "energy_uwh",
            "carbon_mg",
            "input_tokens",
            "output_tokens",
            "quality_score",
            "quality_status",
            "measurement_type",
            "measurement_method",
        ])
        for r in detail.rows:
            writer.writerow([
                experiment_id,
                r.prompt_id,
                r.category,
                r.expected_tier,
                r.detected_complexity,
                r.policy,
                r.task_id,
                r.status,
                r.initial_model,
                r.final_model,
                r.escalated,
                r.escalation_count,
                r.latency_ms,
                r.energy_kwh,
                r.energy_uwh,
                r.carbon_mg,
                r.input_tokens,
                r.output_tokens,
                r.quality_score,
                r.quality_status,
                r.measurement_type,
                r.measurement_method,
            ])
        return buf.getvalue(), f"greenagent_{safe_id}_tasks.csv"
