import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Copy,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  Leaf,
  Loader2,
  Play,
  Target,
  TrendingUp,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { API_BASE_URL } from '../api'
import { EcoLoader } from './EcoLoader'
import { ExportableCard } from './ExportableCard'

interface EvalProblemInfo {
  problem_id: string
  domain: 'math' | 'coding' | 'mcq'
  difficulty: 'easy' | 'medium' | 'hard'
  prompt: string
  description: string
  grader_label: string
}

interface EvalSuiteInfo {
  suite_id: string
  name: string
  description: string
  problem_count: number
  problems: EvalProblemInfo[]
}

interface EvalMatrixSummary {
  matrix_id: string
  name: string
  suite_id: string
  status: string
  models: string[]
  total_cells: number
  completed_cells: number
  failed_cells: number
  created_at: string
}

interface ModelOverviewRow {
  model: string
  scale_b: number
  n: number
  accuracy_pct: number | null
  ci_95_low: number | null
  ci_95_high: number | null
  mean_energy_uwh: number | null
  mean_carbon_mg: number | null
  mean_latency_s: number | null
  domain_accuracy: Record<string, number>
}

interface PolicyReplayRow {
  policy: string
  label: string
  n: number
  accuracy_pct: number
  ci_95_low: number | null
  ci_95_high: number | null
  mean_energy_uwh: number
  mean_carbon_mg: number
  mean_latency_s: number
  p95_latency_s: number | null
  optimal_hit_rate_pct: number
  over_routing_rate_pct: number
  under_routing_rate_pct: number
  escalation_rate_pct: number
  energy_saved_vs_largest_pct?: number
  speedup_vs_largest_x?: number
  accuracy_retention_pct?: number
  oracle_energy_ratio?: number
}

interface MatrixAnalysis {
  matrix_id: string
  name: string
  suite_id: string
  status: string
  status_detail: string | null
  models: string[]
  total_cells: number
  completed_cells: number
  failed_cells: number
  complete_problem_count: number
  quality_threshold: number
  grid_intensity_g_per_kwh: number
  model_overview: ModelOverviewRow[]
  policies: PolicyReplayRow[]
  sweep_curve: Array<{
    threshold: number
    direct_accuracy_pct: number
    direct_energy_uwh: number
    escalated_accuracy_pct: number
    escalated_energy_uwh: number
  }>
  grid_sensitivity: Array<{
    iso: string
    label: string
    g_per_kwh: number
    oracle_mg: number
    green_direct_mg: number
    green_esc_mg: number
    complexity_rule_mg: number
    cascade_small_mg: number
    largest_mg: number
  }>
  heatmap_rows: Array<{
    problem_id: string
    domain: string
    difficulty: string
    prompt: string
    grader_label: string
    oracle_model: string | null
    cells: Record<
      string,
      {
        correct: boolean
        energy_uwh: number | null
        latency_s: number
        grader_detail: string | null
        response_text: string | null
      } | null
    >
  }>
  findings: string[]
  methodology_paragraph: string
  latex_table: string
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API_BASE_URL}${url}`, { headers: { 'Content-Type': 'application/json' }, ...init })
  if (!r.ok) {
    let msg = `HTTP ${r.status}`
    try {
      const d = await r.json()
      if (d?.detail) msg = String(d.detail)
    } catch {
      // ignore
    }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

export function OracleEvalPanel({ disabled }: { disabled?: boolean }) {
  const [suites, setSuites] = useState<EvalSuiteInfo[]>([])
  const [matrices, setMatrices] = useState<EvalMatrixSummary[]>([])
  const [active, setActive] = useState<MatrixAnalysis | null>(null)
  const [suiteId, setSuiteId] = useState('quick_12')
  const [matrixName, setMatrixName] = useState('GreenAgent Carbon Lab')
  const [threshold, setThreshold] = useState(0.65)
  const [showProblems, setShowProblems] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [launching, setLaunching] = useState(false)
  const [loadingInitial, setLoadingInitial] = useState(true)
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const [inspected, setInspected] = useState<{
    problemId: string
    model: string
    correct: boolean
    detail: string | null
    response: string | null
  } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const pollRef = useRef<number | null>(null)

  const loadInitial = useCallback(async () => {
    try {
      const [sList, mList] = await Promise.all([
        fetchJson<EvalSuiteInfo[]>('/api/eval/suites'),
        fetchJson<EvalMatrixSummary[]>('/api/eval/matrices'),
      ])
      setSuites(sList)
      setMatrices(mList)
      if (!active && mList.length > 0) {
        const det = await fetchJson<MatrixAnalysis>(
          `/api/eval/matrices/${mList[0].matrix_id}?threshold=${threshold}`,
        )
        setActive(det)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load benchmark suites.')
    } finally {
      setLoadingInitial(false)
    }
  }, [active, threshold])

  useEffect(() => {
    loadInitial()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (pollRef.current) {
      window.clearTimeout(pollRef.current)
      pollRef.current = null
    }
    if (!active || ['completed', 'failed'].includes(active.status)) return
    pollRef.current = window.setTimeout(async () => {
      try {
        const updated = await fetchJson<MatrixAnalysis>(
          `/api/eval/matrices/${active.matrix_id}?threshold=${threshold}`,
        )
        setActive(updated)
        if (['completed', 'failed'].includes(updated.status)) {
          setMatrices(await fetchJson<EvalMatrixSummary[]>('/api/eval/matrices'))
        }
      } catch (e) {
        console.error(e)
      }
    }, 1800)
    return () => {
      if (pollRef.current) window.clearTimeout(pollRef.current)
    }
  }, [active, threshold])

  const handleThresholdChange = async (val: number) => {
    setThreshold(val)
    if (!active) return
    try {
      const det = await fetchJson<MatrixAnalysis>(
        `/api/eval/matrices/${active.matrix_id}?threshold=${val}`,
      )
      setActive(det)
    } catch (e) {
      console.error(e)
    }
  }

  const handleLaunch = async () => {
    if (launching || disabled) return
    setLaunching(true)
    setError(null)
    try {
      const created = await fetchJson<MatrixAnalysis>('/api/eval/matrices', {
        method: 'POST',
        body: JSON.stringify({ name: matrixName.trim() || 'Carbon Lab', suite_id: suiteId, async_mode: true }),
      })
      setActive(created)
      setMatrices(await fetchJson<EvalMatrixSummary[]>('/api/eval/matrices'))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start benchmark.')
    } finally {
      setLaunching(false)
    }
  }

  const selectMatrix = async (id: string) => {
    try {
      const det = await fetchJson<MatrixAnalysis>(`/api/eval/matrices/${id}?threshold=${threshold}`)
      setActive(det)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load benchmark.')
    }
  }

  const copyText = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text)
    setCopiedKey(key)
    window.setTimeout(() => setCopiedKey(null), 1800)
  }

  const selectedSuite = suites.find((s) => s.suite_id === suiteId)
  const isRunning = active && !['completed', 'failed'].includes(active.status)
  const pct =
    active && active.total_cells > 0
      ? Math.round(((active.completed_cells + active.failed_cells) / active.total_cells) * 100)
      : 0

  const gaDirect = active?.policies.find((p) => p.policy === 'green_adaptive' && p.label.toLowerCase().includes('direct'))
  const gaRetry = active?.policies.find((p) => p.policy === 'green_adaptive' && !p.label.toLowerCase().includes('direct'))
  const largest = active?.policies.find((p) => p.policy === 'largest_baseline')
  const accDelta = gaDirect && largest ? gaDirect.accuracy_pct - largest.accuracy_pct : 0
  const retryDelta = gaRetry && largest ? gaRetry.accuracy_pct - largest.accuracy_pct : 0

  const routingBreakdownData = (active?.policies ?? [])
    .filter((p) => !['oracle', 'smallest_only', 'largest_baseline'].includes(p.policy) && p.n > 0)
    .map((p) => ({
      name: p.label,
      'Right Model': p.optimal_hit_rate_pct,
      'Too Big (Wasted)': p.over_routing_rate_pct,
      'Too Small (Failed)': p.under_routing_rate_pct,
    }))

  if (loadingInitial && !active) {
    return (
      <EcoLoader
        label="Loading Carbon Lab…"
        sublabel="Fetching benchmark suites and exact pass/fail results"
      />
    )
  }

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-xl border border-[#B84434]/30 bg-[#FBECEB] px-4 py-3 text-xs text-[#812A21]">
          <strong>Error:</strong> {error}
        </div>
      )}

      {/* Simple Benchmark Launcher */}
      <div className="prism-surface p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#E6F5EE] text-[#0E7A56] ring-1 ring-[#0E7A56]/20">
              <Target className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-display text-base font-bold tracking-[-0.015em] text-[#0B2A22]">
                Carbon Lab — Exact Pass/Fail Comparison
              </h2>
              <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-[#4C665E]">
                Tests each model once on real Math, Python unit-test Coding, and Reasoning questions — then shows how much <strong>better, greener, and faster</strong> GreenAgent is than always using the biggest model.
              </p>
            </div>
          </div>

          {matrices.length > 0 && (
            <div className="w-full shrink-0 lg:w-72">
              <label className="mb-1 block font-mono text-[10px] font-semibold uppercase tracking-wider text-[#4C665E]">
                Saved Run
              </label>
              <select
                value={active?.matrix_id ?? ''}
                onChange={(e) => selectMatrix(e.target.value)}
                className="h-[38px] w-full rounded-xl border border-[#0B2A22]/15 bg-[#F3F7F4] px-3 text-xs font-medium text-[#0B2A22] transition focus:border-[#0E7A56] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0E7A56]/20"
              >
                {matrices.map((m) => (
                  <option key={m.matrix_id} value={m.matrix_id}>
                    {m.name.replace(/oracle/gi, 'Benchmark')} ({m.completed_cells}/{m.total_cells} · {m.status})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Active Run ID & Status Strip */}
        {active && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#0B2A22]/10 bg-[#F3F7F4] px-3.5 py-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-2.5">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide ${
                  active.status === 'completed'
                    ? 'bg-[#E6F5EE] text-[#0E7A56] ring-1 ring-[#0E7A56]/25'
                    : active.status === 'failed'
                      ? 'bg-[#FBECEB] text-[#B84434] ring-1 ring-[#B84434]/25'
                      : 'bg-[#EAF4F8] text-[#1A6B8A] ring-1 ring-[#1A6B8A]/25'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    active.status === 'completed'
                      ? 'bg-[#1FB881]'
                      : active.status === 'failed'
                        ? 'bg-[#B84434]'
                        : 'animate-living-dot bg-[#1A6B8A]'
                  }`}
                />
                {active.status}
              </span>
              <span className="font-mono text-[10.5px] font-semibold uppercase tracking-wide text-[#4C665E]">
                Run ID
              </span>
              <code className="select-all rounded-md bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-[#0B2A22] ring-1 ring-[#0B2A22]/10">
                {active.matrix_id}
              </code>
              <button
                type="button"
                onClick={() => copyText('run-id', active.matrix_id)}
                className="inline-flex items-center gap-1 rounded-lg border border-[#0B2A22]/15 bg-white px-2 py-0.5 font-mono text-[10px] font-medium text-[#0B2A22] transition hover:border-[#0E7A56]/40 hover:bg-[#E6F5EE] hover:text-[#0E7A56]"
              >
                {copiedKey === 'run-id' ? <Check className="h-3 w-3 text-[#0E7A56]" /> : <Copy className="h-3 w-3" />}
                {copiedKey === 'run-id' ? 'Copied' : 'Copy'}
              </button>
            </div>
            <span className="font-mono text-[11px] font-medium text-[#4C665E] receipt-mono">
              {active.completed_cells}/{active.total_cells} checks
              {active.failed_cells > 0 ? ` · ${active.failed_cells} failed` : ''}
            </span>
          </div>
        )}

        <div className="mt-4 grid grid-cols-1 items-start gap-3 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-[#2D3E38]">Run Name</label>
            <input
              type="text"
              spellCheck={false}
              value={matrixName}
              onChange={(e) => setMatrixName(e.target.value)}
              className="h-[38px] w-full rounded-xl border border-[#0B2A22]/15 bg-white px-3.5 text-xs font-medium text-[#0B2A22] transition focus:border-[#0E7A56] focus:outline-none focus:ring-2 focus:ring-[#0E7A56]/20"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-[#2D3E38]">Question Set</label>
            <select
              value={suiteId}
              onChange={(e) => setSuiteId(e.target.value)}
              className="h-[38px] w-full rounded-xl border border-[#0B2A22]/15 bg-white px-3 text-xs font-medium text-[#0B2A22] transition focus:border-[#0E7A56] focus:outline-none focus:ring-2 focus:ring-[#0E7A56]/20"
            >
              {suites.map((s) => (
                <option key={s.suite_id} value={s.suite_id}>
                  {s.name.replace('Matrix', 'Set')}
                </option>
              ))}
            </select>
            {selectedSuite && (
              <p className="mt-1.5 text-[10.5px] leading-snug text-[#4C665E]">{selectedSuite.description}</p>
            )}
          </div>
          <div>
            <label className="mb-1 hidden text-[11px] font-semibold md:block" aria-hidden="true">
              &nbsp;
            </label>
            <button
              onClick={handleLaunch}
              disabled={launching || disabled || Boolean(isRunning)}
              className="inline-flex h-[38px] w-full items-center justify-center gap-2 rounded-xl bg-[#0E7A56] px-4 text-xs font-semibold text-white shadow-sm transition hover:bg-[#0B2A22] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {launching || isRunning ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  {isRunning ? `Running (${pct}%)...` : 'Starting...'}
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  Run Benchmark ({(selectedSuite?.problem_count ?? 12) * 3} checks)
                </>
              )}
            </button>
          </div>
        </div>

        {/* Open Question Viewer */}
        {selectedSuite && (
          <div className="mt-4 border-t border-[#0B2A22]/10 pt-3">
            <button
              type="button"
              onClick={() => setShowProblems((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#F3F7F4] px-3 py-1.5 text-xs font-semibold text-[#2D3E38] transition hover:bg-[#E6F5EE] hover:text-[#0E7A56]"
            >
              <Eye className="h-3.5 w-3.5 text-[#0E7A56]" />
              {showProblems ? 'Hide' : 'View'} Questions ({selectedSuite.problems.length})
              {showProblems ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            {showProblems && (
              <div className="mt-3 grid max-h-96 grid-cols-1 gap-2.5 overflow-y-auto pr-1 md:grid-cols-2 lg:grid-cols-3">
                {selectedSuite.problems.map((p) => (
                  <div key={p.problem_id} className="rounded-xl border border-[#0B2A22]/10 bg-[#F3F7F4] p-3 text-[11px]">
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-mono font-semibold text-[#0B2A22]">{p.problem_id}</span>
                      <div className="flex gap-1">
                        <span className={`rounded-full px-1.5 py-0.5 text-[9px] font-semibold uppercase ${
                          p.difficulty === 'hard' ? 'bg-rose-100 text-[#812A21]' : p.difficulty === 'medium' ? 'bg-amber-100 text-[#7B4B0E]' : 'bg-[#E6F5EE] text-[#0B2A22]'
                        }`}>
                          {p.difficulty}
                        </span>
                        <span className="rounded-full bg-white px-1.5 py-0.5 text-[9px] font-medium uppercase text-[#2D3E38] ring-1 ring-[#0B2A22]/10">
                          {p.domain}
                        </span>
                      </div>
                    </div>
                    <p className="mt-1.5 whitespace-pre-wrap text-[10.5px] leading-relaxed text-[#2D3E38]">{p.prompt}</p>
                    <div className="mt-2 border-t border-[#0B2A22]/10 pt-1.5 text-[9.5px] font-medium text-[#0E7A56]">Check: {p.grader_label}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {isRunning && active && (
          <div className="mt-4 rounded-xl border border-[#1A6B8A]/25 bg-[#EAF4F8] p-3">
            <div className="flex justify-between text-xs font-medium text-[#0B2A22]">
              <span>{active.status_detail ?? 'Running benchmark...'}</span>
              <span className="receipt-mono">
                {active.completed_cells + active.failed_cells}/{active.total_cells} ({pct}%)
              </span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden  bg-sky-100">
              <div className="h-full  bg-sky-600 transition-all" style={{ width: `${pct}%` }} />
            </div>
          </div>
        )}
      </div>

      {/* Results */}
      {active && active.complete_problem_count > 0 ? (
        <>
          {/* 3-Second Plain-English Summary Cards */}
          {gaDirect && largest && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className=" border border-[#0B2A22]/10 bg-[#E6F5EE] p-4 ">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-[#0B2A22]">More Accurate Than 7B</span>
                  <TrendingUp className="h-4 w-4 text-[#0B2A22]" />
                </div>
                <div className="receipt-mono mt-1.5 text-2xl font-bold text-[#0B2A22]">
                  {gaDirect.accuracy_pct.toFixed(1)}%
                  {gaRetry && <span className="ml-2 text-sm font-semibold text-[#0B2A22]">→ {gaRetry.accuracy_pct.toFixed(1)}% w/ retry</span>}
                </div>
                <p className="mt-1 text-xs text-[#2D3E38]">
                  Always using the biggest model only got <strong>{largest.accuracy_pct.toFixed(1)}%</strong>{' '}
                  ({accDelta >= 0 ? `+${accDelta.toFixed(1)}` : accDelta.toFixed(1)} pts direct
                  {gaRetry ? `, ${retryDelta >= 0 ? `+${retryDelta.toFixed(1)}` : retryDelta.toFixed(1)} pts w/ retry` : ''}).
                </p>
              </div>

              <div className=" border border-teal-200 bg-teal-50/60 p-4 ">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-teal-800">Energy Saved vs 7B</span>
                  <Leaf className="h-4 w-4 text-teal-600" />
                </div>
                <div className="receipt-mono mt-1.5 text-2xl font-bold text-[#0B2A22]">
                  {gaDirect.energy_saved_vs_largest_pct !== undefined
                    ? `${gaDirect.energy_saved_vs_largest_pct > 0 ? '+' : ''}${gaDirect.energy_saved_vs_largest_pct.toFixed(1)}%`
                    : '—'}
                </div>
                <p className="mt-1 text-xs text-[#2D3E38]">
                  <strong>{gaDirect.mean_energy_uwh.toFixed(0)} µWh</strong> per task instead of{' '}
                  <strong>{largest.mean_energy_uwh.toFixed(0)} µWh</strong> (lower is greener).
                </p>
              </div>

              <div className=" border border-sky-200 bg-sky-50/60 p-4 ">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-sky-800">Faster Than 7B</span>
                  <Clock className="h-4 w-4 text-sky-600" />
                </div>
                <div className="receipt-mono mt-1.5 text-2xl font-bold text-[#0B2A22]">
                  {gaDirect.speedup_vs_largest_x?.toFixed(2) ?? '—'}× faster
                </div>
                <p className="mt-1 text-xs text-[#2D3E38]">
                  <strong>{gaDirect.mean_latency_s.toFixed(1)} s</strong> per task instead of{' '}
                  <strong>{largest.mean_latency_s.toFixed(1)} s</strong> on average.
                </p>
              </div>
            </div>
          )}

          {/* 1. Each Model on Its Own (WHY routing beats the biggest model!) */}
          <ExportableCard
            title="Why One Model Isn't Enough (Each Model Tested Alone)"
            subtitle={`Exact pass/fail score across ${active.complete_problem_count} questions. Notice how different sizes shine at different topics — which is why smart routing beats always using the biggest model!`}
            filename={`greenagent_models_${active.matrix_id.slice(0, 8)}`}
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#0B2A22]/10 text-[11px] font-semibold text-[#2D3E38]">
                    <th className="py-2 pr-3">Model</th>
                    <th className="py-2 pr-3">Overall Correct</th>
                    <th className="py-2 pr-3">Math</th>
                    <th className="py-2 pr-3">Coding (Tests)</th>
                    <th className="py-2 pr-3">Reasoning (MCQ)</th>
                    <th className="py-2 pr-3">Energy / Task</th>
                    <th className="py-2">Time / Task</th>
                  </tr>
                </thead>
                <tbody className="receipt-mono">
                  {active.model_overview.map((m) => (
                    <tr key={m.model} className="border-b border-[#0B2A22]/[0.08] last:border-0">
                      <td className="py-2.5 pr-3 font-mono font-semibold text-[#0B2A22]">{m.model}</td>
                      <td className="py-2.5 pr-3 font-semibold text-[#0B2A22]">{m.accuracy_pct?.toFixed(1)}%</td>
                      <td className={`py-2.5 pr-3 font-semibold ${(m.domain_accuracy.math ?? 0) >= 75 ? 'text-[#0B2A22]' : 'text-[#2D3E38]'}`}>
                        {m.domain_accuracy.math !== undefined ? `${m.domain_accuracy.math}%` : '—'}
                      </td>
                      <td className={`py-2.5 pr-3 font-semibold ${(m.domain_accuracy.coding ?? 0) >= 75 ? 'text-[#0B2A22]' : 'text-[#2D3E38]'}`}>
                        {m.domain_accuracy.coding !== undefined ? `${m.domain_accuracy.coding}%` : '—'}
                      </td>
                      <td className={`py-2.5 pr-3 font-semibold ${(m.domain_accuracy.mcq ?? 0) >= 75 ? 'text-[#0B2A22]' : 'text-[#2D3E38]'}`}>
                        {m.domain_accuracy.mcq !== undefined ? `${m.domain_accuracy.mcq}%` : '—'}
                      </td>
                      <td className="py-2.5 pr-3">{m.mean_energy_uwh?.toFixed(0)} µWh</td>
                      <td className="py-2.5">{m.mean_latency_s?.toFixed(1)} s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ExportableCard>

          {/* 2. Simple Strategy Comparison Table */}
          <ExportableCard
            title="Strategy Comparison (Simple View)"
            subtitle={`Tested on the exact same ${active.complete_problem_count} questions. Higher Correct % and higher Saved % are better.`}
            filename={`greenagent_comparison_${active.matrix_id.slice(0, 8)}`}
            extraActions={
              <>
                <a
                  href={`${API_BASE_URL}/api/eval/matrices/${active.matrix_id}/export?format=csv`}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#0B2A22]/15 bg-white/85 px-2.5 py-1.5 text-[11px] font-medium text-[#2D3E38] hover:bg-[#F3F7F4]"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-[#0B2A22]" />
                  CSV
                </a>
                <a
                  href={`${API_BASE_URL}/api/eval/matrices/${active.matrix_id}/export?format=latex&threshold=${threshold}`}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#0B2A22]/15 bg-white/85 px-2.5 py-1.5 text-[11px] font-medium text-[#2D3E38] hover:bg-[#F3F7F4]"
                >
                  <Download className="h-3.5 w-3.5 text-sky-600" />
                  LaTeX
                </a>
                <a
                  href={`${API_BASE_URL}/api/eval/matrices/${active.matrix_id}/export?format=json&threshold=${threshold}`}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#0B2A22]/15 bg-white/85 px-2.5 py-1.5 text-[11px] font-medium text-[#2D3E38] hover:bg-[#F3F7F4]"
                >
                  <FileText className="h-3.5 w-3.5 text-[#2D3E38]" />
                  JSON
                </a>
              </>
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#0B2A22]/10 text-[11px] font-semibold text-[#2D3E38]">
                    <th className="py-2 pr-3">Strategy</th>
                    <th className="py-2 pr-3">Correct (%)</th>
                    <th className="py-2 pr-3">Energy / Task</th>
                    <th className="py-2 pr-3">Saved vs 7B</th>
                    <th className="py-2 pr-3">Time / Task</th>
                    <th className="py-2">Speed vs 7B</th>
                  </tr>
                </thead>
                <tbody className="receipt-mono">
                  {active.policies.map((p) => {
                    const isGreen = p.policy === 'green_adaptive'
                    const isBest = p.policy === 'oracle'
                    return (
                      <tr
                        key={p.label}
                        className={`border-b border-[#0B2A22]/[0.08] last:border-0 ${
                          isBest ? 'bg-[#FBF0EB]/70' : isGreen ? 'bg-[#E6F5EE]' : ''
                        }`}
                      >
                        <td className="py-2.5 pr-3 font-sans font-semibold text-[#0B2A22]">
                          {p.label.replace('Optimal Bound (Best-Possible)', 'Best Possible (Theoretical)').replace('GreenAgent (LOO-CV, Direct)', 'GreenAgent (Smart Direct)').replace('GreenAgent (LOO-CV + Escalation)', 'GreenAgent (+ Retry on Fail)').replace('Complexity Rule (L/M/H + Esc.)', 'Static Rules (L/M/H + Retry)').replace('Cascade-from-Small (FrugalGPT)', 'Try Small First (+ Retry)').replace('Always-Largest (Upper Ref.)', 'Always Largest').replace('Smallest-Only (Lower Ref.)', 'Always Smallest')}
                          {isGreen && (
                            <span className="ml-1.5 rounded bg-[#E6F5EE] px-1.5 py-0.5 text-[9px] font-semibold text-[#0B2A22]">
                              ours
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 pr-3 font-semibold text-[#0B2A22]">
                          {p.accuracy_pct.toFixed(1)}%
                        </td>
                        <td className="py-2.5 pr-3">{p.mean_energy_uwh.toFixed(0)} µWh</td>
                        <td className={`py-2.5 pr-3 font-semibold ${(p.energy_saved_vs_largest_pct ?? 0) >= 0 ? 'text-[#0B2A22]' : 'text-[#B84434]'}`}>
                          {p.energy_saved_vs_largest_pct !== undefined
                            ? `${p.energy_saved_vs_largest_pct > 0 ? '+' : ''}${p.energy_saved_vs_largest_pct.toFixed(1)}%`
                            : '—'}
                        </td>
                        <td className="py-2.5 pr-3">{p.mean_latency_s.toFixed(1)} s</td>
                        <td className="py-2.5">{p.speedup_vs_largest_x?.toFixed(2) ?? '—'}×</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <p className="mt-2.5 text-[10px] text-[#4C665E]">
              <strong>Note:</strong> <em>Best Possible (Theoretical)</em> shows the smallest model that got each question right in hindsight — no real system can beat it. Every other row is a real strategy tested fairly without peeking at answers.
            </p>
          </ExportableCard>

          {/* 3. Interactive Question-by-Question Answer Grid */}
          <ExportableCard
            title={`Question-by-Question Results (${active.heatmap_rows.length} questions)`}
            subtitle="Green = Correct, Red = Wrong, with measured energy (µWh). ★ = smallest model that got it right. Click any cell to read the answer."
            filename={`greenagent_results_grid_${active.matrix_id.slice(0, 8)}`}
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#0B2A22]/10 text-[11px] font-semibold text-[#2D3E38]">
                    <th className="py-2 pr-3">Question</th>
                    <th className="py-2 pr-3">Topic / Level</th>
                    {active.models.map((m) => (
                      <th key={m} className="px-2 py-2 text-center font-mono">{m}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {active.heatmap_rows.map((row) => (
                    <tr key={row.problem_id} className="border-b border-[#0B2A22]/[0.08] last:border-0">
                      <td className="py-1.5 pr-3 font-mono font-medium text-[#0B2A22]">{row.problem_id}</td>
                      <td className="py-1.5 pr-3 text-[11px] text-[#2D3E38]">
                        {row.domain} · {row.difficulty}
                      </td>
                      {active.models.map((m) => {
                        const cell = row.cells[m]
                        const isBest = row.oracle_model === m
                        if (!cell) {
                          return <td key={m} className="px-2 py-1.5 text-center text-[#4C665E]">—</td>
                        }
                        return (
                          <td key={m} className="px-2 py-1.5 text-center">
                            <button
                              type="button"
                              onClick={() =>
                                setInspected({
                                  problemId: row.problem_id,
                                  model: m,
                                  correct: cell.correct,
                                  detail: cell.grader_detail,
                                  response: cell.response_text,
                                })
                              }
                              className={`w-full  px-2 py-1 font-mono text-[10px] font-semibold transition ${
                                cell.correct
                                  ? 'bg-[#E6F5EE] text-[#0B2A22] hover:bg-emerald-200'
                                  : 'bg-rose-100 text-rose-900 hover:bg-rose-200'
                              } ${isBest ? 'ring-2 ring-amber-500' : ''}`}
                            >
                              {isBest ? '★ ' : ''}
                              {cell.correct ? 'PASS' : 'FAIL'} · {cell.energy_uwh?.toFixed(0) ?? '?'}µWh
                            </button>
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {inspected && (
              <div className="mt-3  border border-[#0B2A22]/10 bg-[#F3F7F4] p-3" data-export-ignore="true">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#0B2A22]">
                    Answer Check: <span className="font-mono">{inspected.problemId}</span> × <span className="font-mono">{inspected.model}</span>{' '}
                    <span className={`ml-1  px-2 py-0.5 text-[10px] ${inspected.correct ? 'bg-[#E6F5EE] text-[#0B2A22]' : 'bg-rose-100 text-[#812A21]'}`}>
                      {inspected.correct ? 'PASS' : 'FAIL'}
                    </span>
                  </span>
                  <button onClick={() => setInspected(null)} className="text-[11px] text-[#4C665E] hover:text-[#0B2A22]">
                    Close
                  </button>
                </div>
                <p className="mt-1.5 rounded bg-white/85 px-2.5 py-1.5 text-[11px] text-[#2D3E38] ring-1 ring-slate-200">
                  <strong>Check:</strong> {inspected.detail}
                </p>
                <pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap  bg-[#0E7A56] text-white p-3 font-mono text-[11px] text-slate-100">
                  {inspected.response ?? '(no response)'}
                </pre>
              </div>
            )}
          </ExportableCard>

          {/* 4. Collapsible Detailed Paper Charts & LaTeX */}
          <div className=" border border-[#0B2A22]/10 bg-white/85 p-4 ">
            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              className="flex w-full items-center justify-between text-left"
            >
              <div>
                <h3 className="text-sm font-semibold text-[#0B2A22]">
                  Detailed Research Charts, Slider &amp; LaTeX Export
                </h3>
                <p className="text-xs text-[#4C665E]">
                  Interactive confidence slider, Accuracy vs. Energy graph, Country CO₂ chart, LaTeX table, and paper paragraph.
                </p>
              </div>
              {showAdvanced ? <ChevronUp className="h-5 w-5 text-[#4C665E]" /> : <ChevronDown className="h-5 w-5 text-[#4C665E]" />}
            </button>

            {showAdvanced && (
              <div className="mt-4 space-y-4 border-t border-[#0B2A22]/[0.08] pt-4">
                <div className="flex flex-wrap items-center gap-4  bg-[#F3F7F4] p-3">
                  <span className="text-xs font-semibold text-[#0B2A22]">
                    Confidence Cutoff (τ): <span className="receipt-mono text-[#0B2A22]">{threshold.toFixed(2)}</span>
                  </span>
                  <input
                    type="range"
                    min={0.3}
                    max={0.9}
                    step={0.05}
                    value={threshold}
                    onChange={(e) => handleThresholdChange(Number(e.target.value))}
                    className="w-60 accent-emerald-600"
                  />
                  <span className="text-[11px] text-[#4C665E]">
                    Updates instantly without re-running models. Lower = greener, Higher = stricter.
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <ExportableCard
                    title="Accuracy vs. Energy Trade-off"
                    subtitle="Shows how accuracy and energy change as you adjust the confidence cutoff."
                    filename={`greenagent_curve_${active.matrix_id.slice(0, 8)}`}
                  >
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={active.sweep_curve}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#F1F3F2" />
                          <XAxis dataKey="threshold" tick={{ fontSize: 11 }} />
                          <YAxis yAxisId="left" domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
                          <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} unit=" µWh" />
                          <Tooltip />
                          <Legend wrapperStyle={{ fontSize: 11 }} />
                          <Line yAxisId="left" type="monotone" dataKey="direct_accuracy_pct" name="Correct % (Direct)" stroke="#0E7A56" strokeWidth={2} dot={{ r: 3 }} />
                          <Line yAxisId="left" type="monotone" dataKey="escalated_accuracy_pct" name="Correct % (+ Retry)" stroke="#0B2A22" strokeWidth={2} dot={{ r: 3 }} />
                          <Line yAxisId="right" type="monotone" dataKey="direct_energy_uwh" name="Energy µWh (Direct)" stroke="#C87A1A" strokeDasharray="4 4" strokeWidth={2} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </ExportableCard>

                  <ExportableCard
                    title="How Often Did Each Strategy Pick the Right Size?"
                    subtitle="Green = exact right size · Yellow = used a bigger model than needed · Red = picked too small."
                    filename={`greenagent_routing_accuracy_${active.matrix_id.slice(0, 8)}`}
                  >
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={routingBreakdownData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#F1F3F2" />
                          <XAxis dataKey="name" tick={{ fontSize: 9 }} />
                          <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
                          <Tooltip />
                          <Legend wrapperStyle={{ fontSize: 11 }} />
                          <Bar dataKey="Right Model" stackId="a" fill="#0E7A56" />
                          <Bar dataKey="Too Big (Wasted)" stackId="a" fill="#C87A1A" />
                          <Bar dataKey="Too Small (Failed)" stackId="a" fill="#B84434" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </ExportableCard>
                </div>

                <ExportableCard
                  title="CO₂ Impact by Country Electricity Grid"
                  subtitle="Same measured energy (kWh) converted using each country's grid cleanliness (mg CO₂ per task, lower is better)."
                  filename={`greenagent_country_co2_${active.matrix_id.slice(0, 8)}`}
                >
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={active.grid_sensitivity}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#F1F3F2" />
                        <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} unit=" mg" />
                        <Tooltip />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Bar dataKey="oracle_mg" name="Best Possible" fill="#C87A1A" radius={[0, 0, 0, 0]} />
                        <Bar dataKey="green_direct_mg" name="GreenAgent (Direct)" fill="#0E7A56" radius={[0, 0, 0, 0]} />
                        <Bar dataKey="complexity_rule_mg" name="Static Rules" fill="#0B2A22" radius={[0, 0, 0, 0]} />
                        <Bar dataKey="largest_mg" name="Always Largest" fill="#B84434" radius={[0, 0, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </ExportableCard>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-[#0B2A22]/10 bg-[#F3F7F4] p-4">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#2D3E38]">LaTeX Table (for Overleaf)</span>
                      <button
                        onClick={() => copyText('latex', active.latex_table)}
                        className="inline-flex items-center gap-1 rounded-lg bg-[#0E7A56] px-2.5 py-1 text-[11px] font-medium text-white transition hover:bg-[#0B2A22]"
                      >
                        {copiedKey === 'latex' ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                        {copiedKey === 'latex' ? 'Copied' : 'Copy LaTeX'}
                      </button>
                    </div>
                    <pre className="max-h-56 overflow-auto rounded-xl bg-[#0B2A22] p-3 font-mono text-[10px] leading-relaxed text-[#D8F3E5]">
                      {active.latex_table}
                    </pre>
                  </div>

                  <div className="rounded-xl border border-[#0B2A22]/10 bg-[#F3F7F4] p-4">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#2D3E38]">Methodology Draft (for Paper)</span>
                      <button
                        onClick={() => copyText('meth', active.methodology_paragraph)}
                        className="inline-flex items-center gap-1 rounded-lg bg-white/85 px-2.5 py-1 text-[11px] font-medium text-[#0B2A22] ring-1 ring-[#0B2A22]/15 transition hover:bg-[#E6F5EE]"
                      >
                        {copiedKey === 'meth' ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                        {copiedKey === 'meth' ? 'Copied' : 'Copy Text'}
                      </button>
                    </div>
                    <p className="rounded-xl bg-white/85 p-3 text-xs leading-relaxed text-[#2D3E38] ring-1 ring-[#0B2A22]/10">
                      {active.methodology_paragraph}
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        </>
      ) : (
        !isRunning && (
          <div className="prism-surface p-12 text-center text-xs text-[#4C665E]">
            Click <strong>Run Benchmark</strong> above to test <code>0.5b</code>, <code>3b</code>, and <code>7b</code> on real verifiable Math, Coding, and Reasoning questions.
          </div>
        )
      )}
    </div>
  )
}
