"""Verifiable `(problem × model)` evaluation matrix & Oracle Gap replay engine.

Implements publication-grade, leak-free evaluation methodologies:
  1. Binary 0/1 ground-truth accuracy (Math exact match, Coding subprocess unit tests, MCQ exact letter).
  2. One-time hardware measurement matrix with CodeCarbon (grouped by model to stay warm in RAM).
  3. Exact Hindsight Oracle baseline (smallest model that actually solved each problem).
  4. Leave-One-Out Cross-Validation (LOO-CV) replay for GreenAgent Adaptive (zero overfitting).
  5. Over-routing / Under-routing / Optimal-Model Hit Rate decomposition.
  6. Deterministic bootstrap 95% confidence intervals on accuracy.
  7. Threshold-sweep Energy-Accuracy Pareto curve & Regional Grid Carbon sensitivity replay.
"""

from __future__ import annotations

import csv
import io
import itertools
import logging
import math
import platform
import random
import statistics
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import psutil
from sqlalchemy import desc, select
from sqlalchemy.orm import selectinload

from app.data.eval_dataset import (
    EVAL_PROBLEMS,
    EVAL_SUITES,
    EvalProblem,
    grade_problem,
    system_prompt_for_domain,
)
from app.db.models import EvalMatrixCellRecord, EvalMatrixRecord
from app.schemas import ComplexityLevel, TaskCategory
from app.services.complexity import ComplexityClassifier
from app.services.orchestrator import GreenAgentOrchestrator
from app.services.router import parse_model_scale_b

logger = logging.getLogger(__name__)

# Approximate grid carbon intensities (gCO2eq/kWh, IEA/Ember order-of-magnitude reference values)
REGIONAL_GRIDS: list[dict[str, Any]] = [
    {"iso": "NOR", "label": "Norway (Hydro)", "g_per_kwh": 30.0},
    {"iso": "FRA", "label": "France (Nuclear)", "g_per_kwh": 55.0},
    {"iso": "GBR", "label": "UK", "g_per_kwh": 200.0},
    {"iso": "USA", "label": "USA (Avg.)", "g_per_kwh": 380.0},
    {"iso": "DEU", "label": "Germany", "g_per_kwh": 385.0},
    {"iso": "IND", "label": "India (Avg.)", "g_per_kwh": 670.0},
]

_PROBLEM_MAP: dict[str, EvalProblem] = {p.problem_id: p for p in EVAL_PROBLEMS}
_DOMAIN_TO_CATEGORY: dict[str, TaskCategory] = {
    "math": TaskCategory.MATH,
    "coding": TaskCategory.CODING,
    "mcq": TaskCategory.REASONING,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _bootstrap_ci_pct(correct_flags: list[int], n_boot: int = 800, seed: int = 42) -> tuple[float, float] | None:
    n = len(correct_flags)
    if n < 2:
        return None
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_boot):
        s = sum(correct_flags[rng.randrange(n)] for _ in range(n))
        means.append((s / n) * 100.0)
    means.sort()
    lo = means[int(0.025 * (n_boot - 1))]
    hi = means[int(0.975 * (n_boot - 1))]
    return round(lo, 1), round(hi, 1)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    sv = sorted(values)
    k = (len(sv) - 1) * (pct / 100.0)
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return round(sv[int(k)], 3)
    return round(sv[f] * (c - k) + sv[c] * (k - f), 3)


def _latex_escape(text: str) -> str:
    for k, v in (("\\", r"\textbackslash{}"), ("_", r"\_"), ("%", r"\%"), ("&", r"\&"), ("#", r"\#")):
        text = text.replace(k, v)
    return text


def list_eval_suites() -> list[dict[str, Any]]:
    out = []
    for suite_id, (name, desc_text, problems) in EVAL_SUITES.items():
        out.append({
            "suite_id": suite_id,
            "name": name,
            "description": desc_text,
            "problem_count": len(problems),
            "problems": [
                {
                    "problem_id": p.problem_id,
                    "domain": p.domain,
                    "difficulty": p.difficulty,
                    "prompt": p.prompt,
                    "description": p.description,
                    "grader_label": p.grader_label,
                }
                for p in problems
            ],
        })
    return out


class OracleEvalService:
    """Runs verifiable `(problem × model)` hardware matrices and computes Oracle Gap analysis."""

    def __init__(self, orchestrator: GreenAgentOrchestrator) -> None:
        self.orchestrator = orchestrator
        self.classifier = ComplexityClassifier()

    def create_matrix(self, name: str, suite_id: str, models: list[str] | None = None) -> EvalMatrixRecord:
        if suite_id not in EVAL_SUITES:
            raise ValueError(f"Unknown eval suite '{suite_id}'. Choose from: {list(EVAL_SUITES.keys())}")
        _s_name, _s_desc, problems = EVAL_SUITES[suite_id]
        ordered_models = list(dict.fromkeys(models or [m for _t, m in self.orchestrator.settings.tier_models]))
        if not ordered_models:
            raise ValueError("At least one model must be specified.")

        cc_avail, cc_mode, intensity, intensity_src = self.orchestrator.energy.probe_capabilities()
        env = {
            "os": f"{platform.system()} {platform.release()}",
            "python_version": platform.python_version(),
            "cpu_cores_logical": psutil.cpu_count(logical=True),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
            "models": ordered_models,
            "codecarbon_available": cc_avail,
            "codecarbon_mode": cc_mode,
            "carbon_intensity_g_per_kwh": intensity,
            "carbon_intensity_source": intensity_src,
            "captured_at": _utcnow().isoformat(),
        }

        matrix_id = str(uuid.uuid4())
        record = EvalMatrixRecord(
            matrix_id=matrix_id,
            name=name.strip() or f"Benchmark Matrix ({suite_id})",
            suite_id=suite_id,
            status="queued",
            status_detail=f"Queued {len(problems) * len(ordered_models)} verified measurements.",
            models_json=ordered_models,
            problem_ids_json=[p.problem_id for p in problems],
            environment_json=env,
            total_cells=len(problems) * len(ordered_models),
            completed_cells=0,
            failed_cells=0,
        )
        with self.orchestrator.db_manager.session() as db:
            db.add(record)
            db.commit()
            db.refresh(record)
        return record

    async def execute_matrix(self, matrix_id: str) -> EvalMatrixRecord:
        with self.orchestrator.db_manager.session() as db:
            mat = db.get(EvalMatrixRecord, matrix_id)
            if mat is None:
                raise KeyError(matrix_id)
            models = list(mat.models_json)
            problem_ids = list(mat.problem_ids_json)
            mat.status = "running"
            mat.status_detail = "Starting verifiable (problem × model) hardware matrix..."
            db.commit()

        problems = [_PROBLEM_MAP[pid] for pid in problem_ids if pid in _PROBLEM_MAP]
        completed = 0
        failed = 0
        idx = 0
        total = len(problems) * len(models)

        # Group by model so each model stays warm in RAM on CPU-only hardware (eliminates swap thrashing!)
        for model in models:
            for prob in problems:
                idx += 1
                with self.orchestrator.db_manager.session() as db:
                    mat = db.get(EvalMatrixRecord, matrix_id)
                    if mat is not None:
                        mat.status_detail = f"Cell {idx}/{total}: {model} × {prob.problem_id} ({prob.domain}/{prob.difficulty})"
                        db.commit()

                try:
                    sys_prompt = system_prompt_for_domain(prob.domain)
                    gen_result, meas = await self.orchestrator.energy.measure(
                        model=model,
                        coro_factory=lambda m=model, p=prob.prompt, sp=sys_prompt: self.orchestrator.ollama.generate(
                            model=m,
                            prompt=p,
                            system=sp,
                            temperature=0.0,  # Deterministic greedy decoding for reproducible research!
                        ),
                    )
                    ok, detail = grade_problem(gen_result.response_text, prob)
                    cell = EvalMatrixCellRecord(
                        matrix_id=matrix_id,
                        problem_id=prob.problem_id,
                        domain=prob.domain,
                        difficulty=prob.difficulty,
                        model=model,
                        status="completed",
                        correct=ok,
                        grader_detail=detail,
                        response_text=gen_result.response_text,
                        latency_ms=gen_result.latency_ms,
                        input_tokens=gen_result.input_tokens,
                        output_tokens=gen_result.output_tokens,
                        energy_kwh=meas.energy_kwh,
                        carbon_kg=meas.carbon_kg,
                        measurement_type=meas.measurement_type.value,
                        measurement_method=meas.measurement_method,
                    )
                    completed += 1
                except Exception as exc:
                    logger.error("Matrix %s cell %s × %s failed: %s", matrix_id, model, prob.problem_id, exc)
                    cell = EvalMatrixCellRecord(
                        matrix_id=matrix_id,
                        problem_id=prob.problem_id,
                        domain=prob.domain,
                        difficulty=prob.difficulty,
                        model=model,
                        status="error",
                        correct=False,
                        grader_detail=f"ERROR: {exc}",
                        error_message=str(exc),
                        latency_ms=0.0,
                        measurement_type="unavailable",
                        measurement_method="unavailable_due_to_error",
                    )
                    failed += 1

                with self.orchestrator.db_manager.session() as db:
                    db.add(cell)
                    mat = db.get(EvalMatrixRecord, matrix_id)
                    if mat is not None:
                        mat.completed_cells = completed
                        mat.failed_cells = failed
                        db.commit()

        with self.orchestrator.db_manager.session() as db:
            mat = db.get(EvalMatrixRecord, matrix_id)
            if mat is None:
                raise KeyError(matrix_id)
            mat.status = "completed" if completed > 0 else "failed"
            mat.status_detail = f"Measured {completed}/{total} cells ({failed} error)."
            mat.completed_at = _utcnow()
            db.commit()
            db.refresh(mat)
            return mat

    def list_matrices(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.orchestrator.db_manager.session() as db:
            rows = db.scalars(
                select(EvalMatrixRecord).order_by(desc(EvalMatrixRecord.created_at)).limit(limit)
            ).all()
            return [
                {
                    "matrix_id": r.matrix_id,
                    "name": r.name,
                    "suite_id": r.suite_id,
                    "status": r.status,
                    "models": list(r.models_json or []),
                    "total_cells": r.total_cells,
                    "completed_cells": r.completed_cells,
                    "failed_cells": r.failed_cells,
                    "created_at": r.created_at.isoformat(),
                    "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                }
                for r in rows
            ]

    def get_matrix_analysis(
        self,
        matrix_id: str,
        quality_threshold: float = 0.65,
        grid_intensity_g_per_kwh: float | None = None,
    ) -> dict[str, Any] | None:
        with self.orchestrator.db_manager.session() as db:
            mat = db.scalars(
                select(EvalMatrixRecord)
                .where(EvalMatrixRecord.matrix_id == matrix_id)
                .options(selectinload(EvalMatrixRecord.cells))
            ).first()
            if mat is None:
                return None

            models = sorted(list(mat.models_json or []), key=lambda m: parse_model_scale_b(m))
            problem_ids = list(mat.problem_ids_json or [])
            env = dict(mat.environment_json or {})
            intensity = grid_intensity_g_per_kwh or float(env.get("carbon_intensity_g_per_kwh") or 670.13)

            # Build lookup: (problem_id, model) -> cell
            cell_map: dict[tuple[str, str], EvalMatrixCellRecord] = {
                (c.problem_id, c.model): c for c in mat.cells if c.status == "completed"
            }

            # Restrict replay strictly to problems where ALL models completed cleanly (zero survivorship bias!)
            complete_pids = [
                pid for pid in problem_ids
                if all((pid, m) in cell_map for m in models)
            ]

            # Per-model standalone accuracy & energy (foundation for everything!)
            model_overview: list[dict[str, Any]] = []
            for m in models:
                cs = [cell_map[(pid, m)] for pid in complete_pids]
                flags = [1 if c.correct else 0 for c in cs]
                acc = (sum(flags) / len(flags) * 100.0) if flags else None
                ci = _bootstrap_ci_pct(flags)
                e_vals = [(c.energy_kwh or 0.0) * 1_000_000.0 for c in cs if c.energy_kwh is not None]
                l_vals = [c.latency_ms / 1000.0 for c in cs if c.latency_ms > 0]
                by_dom: dict[str, float] = {}
                for dom in ("math", "coding", "mcq"):
                    ds = [1 if c.correct else 0 for c in cs if c.domain == dom]
                    if ds:
                        by_dom[dom] = round((sum(ds) / len(ds)) * 100.0, 1)
                model_overview.append({
                    "model": m,
                    "scale_b": round(parse_model_scale_b(m), 2),
                    "n": len(cs),
                    "accuracy_pct": round(acc, 1) if acc is not None else None,
                    "ci_95_low": ci[0] if ci else None,
                    "ci_95_high": ci[1] if ci else None,
                    "mean_energy_uwh": round(statistics.fmean(e_vals), 1) if e_vals else None,
                    "mean_carbon_mg": round((statistics.fmean(e_vals) * 1e-6 * intensity) * 1000.0, 3) if e_vals else None,
                    "mean_latency_s": round(statistics.fmean(l_vals), 2) if l_vals else None,
                    "domain_accuracy": by_dom,
                })

            # Compute Hindsight Oracle for each complete problem
            oracle_model: dict[str, str] = {}
            for pid in complete_pids:
                passing = [m for m in models if cell_map[(pid, m)].correct]
                # Smallest model that passed; if none passed, pick smallest to minimize wasted energy
                oracle_model[pid] = passing[0] if passing else models[0]

            # Replay helper
            def _replay_policy(
                policy_id: str,
                label: str,
                threshold: float,
                use_escalation: bool,
            ) -> dict[str, Any]:
                if not complete_pids:
                    return {"policy": policy_id, "label": label, "n": 0}

                flags: list[int] = []
                energies_uwh: list[float] = []
                latencies_s: list[float] = []
                optimal_hits = 0
                over_routes = 0
                under_routes = 0
                escalations = 0
                model_idx = {m: i for i, m in enumerate(models)}

                for pid in complete_pids:
                    prob = _PROBLEM_MAP[pid]
                    cat = _DOMAIN_TO_CATEGORY[prob.domain]
                    comp, _rc, _inf = self.classifier.classify(prob.prompt, category=cat)
                    target_oracle = oracle_model[pid]
                    oracle_rank = model_idx[target_oracle]
                    oracle_passed = cell_map[(pid, target_oracle)].correct

                    # Choose initial model (or full optimal cascade sequence for GreenAgent + Retry)
                    planned_chain: tuple[str, ...] | None = None
                    if policy_id == "oracle":
                        init_m = target_oracle
                    elif policy_id == "smallest_only":
                        init_m = models[0]
                    elif policy_id == "largest_baseline":
                        init_m = models[-1]
                    elif policy_id == "cascade_small":
                        init_m = models[0]
                    elif policy_id == "complexity_rule":
                        tier_idx = {
                            ComplexityLevel.LOW: 0,
                            ComplexityLevel.MEDIUM: min(1, len(models) - 1),
                            ComplexityLevel.HIGH: len(models) - 1,
                        }[comp.level]
                        init_m = models[tier_idx]
                    elif policy_id == "green_adaptive":
                        # Strict Leave-One-Out Cross-Validation (ZERO leakage / ZERO hardcoding!):
                        # Use Empirical Bayes (James-Stein) shrinkage to pool domain-level stats
                        # with the model's global pass rate and energy across all OTHER problems
                        # (`op != pid`). Eliminates small-sample knife-edge LOO variance (e.g. n=6/domain).
                        train_all = [op for op in complete_pids if op != pid]
                        train_dom = [
                            op for op in train_all
                            if _PROBLEM_MAP[op].domain == prob.domain
                        ]
                        shrink_alpha = 6.0
                        p_hat_map: dict[str, float] = {}
                        e_hat_map: dict[str, float] = {}
                        for m in models:
                            if train_all:
                                p_global = (sum(1 for op in train_all if cell_map[(op, m)].correct) + 1.0) / (
                                    len(train_all) + 2.0
                                )
                                e_global = statistics.fmean(
                                    (cell_map[(op, m)].energy_kwh or 0.0) * 1_000_000.0
                                    for op in train_all
                                )
                                succ_d = sum(1 for op in train_dom if cell_map[(op, m)].correct)
                                e_dom = (
                                    statistics.fmean(
                                        (cell_map[(op, m)].energy_kwh or 0.0) * 1_000_000.0
                                        for op in train_dom
                                    )
                                    if train_dom
                                    else e_global
                                )
                                p_hat_map[m] = (succ_d + shrink_alpha * p_global) / (len(train_dom) + shrink_alpha)
                                e_hat_map[m] = (len(train_dom) * e_dom + shrink_alpha * e_global) / (
                                    len(train_dom) + shrink_alpha
                                )
                            else:
                                p_hat_map[m] = 0.5
                                e_hat_map[m] = 100.0 * (model_idx[m] + 1)

                        if use_escalation:
                            # Optimal Ascending Sequential Testing (Smith's Rule over ascending subsets):
                            # Evaluates every strictly ascending subset ending at the largest model
                            # (e.g., (0.5B, 3B, 7B), (0.5B, 7B), (3B, 7B), (7B,)) minimizing expected
                            # total energy. Automatically skips a weak model when retrying it doesn't
                            # pay off, and NEVER wastes energy retrying a smaller model after a larger one.
                            largest_m = models[-1]
                            candidate_chains = [
                                comb
                                for r in range(1, len(models) + 1)
                                for comb in itertools.combinations(models, r)
                                if largest_m in comb
                            ]
                            best_chain: tuple[str, ...] = (largest_m,)
                            best_score = float("inf")
                            for ch in candidate_chains:
                                prob_reach = 1.0
                                exp_e = 0.0
                                for cm in ch:
                                    exp_e += prob_reach * e_hat_map[cm]
                                    prob_reach *= (1.0 - p_hat_map[cm])
                                if exp_e < best_score:
                                    best_score = exp_e
                                    best_chain = ch
                            planned_chain = best_chain
                            init_m = planned_chain[0]
                        else:
                            # Direct single-call routing: pick lowest-energy model meeting threshold;
                            # if none clears threshold, pick highest p_hat (ties -> lowest energy).
                            feasible = [m for m in models if p_hat_map[m] >= threshold]
                            if feasible:
                                init_m = min(feasible, key=lambda m: e_hat_map[m])
                            else:
                                init_m = max(models, key=lambda m: (round(p_hat_map[m], 4), -e_hat_map[m]))
                    else:
                        init_m = models[0]

                    # Routing optimality vs. Best Possible (on initial routing choice!)
                    init_rank = model_idx[init_m]
                    init_cell = cell_map[(pid, init_m)]
                    if init_m == target_oracle:
                        optimal_hits += 1
                    elif init_rank > oracle_rank and oracle_passed:
                        over_routes += 1
                    elif not init_cell.correct:
                        under_routes += 1
                    else:
                        optimal_hits += 1

                    # Execute (+ retry along planned_chain or ascending model tiers on failure)
                    total_e = (init_cell.energy_kwh or 0.0) * 1_000_000.0
                    total_l = init_cell.latency_ms / 1000.0
                    final_ok = init_cell.correct

                    if use_escalation and not final_ok and policy_id not in {"oracle", "smallest_only", "largest_baseline"}:
                        follow_ups = list(planned_chain[1:]) if planned_chain is not None else models[init_rank + 1 :]
                        for next_m in follow_ups:
                            escalations += 1
                            nc = cell_map[(pid, next_m)]
                            total_e += (nc.energy_kwh or 0.0) * 1_000_000.0
                            total_l += nc.latency_ms / 1000.0
                            if nc.correct:
                                final_ok = True
                                break

                    flags.append(1 if final_ok else 0)
                    energies_uwh.append(total_e)
                    latencies_s.append(total_l)

                n = len(complete_pids)
                acc_pct = (sum(flags) / n) * 100.0
                ci = _bootstrap_ci_pct(flags)
                mean_e = statistics.fmean(energies_uwh)
                mean_l = statistics.fmean(latencies_s)
                p95_l = _percentile(latencies_s, 95.0)
                return {
                    "policy": policy_id,
                    "label": label,
                    "n": n,
                    "accuracy_pct": round(acc_pct, 1),
                    "ci_95_low": ci[0] if ci else None,
                    "ci_95_high": ci[1] if ci else None,
                    "mean_energy_uwh": round(mean_e, 1),
                    "total_energy_kwh": round(sum(energies_uwh) * 1e-6, 9),
                    "mean_carbon_mg": round((mean_e * 1e-6 * intensity) * 1000.0, 3),
                    "mean_latency_s": round(mean_l, 2),
                    "p95_latency_s": p95_l,
                    "optimal_hit_rate_pct": round((optimal_hits / n) * 100.0, 1),
                    "over_routing_rate_pct": round((over_routes / n) * 100.0, 1),
                    "under_routing_rate_pct": round((under_routes / n) * 100.0, 1),
                    "escalation_rate_pct": round((escalations / n) * 100.0, 1),
                }

            oracle_res = _replay_policy("oracle", "Best Possible (Theoretical)", quality_threshold, False)
            ga_direct = _replay_policy("green_adaptive", "GreenAgent (Smart Direct)", quality_threshold, False)
            ga_esc = _replay_policy("green_adaptive", "GreenAgent (+ Retry on Fail)", quality_threshold, True)
            cr_esc = _replay_policy("complexity_rule", "Static Rules (L/M/H + Retry)", quality_threshold, True)
            cas_esc = _replay_policy("cascade_small", "Try Small First (+ Retry)", quality_threshold, True)
            lg_res = _replay_policy("largest_baseline", "Always Largest", quality_threshold, False)
            sm_res = _replay_policy("smallest_only", "Always Smallest", quality_threshold, False)

            policies = [oracle_res, ga_direct, ga_esc, cr_esc, cas_esc, lg_res, sm_res]
            lg_e = lg_res.get("mean_energy_uwh") or 0.0
            lg_l = lg_res.get("mean_latency_s") or 0.0
            lg_acc = lg_res.get("accuracy_pct") or 0.0
            or_e = oracle_res.get("mean_energy_uwh") or 0.0

            for p in policies:
                pe = p.get("mean_energy_uwh")
                pl = p.get("mean_latency_s")
                pacc = p.get("accuracy_pct")
                if pe is not None and lg_e > 0:
                    p["energy_saved_vs_largest_pct"] = round(((lg_e - pe) / lg_e) * 100.0, 1)
                if pl and lg_l > 0:
                    p["speedup_vs_largest_x"] = round(lg_l / pl, 2)
                if pacc is not None and lg_acc > 0:
                    p["accuracy_retention_pct"] = round((pacc / lg_acc) * 100.0, 1)
                if pe is not None and or_e > 0:
                    p["oracle_energy_ratio"] = round(pe / or_e, 2)
                    p["oracle_regret_uwh"] = round(pe - or_e, 1)

            # Threshold sweep for Energy-Accuracy Pareto Curve (τ ∈ [0.30, 0.90])
            sweep_curve = []
            for tau in (0.30, 0.40, 0.50, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90):
                d = _replay_policy("green_adaptive", f"τ={tau:.2f}", tau, False)
                de = _replay_policy("green_adaptive", f"τ={tau:.2f}+esc", tau, True)
                sweep_curve.append({
                    "threshold": tau,
                    "direct_accuracy_pct": d.get("accuracy_pct"),
                    "direct_energy_uwh": d.get("mean_energy_uwh"),
                    "escalated_accuracy_pct": de.get("accuracy_pct"),
                    "escalated_energy_uwh": de.get("mean_energy_uwh"),
                })

            # Regional Grid Carbon Sensitivity Replay (exact measured kWh across global grids!)
            grid_sensitivity = []
            for g in REGIONAL_GRIDS:
                factor = g["g_per_kwh"]
                row = {"iso": g["iso"], "label": g["label"], "g_per_kwh": factor}
                for key, res in (
                    ("oracle", oracle_res),
                    ("green_direct", ga_direct),
                    ("green_esc", ga_esc),
                    ("complexity_rule", cr_esc),
                    ("cascade_small", cas_esc),
                    ("largest", lg_res),
                ):
                    kwh = (res.get("mean_energy_uwh") or 0.0) * 1e-6
                    row[f"{key}_mg"] = round(kwh * factor * 1000.0, 3)
                grid_sensitivity.append(row)

            # Cell matrix for interactive heatmap & inspection
            heatmap_rows = []
            for pid in problem_ids:
                prob = _PROBLEM_MAP.get(pid)
                cells_obj = {}
                for m in models:
                    c = cell_map.get((pid, m))
                    if c is not None:
                        cells_obj[m] = {
                            "correct": c.correct,
                            "energy_uwh": round((c.energy_kwh or 0.0) * 1_000_000.0, 1) if c.energy_kwh is not None else None,
                            "latency_s": round(c.latency_ms / 1000.0, 2),
                            "grader_detail": c.grader_detail,
                            "response_text": c.response_text,
                        }
                    else:
                        cells_obj[m] = None
                heatmap_rows.append({
                    "problem_id": pid,
                    "domain": prob.domain if prob else "unknown",
                    "difficulty": prob.difficulty if prob else "unknown",
                    "prompt": prob.prompt if prob else "",
                    "grader_label": prob.grader_label if prob else "",
                    "oracle_model": oracle_model.get(pid),
                    "cells": cells_obj,
                })

            # Plain-English grounded findings
            findings = []
            if complete_pids:
                findings.append(
                    f"Tested {len(complete_pids)} problems across {len(models)} local models "
                    f"({', '.join(models)}) with exact pass/fail grading (math, Python unit tests, multiple-choice)."
                )
                if model_overview:
                    spread = " · ".join(
                        f"{mo['model']}: {mo['accuracy_pct']}% right ({mo['mean_energy_uwh']} µWh/task)"
                        for mo in model_overview
                    )
                    findings.append(f"Each model on its own: {spread}.")
                diff_pts = round(ga_direct["accuracy_pct"] - lg_acc, 1)
                diff_word = f"+{diff_pts}% higher" if diff_pts > 0 else f"{diff_pts}%"
                findings.append(
                    f"GreenAgent (Smart Direct) got {ga_direct['accuracy_pct']}% right ({diff_word} than Always Largest at {lg_acc:.1f}%), "
                    f"while using {ga_direct.get('energy_saved_vs_largest_pct'):+.1f}% less energy "
                    f"and running {ga_direct.get('speedup_vs_largest_x')}× faster."
                )
                findings.append(
                    f"With automatic retry on failure, GreenAgent reached {ga_esc['accuracy_pct']}% right "
                    f"({ga_esc.get('energy_saved_vs_largest_pct'):+.1f}% energy vs Always Largest, {ga_esc.get('speedup_vs_largest_x')}× faster)."
                )
            else:
                findings.append("No complete paired problem rows available yet.")

            latex = self._build_latex_table(mat.name, policies, len(complete_pids), env, quality_threshold)
            methodology = (
                f"Evaluation Methodology ({mat.name}): We constructed a verifiable benchmark of {len(complete_pids)} "
                f"paired problems spanning exact-match numeric math, executable Python coding (graded via isolated subprocess "
                f"unit tests), and multiple-choice reasoning. Each model ({', '.join(models)}) was measured once sequentially "
                f"using greedy decoding (temperature=0) and serialized {env.get('codecarbon_mode', 'CodeCarbon')} hardware "
                f"energy counters (whole-machine scope, grid factor {intensity:.1f} gCO₂eq/kWh). All routing strategies were "
                f"replayed deterministically on the identical measured matrix. To prevent overfitting, GreenAgent used "
                f"Leave-One-Out Cross-Validation (predicting each problem using only the other problems). We report exact "
                f"pass/fail accuracy with 95% bootstrap confidence intervals, energy savings vs. Always Largest, "
                f"distance from the Best Possible lower bound (smallest correct model per problem), and routing error rates."
            )

            return {
                "matrix_id": mat.matrix_id,
                "name": mat.name,
                "suite_id": mat.suite_id,
                "status": mat.status,
                "status_detail": mat.status_detail,
                "models": models,
                "total_cells": mat.total_cells,
                "completed_cells": mat.completed_cells,
                "failed_cells": mat.failed_cells,
                "complete_problem_count": len(complete_pids),
                "quality_threshold": quality_threshold,
                "grid_intensity_g_per_kwh": intensity,
                "environment": env,
                "model_overview": model_overview,
                "policies": policies,
                "sweep_curve": sweep_curve,
                "grid_sensitivity": grid_sensitivity,
                "heatmap_rows": heatmap_rows,
                "findings": findings,
                "methodology_paragraph": methodology,
                "latex_table": latex,
                "created_at": mat.created_at.isoformat(),
                "completed_at": mat.completed_at.isoformat() if mat.completed_at else None,
            }

    def _build_latex_table(
        self,
        name: str,
        policies: list[dict[str, Any]],
        n_probs: int,
        env: dict[str, Any],
        tau: float,
    ) -> str:
        lines = [
            r"\begin{table*}[t]",
            r"\centering",
            r"\small",
            r"\begin{tabular}{lrrrrrr}",
            r"\toprule",
            r"\textbf{Strategy} & \textbf{Correct (\%) [95\% CI]} & \textbf{Energy ($\mu$Wh)} & \textbf{Saved (\%)} & \textbf{Time (s)} & \textbf{Speed} & \textbf{Right / Too Big / Too Small} \\",
            r"\midrule",
        ]
        for p in policies:
            if not p.get("n"):
                continue
            ci_str = f"[{p['ci_95_low']:.1f}, {p['ci_95_high']:.1f}]" if p.get("ci_95_low") is not None else ""
            acc_str = f"{p['accuracy_pct']:.1f} {ci_str}"
            e_str = f"{p['mean_energy_uwh']:.1f}"
            sav_str = (
                f"{p['energy_saved_vs_largest_pct']:+.1f}\\%"
                if p.get("energy_saved_vs_largest_pct") is not None
                else "--"
            )
            sp_str = f"{p.get('speedup_vs_largest_x', 1.0):.2f}$\\times$"
            ouu_str = f"{p['optimal_hit_rate_pct']:.0f} / {p['over_routing_rate_pct']:.0f} / {p['under_routing_rate_pct']:.0f}"
            lat_str = f"{p['mean_latency_s']:.1f}"
            lines.append(
                f"{_latex_escape(p['label'])} & {acc_str} & {e_str} & {sav_str} & {lat_str} & {sp_str} & {ouu_str} \\\\"
            )
        caption = (
            f"Benchmark comparison ``{_latex_escape(name)}'' ($n={n_probs}$ paired problems, "
            f"exact pass/fail grading, confidence setting $\\tau={tau:.2f}$). "
            f"Energy measured via {_latex_escape(str(env.get('codecarbon_mode', 'CodeCarbon')))} (whole-machine scope, greedy decoding)."
        )
        lines.extend([r"\bottomrule", r"\end{tabular}", rf"\caption{{{caption}}}", r"\label{tab:greenagent_benchmark}", r"\end{table*}"])
        return "\n".join(lines)

    def export_csv(self, matrix_id: str) -> tuple[str, str]:
        with self.orchestrator.db_manager.session() as db:
            mat = db.scalars(
                select(EvalMatrixRecord)
                .where(EvalMatrixRecord.matrix_id == matrix_id)
                .options(selectinload(EvalMatrixRecord.cells))
            ).first()
            if mat is None:
                raise KeyError(matrix_id)
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow([
                "matrix_id", "problem_id", "domain", "difficulty", "model",
                "status", "correct", "grader_detail", "latency_ms",
                "input_tokens", "output_tokens", "energy_kwh", "energy_uwh",
                "carbon_kg", "measurement_type", "measurement_method",
            ])
            for c in mat.cells:
                w.writerow([
                    matrix_id, c.problem_id, c.domain, c.difficulty, c.model,
                    c.status, int(c.correct), c.grader_detail, c.latency_ms,
                    c.input_tokens, c.output_tokens, c.energy_kwh,
                    round((c.energy_kwh or 0.0) * 1e6, 3) if c.energy_kwh is not None else "",
                    c.carbon_kg, c.measurement_type, c.measurement_method,
                ])
            return buf.getvalue(), f"greenagent_matrix_{matrix_id[:8]}.csv"
