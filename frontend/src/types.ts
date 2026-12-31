export type TaskCategory =
  | 'general'
  | 'summarization'
  | 'qa'
  | 'writing'
  | 'coding'
  | 'math'
  | 'reasoning'
  | 'analysis'

export type QualityRequirement = 'low' | 'standard' | 'high' | 'strict'
export type ComplexityLevel = 'low' | 'medium' | 'high'
export type RoutingPolicy =
  | 'green_adaptive'
  | 'complexity_rule'
  | 'cascade_small'
  | 'largest_baseline'
  | 'smallest_only'
export type TaskStatus =
  | 'queued'
  | 'classifying'
  | 'routing'
  | 'running'
  | 'evaluating'
  | 'escalating'
  | 'running_baseline'
  | 'completed'
  | 'failed'

export type MeasurementType = 'measured' | 'estimated' | 'unavailable'
export type MeasurementConfidence = 'high' | 'medium' | 'low' | 'none'
export type QualityStatus = 'accepted' | 'rejected' | 'max_escalation_reached' | 'error'

export interface ComplexityFeatures {
  prompt_chars: number
  prompt_words: number
  estimated_input_tokens: number
  sentence_count: number
  subtask_count: number
  code_signal_score: number
  math_signal_score: number
  reasoning_signal_score: number
  multi_step_signal_score: number
  category_weight: number
}

export interface ComplexityResult {
  score: number
  level: ComplexityLevel
  features: ComplexityFeatures
  explanation: string
  classifier_method: string
}

export interface RoutingConstraintSnapshot {
  policy: RoutingPolicy
  quality_floor: number
  p95_latency_slo_ms: number
  carbon_intensity_g_per_kwh: number
  carbon_budget_g_per_hour: number
  carbon_used_last_hour_g: number
  dual_multiplier_lambda: number
  note: string
}

export interface CandidateModelEvaluation {
  model: string
  tier: string
  available: boolean
  estimated_quality: number
  expected_energy_kwh: number
  expected_carbon_g: number
  expected_p95_latency_ms: number
  quality_constraint_met: boolean
  latency_constraint_met: boolean
  data_source: string
  objective_score: number | null
  skip_reason: string | null
}

export interface RoutingDecision {
  selected_model: string
  selected_tier: string
  routing_reason: string
  expected_quality: number
  expected_energy_kwh: number | null
  expected_carbon_kg: number | null
  expected_p95_latency_ms: number | null
  constraints: RoutingConstraintSnapshot
  candidates: CandidateModelEvaluation[]
}

export interface QualityCheckDetail {
  name: string
  passed: boolean
  score: number
  detail: string
}

export interface QualityEvaluation {
  accepted: boolean
  status: QualityStatus
  score: number
  threshold: number
  reason: string
  checks: QualityCheckDetail[]
  uncertainty_indicators: string[]
  limitations: string
}

export interface ExecutionAttemptResponse {
  id: number
  attempt_number: number
  is_baseline: boolean
  model: string
  tier: string
  routing_reason: string
  status: string
  response_text: string | null
  error_message: string | null
  latency_ms: number
  queue_wait_ms: number
  input_tokens: number | null
  output_tokens: number | null
  tokens_per_second: number | null
  energy_kwh: number | null
  carbon_kg: number | null
  measurement_type: MeasurementType
  measurement_method: string
  measurement_confidence: MeasurementConfidence
  measurement_limitations: string
  carbon_intensity_g_per_kwh: number | null
  quality_score: number | null
  quality_status: QualityStatus | null
  quality_reason: string | null
  quality_details: QualityEvaluation | null
  escalated_after: boolean
  escalation_reason: string | null
  created_at: string
}

export interface SustainabilityReceipt {
  task_id: string
  task_category: string
  complexity: string
  complexity_score: number
  routing_policy: string
  quality_requirement: string
  initial_model: string
  final_model: string
  escalated: boolean
  escalation_count: number
  escalation_path: string[]
  escalation_reason: string | null
  total_latency_ms: number
  total_queue_wait_ms: number
  total_input_tokens: number | null
  total_output_tokens: number | null
  energy_kwh: number | null
  carbon_kg: number | null
  carbon_g: number | null
  carbon_intensity_g_per_kwh: number
  carbon_intensity_source: string
  measurement_type: MeasurementType
  measurement_method: string
  measurement_confidence: MeasurementConfidence
  measurement_limitations: string
  quality_status: QualityStatus
  quality_score: number | null
  baseline_model: string | null
  baseline_type: string | null
  baseline_energy_kwh: number | null
  baseline_carbon_kg: number | null
  baseline_latency_ms: number | null
  energy_saved_kwh: number | null
  energy_saved_pct: number | null
  carbon_saved_kg: number | null
  latency_delta_ms: number | null
  timestamp: string
}

export interface BaselineComparison {
  baseline_type: string
  baseline_model: string
  adaptive_final_model: string
  adaptive_escalation_path: string[]
  adaptive_energy_kwh: number | null
  baseline_energy_kwh: number | null
  energy_saved_kwh: number | null
  energy_saved_pct: number | null
  adaptive_carbon_kg: number | null
  baseline_carbon_kg: number | null
  carbon_saved_kg: number | null
  adaptive_latency_ms: number
  baseline_latency_ms: number
  latency_delta_ms: number
  adaptive_quality_score: number | null
  baseline_quality_score: number | null
  adaptive_quality_status: QualityStatus | null
  baseline_quality_status: QualityStatus | null
  adaptive_response_text: string | null
  baseline_response_text: string | null
}

export interface TaskResponse {
  task_id: string
  status: TaskStatus
  status_detail: string | null
  prompt: string
  category: TaskCategory
  category_inferred: boolean
  quality_requirement: QualityRequirement
  routing_policy: RoutingPolicy
  complexity: ComplexityResult | null
  routing_decision: RoutingDecision | null
  initial_model: string | null
  final_model: string | null
  final_response: string | null
  escalated: boolean
  escalation_count: number
  escalation_reason: string | null
  total_latency_ms: number
  total_queue_wait_ms: number
  total_input_tokens: number | null
  total_output_tokens: number | null
  energy_kwh: number | null
  carbon_kg: number | null
  measurement_type: MeasurementType
  measurement_method: string | null
  measurement_confidence: MeasurementConfidence
  quality_status: QualityStatus | null
  quality_score: number | null
  error_message: string | null
  attempts: ExecutionAttemptResponse[]
  baseline_attempt: ExecutionAttemptResponse | null
  baseline_comparison: BaselineComparison | null
  receipt: SustainabilityReceipt | null
  created_at: string
  updated_at: string
  completed_at: string | null
}

export interface TaskSummaryItem {
  task_id: string
  status: TaskStatus
  prompt_preview: string
  category: TaskCategory
  complexity_level: ComplexityLevel | null
  complexity_score: number | null
  routing_policy: RoutingPolicy
  initial_model: string | null
  final_model: string | null
  escalated: boolean
  escalation_count: number
  total_latency_ms: number
  energy_kwh: number | null
  carbon_kg: number | null
  measurement_type: MeasurementType
  quality_status: QualityStatus | null
  quality_score: number | null
  has_measured_baseline: boolean
  energy_saved_pct: number | null
  created_at: string
  completed_at: string | null
}

export interface HistoryResponse {
  total: number
  limit: number
  offset: number
  items: TaskSummaryItem[]
}

export interface ModelPerformanceStat {
  model: string
  tier: string
  configured_tier: boolean
  available: boolean
  run_count: number
  accepted_count: number
  acceptance_rate: number | null
  avg_latency_ms: number | null
  p95_latency_ms: number | null
  avg_energy_kwh: number | null
  avg_carbon_kg: number | null
  avg_quality_score: number | null
  avg_tokens_per_second: number | null
  total_energy_kwh: number | null
  total_carbon_kg: number | null
}

export interface EnergyTimeseriesPoint {
  task_id: string
  timestamp: string
  energy_kwh: number | null
  carbon_g: number | null
  baseline_energy_kwh: number | null
  latency_ms: number
  model: string | null
  complexity: string | null
}

export interface MetricsResponse {
  total_tasks: number
  completed_tasks: number
  failed_tasks: number
  in_progress_tasks: number
  total_energy_kwh: number
  total_carbon_kg: number
  total_carbon_g: number
  avg_latency_ms: number | null
  p95_latency_ms: number | null
  escalation_rate: number | null
  quality_success_rate: number | null
  measured_baseline_count: number
  paired_energy_saved_kwh: number | null
  paired_energy_saved_pct: number | null
  paired_carbon_saved_kg: number | null
  paired_avg_latency_delta_ms: number | null
  estimated_reference_savings_pct: number | null
  baseline_methodology_note: string
  measurement_breakdown: Record<string, number>
  complexity_distribution: Record<string, number>
  category_distribution: Record<string, number>
  model_stats: ModelPerformanceStat[]
  timeseries: EnergyTimeseriesPoint[]
  carbon_budget: {
    budget_g_per_hour: number
    used_last_hour_g: number
    utilization_pct: number
    dual_lambda: number
    note: string
  }
}

export interface OllamaModelInfo {
  name: string
  size_bytes: number | null
  size_gb: number | null
  parameter_size: string | null
  quantization_level: string | null
  family: string | null
  modified_at: string | null
  configured_tier: string | null
}

export interface ModelsResponse {
  ollama_reachable: boolean
  ollama_base_url: string
  configured_tiers: Record<string, string>
  available_models: OllamaModelInfo[]
  missing_configured_models: string[]
  error: string | null
}

export interface HealthResponse {
  status: string
  app: string
  version: string
  ollama_reachable: boolean
  ollama_base_url: string
  ollama_models_count: number
  database_ok: boolean
  codecarbon_available: boolean
  codecarbon_mode: string
  carbon_intensity_g_per_kwh: number
  carbon_intensity_source: string
  configured_tiers: Record<string, string>
  missing_configured_models: string[]
  notes: string[]
}

export interface TaskCreatePayload {
  prompt: string
  category?: TaskCategory | null
  quality_requirement?: QualityRequirement
  routing_policy?: RoutingPolicy
  run_baseline?: boolean
  async_mode?: boolean
  max_escalations?: number
}

export interface BenchmarkPromptItem {
  prompt_id: string
  prompt: string
  category: TaskCategory
  expected_tier: ComplexityLevel | null
  quality_requirement: QualityRequirement
  expected_substrings?: string[]
}

export interface BenchmarkSuiteInfo {
  suite_id: string
  name: string
  description: string
  prompt_count: number
  prompts: BenchmarkPromptItem[]
}

export interface PolicyAggregateSummary {
  policy: RoutingPolicy
  label: string
  runs_completed: number
  runs_failed: number
  total_energy_kwh: number
  mean_energy_uwh: number | null
  std_energy_uwh: number | null
  total_carbon_mg: number
  mean_carbon_mg: number | null
  mean_latency_s: number | null
  median_latency_s: number | null
  p95_latency_s: number | null
  mean_quality_score: number | null
  std_quality_score: number | null
  acceptance_rate_pct: number | null
  escalation_rate_pct: number | null
  mean_output_tokens: number | null
  first_pass_acceptance_pct: number | null
  energy_per_accepted_uwh: number | null
  carbon_per_accepted_mg: number | null
  quality_energy_efficiency: number | null
  wasted_escalation_energy_pct: number | null
  reference_policy: string | null
  paired_runs_vs_largest: number
  energy_saved_vs_largest_pct: number | null
  carbon_saved_vs_largest_pct: number | null
  speedup_vs_largest_x: number | null
  quality_delta_vs_largest: number | null
}

export interface TierPolicyMetric {
  complexity_tier: string
  policy: string
  runs: number
  mean_energy_uwh: number | null
  mean_carbon_mg: number | null
  mean_latency_s: number | null
  mean_quality_score: number | null
  acceptance_rate_pct: number | null
  energy_saved_vs_largest_pct: number | null
}

export interface ParetoPoint {
  task_id: string
  prompt_id: string
  policy: string
  policy_label: string
  complexity_tier: string
  energy_uwh: number
  carbon_mg: number
  latency_s: number
  quality_score: number
  accepted: boolean
  final_model: string
  escalated: boolean
}

export interface ExperimentRowResult {
  prompt_id: string
  prompt_preview: string
  category: string
  expected_tier: string | null
  detected_complexity: string | null
  policy: string
  task_id: string
  status: string
  initial_model: string | null
  final_model: string | null
  escalated: boolean
  escalation_count: number
  latency_ms: number
  energy_kwh: number | null
  energy_uwh: number | null
  carbon_mg: number | null
  input_tokens: number | null
  output_tokens: number | null
  quality_score: number | null
  quality_status: string | null
  measurement_type: string
  measurement_method: string | null
}

export interface ExperimentSummaryItem {
  experiment_id: string
  name: string
  suite_id: string
  status: string
  policies: string[]
  total_runs: number
  completed_runs: number
  failed_runs: number
  created_at: string
  completed_at: string | null
}

export interface ExperimentDetailResponse {
  experiment_id: string
  name: string
  suite_id: string
  status: string
  status_detail: string | null
  policies: string[]
  total_runs: number
  completed_runs: number
  failed_runs: number
  environment: Record<string, unknown>
  policy_summaries: PolicyAggregateSummary[]
  tier_breakdown: TierPolicyMetric[]
  pareto_points: ParetoPoint[]
  rows: ExperimentRowResult[]
  research_findings: string[]
  methodology_paragraph: string
  latex_table: string
  markdown_table: string
  created_at: string
  completed_at: string | null
}

export interface ExperimentCreatePayload {
  name: string
  suite_id: string
  policies: RoutingPolicy[]
  async_mode?: boolean
  max_escalations?: number
}
