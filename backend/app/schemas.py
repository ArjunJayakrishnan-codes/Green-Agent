"""Pydantic schemas for GreenAgent requests, internal results, and API responses."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TaskCategory(str, Enum):
    GENERAL = "general"
    SUMMARIZATION = "summarization"
    QA = "qa"
    WRITING = "writing"
    CODING = "coding"
    MATH = "math"
    REASONING = "reasoning"
    ANALYSIS = "analysis"


class QualityRequirement(str, Enum):
    LOW = "low"
    STANDARD = "standard"
    HIGH = "high"
    STRICT = "strict"


class ComplexityLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RoutingPolicy(str, Enum):
    GREEN_ADAPTIVE = "green_adaptive"
    COMPLEXITY_RULE = "complexity_rule"
    CASCADE_SMALL = "cascade_small"
    LARGEST_BASELINE = "largest_baseline"
    SMALLEST_ONLY = "smallest_only"


class TaskStatus(str, Enum):
    QUEUED = "queued"
    CLASSIFYING = "classifying"
    ROUTING = "routing"
    RUNNING = "running"
    EVALUATING = "evaluating"
    ESCALATING = "escalating"
    RUNNING_BASELINE = "running_baseline"
    COMPLETED = "completed"
    FAILED = "failed"


class MeasurementType(str, Enum):
    MEASURED = "measured"
    ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"


class MeasurementConfidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


class QualityStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    MAX_ESCALATION_REACHED = "max_escalation_reached"
    ERROR = "error"


# ── Component Schemas ────────────────────────────────────────────────────────


class ComplexityFeatures(BaseModel):
    prompt_chars: int
    prompt_words: int
    estimated_input_tokens: int
    sentence_count: int
    subtask_count: int
    code_signal_score: float
    math_signal_score: float
    reasoning_signal_score: float
    multi_step_signal_score: float
    category_weight: float


class ComplexityResult(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    level: ComplexityLevel
    features: ComplexityFeatures
    explanation: str
    classifier_method: str = "rule_based_explainable_v1"


class RoutingConstraintSnapshot(BaseModel):
    policy: RoutingPolicy
    quality_floor: float = Field(ge=0.0, le=1.0)
    p95_latency_slo_ms: float = Field(gt=0)
    carbon_intensity_g_per_kwh: float = Field(gt=0)
    carbon_budget_g_per_hour: float = Field(ge=0)
    carbon_used_last_hour_g: float = Field(ge=0)
    dual_multiplier_lambda: float = Field(ge=0)
    note: str = "GreenAgent constrained carbon-aware routing with online budget pressure."


class CandidateModelEvaluation(BaseModel):
    model: str
    tier: str
    available: bool
    estimated_quality: float
    expected_energy_kwh: float
    expected_carbon_g: float
    expected_p95_latency_ms: float
    quality_constraint_met: bool
    latency_constraint_met: bool
    data_source: str  # "observed_history" or "configured_prior"
    objective_score: float | None = None
    skip_reason: str | None = None


class RoutingDecision(BaseModel):
    selected_model: str
    selected_tier: str
    routing_reason: str
    expected_quality: float = Field(ge=0.0, le=1.0)
    expected_energy_kwh: float | None = None
    expected_carbon_kg: float | None = None
    expected_p95_latency_ms: float | None = None
    constraints: RoutingConstraintSnapshot
    candidates: list[CandidateModelEvaluation] = Field(default_factory=list)


class EnergyMeasurement(BaseModel):
    energy_kwh: float | None = None
    carbon_kg: float | None = None
    cpu_energy_kwh: float | None = None
    ram_energy_kwh: float | None = None
    gpu_energy_kwh: float | None = None
    cpu_power_w: float | None = None
    ram_power_w: float | None = None
    gpu_power_w: float | None = None
    duration_ms: float
    queue_wait_ms: float = 0.0
    model: str
    carbon_intensity_g_per_kwh: float
    carbon_intensity_source: str
    measurement_type: MeasurementType
    measurement_method: str
    measurement_confidence: MeasurementConfidence
    limitations: str
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class QualityCheckDetail(BaseModel):
    name: str
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    detail: str


class QualityEvaluation(BaseModel):
    accepted: bool
    status: QualityStatus
    score: float = Field(ge=0.0, le=1.0)
    threshold: float = Field(ge=0.0, le=1.0)
    reason: str
    checks: list[QualityCheckDetail] = Field(default_factory=list)
    uncertainty_indicators: list[str] = Field(default_factory=list)
    limitations: str = (
        "Lightweight heuristic evaluation checks completeness, format, task-specific cues, "
        "and uncertainty markers; it cannot guarantee semantic or factual correctness."
    )


class ExecutionAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    attempt_number: int
    is_baseline: bool
    model: str
    tier: str
    routing_reason: str
    status: str  # "completed" | "error"
    response_text: str | None = None
    error_message: str | None = None
    latency_ms: float
    queue_wait_ms: float = 0.0
    input_tokens: int | None = None
    output_tokens: int | None = None
    tokens_per_second: float | None = None
    energy_kwh: float | None = None
    carbon_kg: float | None = None
    measurement_type: MeasurementType
    measurement_method: str
    measurement_confidence: MeasurementConfidence
    measurement_limitations: str
    carbon_intensity_g_per_kwh: float | None = None
    quality_score: float | None = None
    quality_status: QualityStatus | None = None
    quality_reason: str | None = None
    quality_details: dict[str, Any] | None = None
    escalated_after: bool = False
    escalation_reason: str | None = None
    created_at: datetime


# ── Sustainability Receipt ───────────────────────────────────────────────────


class SustainabilityReceipt(BaseModel):
    task_id: str
    task_category: str
    complexity: str
    complexity_score: float
    routing_policy: str
    quality_requirement: str
    initial_model: str
    final_model: str
    escalated: bool
    escalation_count: int
    escalation_path: list[str]
    escalation_reason: str | None = None
    total_latency_ms: float
    total_queue_wait_ms: float = 0.0
    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    energy_kwh: float | None = None
    carbon_kg: float | None = None
    carbon_g: float | None = None
    carbon_intensity_g_per_kwh: float
    carbon_intensity_source: str
    measurement_type: MeasurementType
    measurement_method: str
    measurement_confidence: MeasurementConfidence
    measurement_limitations: str
    quality_status: QualityStatus
    quality_score: float | None = None
    baseline_model: str | None = None
    baseline_type: str | None = None  # "measured_same_task" | None
    baseline_energy_kwh: float | None = None
    baseline_carbon_kg: float | None = None
    baseline_latency_ms: float | None = None
    energy_saved_kwh: float | None = None
    energy_saved_pct: float | None = None
    carbon_saved_kg: float | None = None
    latency_delta_ms: float | None = None
    timestamp: str


# ── Task API Schemas ─────────────────────────────────────────────────────────


class TaskCreateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=20000, description="User task prompt")
    category: TaskCategory | None = Field(default=None, description="Optional task category")
    quality_requirement: QualityRequirement | None = Field(
        default=None, description="Optional quality floor requirement"
    )
    routing_policy: RoutingPolicy | None = Field(
        default=None, description="Optional routing policy override"
    )
    run_baseline: bool = Field(
        default=False,
        description="Also execute the largest available model on the exact same task for fair baseline comparison.",
    )
    async_mode: bool = Field(
        default=False,
        description="If true, queue the task and return 202 immediately so clients can poll live status.",
    )
    max_escalations: int | None = Field(default=None, ge=0, le=5)


class BaselineComparison(BaseModel):
    baseline_type: str  # "measured_same_task"
    baseline_model: str
    adaptive_final_model: str
    adaptive_escalation_path: list[str]
    adaptive_energy_kwh: float | None = None
    baseline_energy_kwh: float | None = None
    energy_saved_kwh: float | None = None
    energy_saved_pct: float | None = None
    adaptive_carbon_kg: float | None = None
    baseline_carbon_kg: float | None = None
    carbon_saved_kg: float | None = None
    adaptive_latency_ms: float
    baseline_latency_ms: float
    latency_delta_ms: float
    adaptive_quality_score: float | None = None
    baseline_quality_score: float | None = None
    adaptive_quality_status: QualityStatus | None = None
    baseline_quality_status: QualityStatus | None = None
    adaptive_response_text: str | None = None
    baseline_response_text: str | None = None


class TaskResponse(BaseModel):
    task_id: str
    status: TaskStatus
    status_detail: str | None = None
    prompt: str
    category: TaskCategory
    category_inferred: bool
    quality_requirement: QualityRequirement
    routing_policy: RoutingPolicy
    complexity: ComplexityResult | None = None
    routing_decision: RoutingDecision | None = None
    initial_model: str | None = None
    final_model: str | None = None
    final_response: str | None = None
    escalated: bool = False
    escalation_count: int = 0
    escalation_reason: str | None = None
    total_latency_ms: float = 0.0
    total_queue_wait_ms: float = 0.0
    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    energy_kwh: float | None = None
    carbon_kg: float | None = None
    measurement_type: MeasurementType = MeasurementType.UNAVAILABLE
    measurement_method: str | None = None
    measurement_confidence: MeasurementConfidence = MeasurementConfidence.NONE
    quality_status: QualityStatus | None = None
    quality_score: float | None = None
    error_message: str | None = None
    attempts: list[ExecutionAttemptResponse] = Field(default_factory=list)
    baseline_attempt: ExecutionAttemptResponse | None = None
    baseline_comparison: BaselineComparison | None = None
    receipt: SustainabilityReceipt | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class TaskSummaryItem(BaseModel):
    task_id: str
    status: TaskStatus
    prompt_preview: str
    category: TaskCategory
    complexity_level: ComplexityLevel | None = None
    complexity_score: float | None = None
    routing_policy: RoutingPolicy
    initial_model: str | None = None
    final_model: str | None = None
    escalated: bool
    escalation_count: int
    total_latency_ms: float
    energy_kwh: float | None = None
    carbon_kg: float | None = None
    measurement_type: MeasurementType
    quality_status: QualityStatus | None = None
    quality_score: float | None = None
    has_measured_baseline: bool = False
    energy_saved_pct: float | None = None
    created_at: datetime
    completed_at: datetime | None = None


class HistoryResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[TaskSummaryItem]


# ── Metrics, Models & Health Schemas ─────────────────────────────────────────


class ModelPerformanceStat(BaseModel):
    model: str
    tier: str
    configured_tier: bool
    available: bool
    run_count: int
    accepted_count: int
    acceptance_rate: float | None = None
    avg_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    avg_energy_kwh: float | None = None
    avg_carbon_kg: float | None = None
    avg_quality_score: float | None = None
    avg_tokens_per_second: float | None = None
    total_energy_kwh: float | None = None
    total_carbon_kg: float | None = None


class EnergyTimeseriesPoint(BaseModel):
    task_id: str
    timestamp: str
    energy_kwh: float | None = None
    carbon_g: float | None = None
    baseline_energy_kwh: float | None = None
    latency_ms: float
    model: str | None = None
    complexity: str | None = None


class MetricsResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    total_tasks: int
    completed_tasks: int
    failed_tasks: int
    in_progress_tasks: int
    total_energy_kwh: float
    total_carbon_kg: float
    total_carbon_g: float
    avg_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    escalation_rate: float | None = None
    quality_success_rate: float | None = None
    measured_baseline_count: int
    paired_energy_saved_kwh: float | None = None
    paired_energy_saved_pct: float | None = None
    paired_carbon_saved_kg: float | None = None
    paired_avg_latency_delta_ms: float | None = None
    estimated_reference_savings_pct: float | None = None
    baseline_methodology_note: str
    measurement_breakdown: dict[str, int]
    complexity_distribution: dict[str, int]
    category_distribution: dict[str, int]
    model_stats: list[ModelPerformanceStat]
    timeseries: list[EnergyTimeseriesPoint]
    carbon_budget: dict[str, float | str]


class OllamaModelInfo(BaseModel):
    name: str
    size_bytes: int | None = None
    size_gb: float | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None
    family: str | None = None
    modified_at: str | None = None
    configured_tier: str | None = None


class ModelsResponse(BaseModel):
    ollama_reachable: bool
    ollama_base_url: str
    configured_tiers: dict[str, str]
    available_models: list[OllamaModelInfo]
    missing_configured_models: list[str]
    error: str | None = None


class HealthResponse(BaseModel):
    status: str  # "ok" | "degraded"
    app: str = "GreenAgent"
    version: str = "0.1.0"
    ollama_reachable: bool
    ollama_base_url: str
    ollama_models_count: int
    database_ok: bool
    codecarbon_available: bool
    codecarbon_mode: str
    carbon_intensity_g_per_kwh: float
    carbon_intensity_source: str
    configured_tiers: dict[str, str]
    missing_configured_models: list[str]
    notes: list[str] = Field(default_factory=list)


# ── Research Benchmark & Export Schemas ──────────────────────────────────────


class BenchmarkPromptItem(BaseModel):
    prompt_id: str
    prompt: str = Field(..., min_length=1, max_length=20000)
    category: TaskCategory
    expected_tier: ComplexityLevel | None = None
    quality_requirement: QualityRequirement = QualityRequirement.STANDARD
    expected_substrings: list[str] = Field(
        default_factory=list,
        description="Optional verifiable ground-truth cues checked for objective benchmark accuracy.",
    )


class BenchmarkSuiteInfo(BaseModel):
    suite_id: str
    name: str
    description: str
    prompt_count: int
    prompts: list[BenchmarkPromptItem]


class ExperimentCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    suite_id: str = Field(default="quick_3", description="Built-in suite id or 'custom'")
    policies: list[RoutingPolicy] = Field(
        default_factory=lambda: [
            RoutingPolicy.GREEN_ADAPTIVE,
            RoutingPolicy.COMPLEXITY_RULE,
            RoutingPolicy.CASCADE_SMALL,
        ],
        min_length=1,
    )
    custom_prompts: list[BenchmarkPromptItem] = Field(default_factory=list)
    quality_requirement: QualityRequirement | None = None
    max_escalations: int = Field(default=2, ge=0, le=5)
    async_mode: bool = Field(default=True)


class PolicyAggregateSummary(BaseModel):
    policy: RoutingPolicy
    label: str
    runs_completed: int
    runs_failed: int
    total_energy_kwh: float
    mean_energy_uwh: float | None = None
    std_energy_uwh: float | None = None
    total_carbon_mg: float
    mean_carbon_mg: float | None = None
    mean_latency_s: float | None = None
    median_latency_s: float | None = None
    p95_latency_s: float | None = None
    mean_quality_score: float | None = None
    std_quality_score: float | None = None
    acceptance_rate_pct: float | None = None
    escalation_rate_pct: float | None = None
    mean_output_tokens: float | None = None
    # Research-grade routing & sustainability efficiency metrics
    first_pass_acceptance_pct: float | None = None
    energy_per_accepted_uwh: float | None = None
    carbon_per_accepted_mg: float | None = None
    quality_energy_efficiency: float | None = None  # mean_quality / mean_energy_mWh (higher is better)
    wasted_escalation_energy_pct: float | None = None
    reference_policy: str | None = None
    paired_runs_vs_largest: int = 0
    energy_saved_vs_largest_pct: float | None = None
    carbon_saved_vs_largest_pct: float | None = None
    speedup_vs_largest_x: float | None = None
    quality_delta_vs_largest: float | None = None


class TierPolicyMetric(BaseModel):
    complexity_tier: str
    policy: str
    runs: int
    mean_energy_uwh: float | None = None
    mean_carbon_mg: float | None = None
    mean_latency_s: float | None = None
    mean_quality_score: float | None = None
    acceptance_rate_pct: float | None = None
    energy_saved_vs_largest_pct: float | None = None


class ParetoPoint(BaseModel):
    task_id: str
    prompt_id: str
    policy: str
    policy_label: str
    complexity_tier: str
    energy_uwh: float
    carbon_mg: float
    latency_s: float
    quality_score: float
    accepted: bool
    final_model: str
    escalated: bool


class ExperimentRowResult(BaseModel):
    prompt_id: str
    prompt_preview: str
    category: str
    expected_tier: str | None = None
    detected_complexity: str | None = None
    policy: str
    task_id: str
    status: str
    initial_model: str | None = None
    final_model: str | None = None
    escalated: bool
    escalation_count: int
    latency_ms: float
    energy_kwh: float | None = None
    energy_uwh: float | None = None
    carbon_mg: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    quality_score: float | None = None
    quality_status: str | None = None
    measurement_type: str
    measurement_method: str | None = None


class ExperimentSummaryItem(BaseModel):
    experiment_id: str
    name: str
    suite_id: str
    status: str
    policies: list[str]
    total_runs: int
    completed_runs: int
    failed_runs: int
    created_at: datetime
    completed_at: datetime | None = None


class ExperimentDetailResponse(BaseModel):
    experiment_id: str
    name: str
    suite_id: str
    status: str
    status_detail: str | None = None
    policies: list[str]
    total_runs: int
    completed_runs: int
    failed_runs: int
    environment: dict[str, Any] = Field(default_factory=dict)
    policy_summaries: list[PolicyAggregateSummary] = Field(default_factory=list)
    tier_breakdown: list[TierPolicyMetric] = Field(default_factory=list)
    pareto_points: list[ParetoPoint] = Field(default_factory=list)
    rows: list[ExperimentRowResult] = Field(default_factory=list)
    research_findings: list[str] = Field(default_factory=list)
    methodology_paragraph: str = ""
    latex_table: str = ""
    markdown_table: str = ""
    created_at: datetime
    completed_at: datetime | None = None
