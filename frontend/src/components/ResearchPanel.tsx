import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  FlaskConical,
  Loader2,
  Play,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import { api } from '../api'
import type {
  BenchmarkSuiteInfo,
  ExperimentDetailResponse,
  ExperimentSummaryItem,
  RoutingPolicy,
} from '../types'
import { EcoLoader } from './EcoLoader'
import { ExportableCard } from './ExportableCard'

const PRIMARY_POLICIES: Array<{ key: RoutingPolicy; label: string; color: string }> = [
  { key: 'green_adaptive', label: 'GreenAgent Adaptive', color: '#0E7A56' },
  { key: 'complexity_rule', label: 'Complexity Rule (L/M/H)', color: '#1A6B8A' },
  { key: 'cascade_small', label: 'Cascade-from-Small', color: '#C87A1A' },
]

const OPTIONAL_ABLATION_POLICIES: Array<{ key: RoutingPolicy; label: string; color: string }> = [
  { key: 'smallest_only', label: 'Smallest-Only (Ablation)', color: '#7C6F9F' },
  { key: 'largest_baseline', label: 'Always-Largest (Ref.)', color: '#B84434' },
]

const POLICY_OPTIONS = [...PRIMARY_POLICIES, ...OPTIONAL_ABLATION_POLICIES]

const POLICY_COLORS: Record<string, string> = Object.fromEntries(
  POLICY_OPTIONS.map((p) => [p.key, p.color]),
)

export function ResearchPanel({ disabled, onExperimentDone }: { disabled?: boolean; onExperimentDone?: () => void }) {
  const [suites, setSuites] = useState<BenchmarkSuiteInfo[]>([])
  const [experiments, setExperiments] = useState<ExperimentSummaryItem[]>([])
  const [activeExp, setActiveExp] = useState<ExperimentDetailResponse | null>(null)
  const [expName, setExpName] = useState('Table 1 — Routing Efficiency Comparison')
  const [suiteId, setSuiteId] = useState('balanced_6')
  const [selectedPolicies, setSelectedPolicies] = useState<RoutingPolicy[]>([
    'green_adaptive',
    'complexity_rule',
    'cascade_small',
  ])
  const [showAblations, setShowAblations] = useState(false)
  const [launching, setLaunching] = useState(false)
  const [loadingInitial, setLoadingInitial] = useState(true)
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const [showPrompts, setShowPrompts] = useState(true)
  const [inspectedTask, setInspectedTask] = useState<{ taskId: string; promptId: string; policy: string; response: string | null; reason: string | null } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const pollRef = useRef<number | null>(null)

  const loadList = useCallback(async () => {
    try {
      const [sList, eList] = await Promise.all([api.getBenchmarkSuites(), api.listExperiments()])
      setSuites(sList)
      setExperiments(eList)
      if (!activeExp && eList.length > 0) {
        const detail = await api.getExperiment(eList[0].experiment_id)
        setActiveExp(detail)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load benchmark data.')
    } finally {
      setLoadingInitial(false)
    }
  }, [activeExp])

  useEffect(() => {
    loadList()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Live poll while experiment is running
  useEffect(() => {
    if (pollRef.current) {
      window.clearTimeout(pollRef.current)
      pollRef.current = null
    }
    if (!activeExp || ['completed', 'failed'].includes(activeExp.status)) return

    pollRef.current = window.setTimeout(async () => {
      try {
        const updated = await api.getExperiment(activeExp.experiment_id)
        setActiveExp(updated)
        if (['completed', 'failed'].includes(updated.status)) {
          const eList = await api.listExperiments()
          setExperiments(eList)
          onExperimentDone?.()
        }
      } catch (err) {
        console.error('Experiment poll failed:', err)
      }
    }, 1500)

    return () => {
      if (pollRef.current) window.clearTimeout(pollRef.current)
    }
  }, [activeExp, onExperimentDone])

  const togglePolicy = (policy: RoutingPolicy) => {
    setSelectedPolicies((prev) =>
      prev.includes(policy)
        ? prev.length > 1
          ? prev.filter((p) => p !== policy)
          : prev
        : [...prev, policy],
    )
  }

  const handleLaunch = async () => {
    if (!expName.trim() || selectedPolicies.length === 0 || launching || disabled) return
    setLaunching(true)
    setError(null)
    try {
      const created = await api.createExperiment({
        name: expName.trim(),
        suite_id: suiteId,
        policies: selectedPolicies,
        async_mode: true,
      })
      setActiveExp(created)
      const eList = await api.listExperiments()
      setExperiments(eList)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to launch benchmark experiment.')
    } finally {
      setLaunching(false)
    }
  }

  const handleSelectExperiment = async (id: string) => {
    try {
      const detail = await api.getExperiment(id)
      setActiveExp(detail)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load experiment.')
    }
  }

  const copyText = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text)
    setCopiedKey(key)
    window.setTimeout(() => setCopiedKey(null), 2000)
  }

  const selectedSuite = suites.find((s) => s.suite_id === suiteId)
  const totalPlannedRuns = (selectedSuite?.prompt_count ?? 3) * selectedPolicies.length

  // Build grouped bar chart data: mean energy (µWh) per complexity tier
  const tiers = ['low', 'medium', 'high'].filter((t) =>
    activeExp?.tier_breakdown.some((b) => b.complexity_tier === t),
  )
  const tierChartData = tiers.map((tier) => {
    const row: Record<string, string | number> = { tier: tier.toUpperCase() }
    for (const p of activeExp?.policies ?? []) {
      const hit = activeExp?.tier_breakdown.find(
        (b) => b.complexity_tier === tier && b.policy === p,
      )
      if (hit?.mean_energy_uwh !== null && hit?.mean_energy_uwh !== undefined) {
        row[p] = Number(hit.mean_energy_uwh.toFixed(1))
      }
    }
    return row
  })

  const isRunning = activeExp && !['completed', 'failed'].includes(activeExp.status)
  const progressPct =
    activeExp && activeExp.total_runs > 0
      ? Math.round(((activeExp.completed_runs + activeExp.failed_runs) / activeExp.total_runs) * 100)
      : 0

  if (loadingInitial && !activeExp) {
    return (
      <EcoLoader
        label="Loading Experiments…"
        sublabel="Fetching controlled multi-policy benchmark runs"
      />
    )
  }

  return (
    <div className="space-y-5">
      {error && (
        <div className=" border border-[#B84434]/30 bg-[#FBECEB] px-4 py-3 text-xs text-[#812A21]">
          <strong>Error:</strong> {error}
        </div>
      )}

      {/* Controlled Benchmark Launcher */}
      <div className="prism-surface p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[#0B2A22]">
              <FlaskConical className="h-4 w-4 text-[#0B2A22]" />
              Controlled Multi-Policy Experiment Runner
            </h2>
            <p className="mt-0.5 text-xs text-[#4C665E]">
              Runs identical prompts sequentially across policies on your local machine with serialized CodeCarbon energy measurement — producing fair, paper-ready comparisons.
            </p>
          </div>
          {experiments.length > 0 && (
            <select
              value={activeExp?.experiment_id ?? ''}
              onChange={(e) => handleSelectExperiment(e.target.value)}
              className="rounded-lg border border-[#0B2A22]/15 bg-[#F3F7F4] px-3 py-1.5 text-xs font-medium text-[#0B2A22] transition focus:border-[#0E7A56] focus:outline-none"
            >
              {experiments.map((ex) => (
                <option key={ex.experiment_id} value={ex.experiment_id}>
                  {ex.name} ({ex.completed_runs}/{ex.total_runs} · {ex.status})
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="mt-4 grid grid-cols-1 items-start gap-3 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-[11px] font-medium text-[#2D3E38]">
              Experiment Name
            </label>
            <input
              type="text"
              value={expName}
              onChange={(e) => setExpName(e.target.value)}
              className="h-[34px] w-full rounded-lg border border-[#0B2A22]/15 bg-white/90 px-3 py-1.5 text-xs text-[#0B2A22] transition focus:border-[#0E7A56] focus:outline-none"
              placeholder="e.g., Paper Table 1 — i5-1235U"
            />
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-[#2D3E38]">
              Prompt Suite
            </label>
            <select
              value={suiteId}
              onChange={(e) => setSuiteId(e.target.value)}
              className="h-[34px] w-full rounded-lg border border-[#0B2A22]/15 bg-white/90 px-3 py-1.5 text-xs text-[#0B2A22] transition focus:border-[#0E7A56] focus:outline-none"
            >
              {suites.map((s) => (
                <option key={s.suite_id} value={s.suite_id}>
                  {s.name}
                </option>
              ))}
            </select>
            {selectedSuite && (
              <p className="mt-1 text-[10px] leading-snug text-[#4C665E]">{selectedSuite.description}</p>
            )}
          </div>

          <div>
            <label className="mb-1 hidden text-[11px] font-medium md:block" aria-hidden="true">
              &nbsp;
            </label>
            <button
              onClick={handleLaunch}
              disabled={launching || disabled || Boolean(isRunning) || !expName.trim()}
              className="inline-flex h-[34px] w-full items-center justify-center gap-2 rounded-lg bg-[#0E7A56] px-4 text-xs font-semibold text-white shadow-sm transition hover:bg-[#0B2A22] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {launching || isRunning ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  {isRunning ? `Running (${progressPct}%)...` : 'Launching...'}
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  Run Benchmark ({totalPlannedRuns} runs)
                </>
              )}
            </button>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#0B2A22]/[0.08] pt-3">
          {PRIMARY_POLICIES.map((p) => {
            const active = selectedPolicies.includes(p.key)
            return (
              <button
                key={p.key}
                type="button"
                onClick={() => togglePolicy(p.key)}
                className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[11px] font-medium transition ${
                  active
                    ? 'border-[#0B2A22]/25 bg-[#F3F7F4] text-[#0B2A22] ring-1 ring-[#0E7A56]/15'
                    : 'border-[#0B2A22]/10 bg-white/70 text-[#4C665E] hover:border-[#0B2A22]/20 hover:bg-[#F3F7F4]'
                }`}
              >
                <span
                  className="h-2.5 w-2.5 rounded-full ring-1 ring-black/10"
                  style={{ backgroundColor: p.color, opacity: active ? 1 : 0.4 }}
                />
                {p.label}
              </button>
            )
          })}
          <button
            type="button"
            onClick={() => setShowAblations((v) => !v)}
            className="ml-auto text-[11px] font-medium text-[#4C665E] transition hover:text-[#0B2A22]"
          >
            {showAblations ? 'Hide' : '+'} optional ablations
          </button>
        </div>
        {showAblations && (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className="text-[10px] text-[#4C665E]">Optional extreme baselines:</span>
            {OPTIONAL_ABLATION_POLICIES.map((p) => {
              const active = selectedPolicies.includes(p.key)
              return (
                <button
                  key={p.key}
                  type="button"
                  onClick={() => togglePolicy(p.key)}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition ${
                    active
                      ? 'border-[#0B2A22]/25 bg-[#F3F7F4] text-[#0B2A22] ring-1 ring-[#0B2A22]/10'
                      : 'border-[#0B2A22]/10 bg-white/70 text-[#4C665E] hover:border-[#0B2A22]/20 hover:bg-[#F3F7F4]'
                  }`}
                >
                  <span
                    className="h-2 w-2 rounded-full ring-1 ring-black/10"
                    style={{ backgroundColor: p.color, opacity: active ? 1 : 0.4 }}
                  />
                  {p.label}
                </button>
              )
            })}
          </div>
        )}

        {selectedSuite && (
          <div className="mt-3 border-t border-[#0B2A22]/[0.08] pt-3">
            <button
              type="button"
              onClick={() => setShowPrompts((v) => !v)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2D3E38] hover:text-[#0B2A22]"
            >
              <Eye className="h-3.5 w-3.5 text-[#0B2A22]" />
              {showPrompts ? 'Hide' : 'View'} Prompts in &ldquo;{selectedSuite.name}&rdquo; ({selectedSuite.prompts.length} prompts)
              {showPrompts ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            {showPrompts && (
              <div className="mt-2.5 grid grid-cols-1 gap-2.5 md:grid-cols-2 lg:grid-cols-3">
                {selectedSuite.prompts.map((pr) => (
                  <div
                    key={pr.prompt_id}
                    className="rounded-xl border border-[#0B2A22]/10 bg-[#F3F7F4] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="font-mono text-[11px] font-semibold text-[#0B2A22]">
                        {pr.prompt_id}
                      </span>
                      <div className="flex items-center gap-1">
                        {pr.expected_tier && (
                          <span
                            className={`rounded-full px-1.5 py-0.5 text-[9px] font-semibold uppercase ${
                              pr.expected_tier === 'high'
                                ? 'bg-rose-100 text-[#812A21]'
                                : pr.expected_tier === 'medium'
                                  ? 'bg-amber-100 text-[#7B4B0E]'
                                  : 'bg-[#E6F5EE] text-[#0B2A22]'
                            }`}
                          >
                            {pr.expected_tier}
                          </span>
                        )}
                        <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[9px] font-medium text-[#2D3E38]">
                          {pr.category}
                        </span>
                      </div>
                    </div>
                    <p className="mt-1.5 whitespace-pre-wrap text-[11px] leading-relaxed text-[#2D3E38]">
                      {pr.prompt}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1 border-t border-[#0B2A22]/10/70 pt-1.5 text-[9px] text-[#4C665E]">
                      <span>Floor: <strong>{pr.quality_requirement}</strong></span>
                      {pr.category === 'coding' && (
                        <span className="rounded bg-sky-100 px-1.5 py-0.5 font-medium text-sky-800">
                          Python exec check
                        </span>
                      )}
                      {pr.expected_substrings && pr.expected_substrings.length > 0 && (
                        <span className="rounded bg-[#E6F5EE] px-1.5 py-0.5 font-medium text-[#0B2A22]">
                          Checks: {pr.expected_substrings.join(', ')}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {isRunning && activeExp && (
          <div className="mt-4  border border-sky-200 bg-sky-50 p-3">
            <div className="flex justify-between text-xs font-medium text-sky-900">
              <span>{activeExp.status_detail ?? 'Running benchmark...'}</span>
              <span className="receipt-mono">
                {activeExp.completed_runs + activeExp.failed_runs}/{activeExp.total_runs} ({progressPct}%)
              </span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden  bg-sky-100">
              <div
                className="h-full  bg-sky-600 transition-all"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        )}
      </div>

      {/* Results Area */}
      {activeExp && activeExp.policy_summaries.some((s) => s.runs_completed > 0) ? (
        <>
          {/* Plain-English Research Findings */}
          <div className="prism-surface p-5 sm:p-6">
            <h3 className="border-b border-[#0B2A22]/[0.08] pb-2 text-[13px] font-semibold text-[#0B2A22]">
              Key findings — {activeExp.name}
            </h3>
            <ul className="mt-3 space-y-1.5 text-xs leading-relaxed text-[#2D3E38]">
              {activeExp.research_findings.map((line, i) => (
                <li key={i} className="flex gap-2">
                  <span className="font-mono text-[#0B2A22]">—</span>
                  <span>{line}</span>
                </li>
              ))}
            </ul>
          </div>

          {/* Paper Summary Table */}
          <ExportableCard
            title="Routing Efficiency & Sustainability Table"
            subtitle="Compares intelligent routing policies using Energy per Accepted Task (µWh/ok), Quality-Adjusted Energy Efficiency (QEE = Q/mWh, higher is better), First-Pass Acceptance (%), and Wasted Escalation Energy (%)."
            filename={`greenagent_${activeExp.experiment_id.slice(0, 8)}_policy_table`}
            extraActions={
              <>
                <a
                  href={api.exportExperimentUrl(activeExp.experiment_id, 'csv_summary')}
                  className="inline-flex items-center gap-1  border border-[#0B2A22]/10 bg-white/85 px-2.5 py-1.5 text-[11px] font-medium text-[#2D3E38] hover:bg-[#F3F7F4]"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-[#0B2A22]" />
                  Summary CSV
                </a>
                <a
                  href={api.exportExperimentUrl(activeExp.experiment_id, 'csv_tasks')}
                  className="inline-flex items-center gap-1  border border-[#0B2A22]/10 bg-white/85 px-2.5 py-1.5 text-[11px] font-medium text-[#2D3E38] hover:bg-[#F3F7F4]"
                >
                  <Download className="h-3.5 w-3.5 text-sky-600" />
                  Raw Tasks CSV
                </a>
                <a
                  href={api.exportExperimentUrl(activeExp.experiment_id, 'json')}
                  className="inline-flex items-center gap-1  border border-[#0B2A22]/10 bg-white/85 px-2.5 py-1.5 text-[11px] font-medium text-[#2D3E38] hover:bg-[#F3F7F4]"
                >
                  <FileText className="h-3.5 w-3.5 text-[#2D3E38]" />
                  Full JSON
                </a>
              </>
            }
          >
            {activeExp.failed_runs > 0 && (
              <div className="mb-3  border border-amber-300 bg-[#FBF0EB] px-3 py-2 text-xs text-[#7B4B0E]">
                <strong>⚠ {activeExp.failed_runs} run(s) failed/timed out.</strong> Savings are computed strictly over <em>paired prompts</em> completed by both the policy and the reference policy (no survivorship bias).
              </div>
            )}
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#0B2A22]/10 text-[11px] font-semibold text-[#2D3E38]">
                    <th className="py-2 pr-3">Policy</th>
                    <th className="py-2 pr-3">E / Accepted (µWh)</th>
                    <th className="py-2 pr-3">CO₂ / Accepted (mg)</th>
                    <th className="py-2 pr-3">QEE (Q/mWh ↑)</th>
                    <th className="py-2 pr-3">1st-Pass Accept</th>
                    <th className="py-2 pr-3">Wasted Esc. E</th>
                    <th className="py-2 pr-3">Mean Latency</th>
                    <th className="py-2">Saved vs Ref.</th>
                  </tr>
                </thead>
                <tbody className="receipt-mono">
                  {activeExp.policy_summaries.map((s) => {
                    const isRef = s.reference_policy === s.policy
                    return (
                      <tr
                        key={s.policy}
                        className={`border-b border-[#0B2A22]/[0.08] last:border-0 ${
                          s.policy === 'green_adaptive' ? 'bg-[#E6F5EE]' : ''
                        }`}
                      >
                        <td className="py-2.5 pr-3 font-sans font-semibold text-[#0B2A22]">
                          <span
                            className="mr-2 inline-block h-2 w-2 "
                            style={{ backgroundColor: POLICY_COLORS[s.policy] ?? '#64748b' }}
                          />
                          {s.label}
                          {s.policy === 'green_adaptive' && (
                            <span className="ml-1.5 rounded bg-[#E6F5EE] px-1.5 py-0.5 text-[9px] font-semibold text-[#0B2A22]">
                              proposed
                            </span>
                          )}
                          {isRef && (
                            <span className="ml-1.5 rounded bg-[#F3F7F4] px-1.5 py-0.5 text-[9px] font-medium text-[#2D3E38]">
                              ref.
                            </span>
                          )}
                          {s.runs_failed > 0 && (
                            <span className="ml-1.5 rounded bg-rose-100 px-1 py-0.5 text-[9px] font-semibold text-[#B84434]">
                              {s.runs_failed} fail
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 pr-3 font-semibold text-[#0B2A22]">
                          {s.energy_per_accepted_uwh !== null ? s.energy_per_accepted_uwh.toFixed(1) : '—'}
                        </td>
                        <td className="py-2.5 pr-3">
                          {s.carbon_per_accepted_mg !== null ? s.carbon_per_accepted_mg.toFixed(2) : '—'}
                        </td>
                        <td className="py-2.5 pr-3 font-semibold text-sky-700">
                          {s.quality_energy_efficiency !== null ? s.quality_energy_efficiency.toFixed(2) : '—'}
                        </td>
                        <td className="py-2.5 pr-3">
                          {s.first_pass_acceptance_pct !== null ? `${s.first_pass_acceptance_pct.toFixed(0)}%` : '—'}
                        </td>
                        <td className="py-2.5 pr-3">
                          {s.wasted_escalation_energy_pct !== null ? `${s.wasted_escalation_energy_pct.toFixed(1)}%` : '0.0%'}
                        </td>
                        <td className="py-2.5 pr-3">
                          {s.mean_latency_s !== null ? `${s.mean_latency_s.toFixed(2)}s` : '—'}
                        </td>
                        <td
                          className={`py-2.5 font-semibold ${
                            (s.energy_saved_vs_largest_pct ?? 0) >= 0
                              ? 'text-[#0B2A22]'
                              : 'text-[#B84434]'
                          }`}
                        >
                          {s.energy_saved_vs_largest_pct !== null
                            ? `${s.energy_saved_vs_largest_pct > 0 ? '+' : ''}${s.energy_saved_vs_largest_pct.toFixed(1)}%`
                            : isRef
                              ? 'Ref.'
                              : '—'}
                          {!isRef && s.paired_runs_vs_largest > 0 && (
                            <span className="ml-1 text-[10px] font-normal text-[#4C665E]">
                              (n={s.paired_runs_vs_largest})
                            </span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </ExportableCard>

          {/* Paper Charts: Pareto Frontier & Tier Breakdown */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <ExportableCard
              title="Energy–Quality Pareto Plot (Per Task)"
              subtitle="Upper-left is better (higher heuristic quality, lower energy µWh). Ideal figure for research papers."
              filename={`greenagent_${activeExp.experiment_id.slice(0, 8)}_pareto`}
            >
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F3F2" />
                    <XAxis
                      type="number"
                      dataKey="energy_uwh"
                      name="Energy"
                      unit=" µWh"
                      tick={{ fontSize: 11 }}
                    />
                    <YAxis
                      type="number"
                      dataKey="quality_score"
                      name="Quality"
                      domain={[0, 1]}
                      tick={{ fontSize: 11 }}
                    />
                    <ZAxis range={[65, 65]} />
                    <Tooltip
                      cursor={{ strokeDasharray: '3 3' }}
                      formatter={(val: number | string, name: string) =>
                        name === 'Energy' ? [`${val} µWh`, name] : [String(val), name]
                      }
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    {activeExp.policies.map((p) => {
                      const pts = activeExp.pareto_points.filter((pt) => pt.policy === p)
                      if (pts.length === 0) return null
                      const opt = POLICY_OPTIONS.find((o) => o.key === p)
                      return (
                        <Scatter
                          key={p}
                          name={opt?.label ?? p}
                          data={pts}
                          fill={POLICY_COLORS[p] ?? '#64748b'}
                        />
                      )
                    })}
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </ExportableCard>

            <ExportableCard
              title="Mean Energy by Complexity Tier (µWh)"
              subtitle="Shows where GreenAgent saves the most energy (typically LOW & MEDIUM prompts)."
              filename={`greenagent_${activeExp.experiment_id.slice(0, 8)}_tier_energy`}
            >
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={tierChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F3F2" />
                    <XAxis dataKey="tier" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} unit=" µWh" />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    {activeExp.policies.map((p) => {
                      const opt = POLICY_OPTIONS.find((o) => o.key === p)
                      return (
                        <Bar
                          key={p}
                          dataKey={p}
                          name={opt?.label ?? p}
                          fill={POLICY_COLORS[p] ?? '#64748b'}
                          radius={[0, 0, 0, 0]}
                        />
                      )
                    })}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ExportableCard>
          </div>

          {/* Per-Run Results & Output Inspector */}
          {activeExp.rows.length > 0 && (
            <ExportableCard
              title={`Per-Run Results (${activeExp.rows.length} runs)`}
              subtitle="Click any row to inspect the actual generated response and quality check verdict."
              filename={`greenagent_${activeExp.experiment_id.slice(0, 8)}_per_run_results`}
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#0B2A22]/10 text-[11px] font-semibold text-[#2D3E38]">
                      <th className="py-2 pr-3">Prompt</th>
                      <th className="py-2 pr-3">Tier (Exp/Det)</th>
                      <th className="py-2 pr-3">Policy</th>
                      <th className="py-2 pr-3">Model Path</th>
                      <th className="py-2 pr-3">Energy (µWh)</th>
                      <th className="py-2 pr-3">Latency (s)</th>
                      <th className="py-2 pr-3">Tokens</th>
                      <th className="py-2">Quality / Verdict</th>
                    </tr>
                  </thead>
                  <tbody className="receipt-mono">
                    {activeExp.rows.map((r) => (
                      <tr
                        key={r.task_id}
                        onClick={async () => {
                          try {
                            const detail = await api.getTask(r.task_id)
                            const lastAttempt = detail.attempts[detail.attempts.length - 1]
                            setInspectedTask({
                              taskId: r.task_id,
                              promptId: r.prompt_id,
                              policy: r.policy,
                              response: detail.final_response,
                              reason: lastAttempt?.quality_reason ?? detail.error_message,
                            })
                          } catch (err) {
                            console.error(err)
                          }
                        }}
                        className="cursor-pointer border-b border-[#0B2A22]/[0.08] transition last:border-0 hover:bg-[#E6F5EE]"
                      >
                        <td className="py-2 pr-3 font-mono font-medium text-[#0B2A22]">{r.prompt_id}</td>
                        <td className="py-2 pr-3 font-sans text-[11px] text-[#2D3E38]">
                          {r.expected_tier ?? '—'} / {r.detected_complexity ?? '—'}
                        </td>
                        <td className="py-2 pr-3 font-sans text-[11px]">
                          <span
                            className="mr-1.5 inline-block h-2 w-2 "
                            style={{ backgroundColor: POLICY_COLORS[r.policy] ?? '#64748b' }}
                          />
                          {r.policy}
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px]">
                          {r.escalated && r.initial_model !== r.final_model
                            ? `${r.initial_model} → ${r.final_model}`
                            : r.final_model ?? 'failed'}
                        </td>
                        <td className="py-2 pr-3">
                          {r.energy_uwh !== null ? r.energy_uwh.toFixed(1) : '—'}
                        </td>
                        <td className="py-2 pr-3">{(r.latency_ms / 1000).toFixed(2)}s</td>
                        <td className="py-2 pr-3 text-[11px] text-[#4C665E]">
                          {r.input_tokens ?? '—'}/{r.output_tokens ?? '—'}
                        </td>
                        <td className="py-2">
                          {r.quality_score !== null ? r.quality_score.toFixed(3) : '—'}{' '}
                          <span
                            className={` px-1.5 py-0.5 font-sans text-[10px] font-semibold ${
                              r.quality_status === 'accepted'
                                ? 'bg-[#E6F5EE] text-[#0B2A22]'
                                : 'bg-rose-100 text-[#812A21]'
                            }`}
                          >
                            {r.quality_status ?? r.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {inspectedTask && (
                <div className="mt-3  border border-[#0B2A22]/10 bg-[#F3F7F4] p-3" data-export-ignore="true">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#0B2A22]">
                      Output Inspector: <span className="font-mono">{inspectedTask.promptId}</span> × <span className="font-mono">{inspectedTask.policy}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setInspectedTask(null)}
                      className="text-[11px] font-medium text-[#4C665E] hover:text-[#0B2A22]"
                    >
                      Close
                    </button>
                  </div>
                  {inspectedTask.reason && (
                    <p className="mt-1.5 rounded bg-white/85 px-2.5 py-1.5 text-[11px] text-[#2D3E38] ring-1 ring-slate-200">
                      <strong>Verdict:</strong> {inspectedTask.reason}
                    </p>
                  )}
                  <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap  bg-[#0E7A56] text-white p-3 font-mono text-[11px] text-slate-100">
                    {inspectedTask.response ?? '(no response recorded)'}
                  </pre>
                </div>
              )}
            </ExportableCard>
          )}

          {/* Paper-Ready LaTeX, Markdown & Methodology Exports */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="prism-surface p-5 sm:p-6">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[#2D3E38]">
                  LaTeX Table (Overleaf / booktabs)
                </h3>
                <button
                  onClick={() => copyText('latex', activeExp.latex_table)}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#0E7A56] px-2.5 py-1 text-[11px] font-medium text-white transition hover:bg-[#0B2A22]"
                >
                  {copiedKey === 'latex' ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {copiedKey === 'latex' ? 'Copied' : 'Copy LaTeX'}
                </button>
              </div>
              <pre className="max-h-60 overflow-auto rounded-xl bg-[#0B2A22] p-3 font-mono text-[10px] leading-relaxed text-[#D8F3E5]">
                {activeExp.latex_table}
              </pre>
            </div>

            <div className="prism-surface p-5 sm:p-6">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[#2D3E38]">
                  Experimental Setup Paragraph (Draft)
                </h3>
                <button
                  onClick={() => copyText('method', activeExp.methodology_paragraph)}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#F3F7F4] px-2.5 py-1 text-[11px] font-medium text-[#0B2A22] transition hover:bg-[#E6F5EE]"
                >
                  {copiedKey === 'method' ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {copiedKey === 'method' ? 'Copied' : 'Copy Text'}
                </button>
              </div>
              <p className=" bg-[#F3F7F4] p-3 text-xs leading-relaxed text-[#2D3E38] ring-1 ring-slate-200">
                {activeExp.methodology_paragraph}
              </p>
              <div className="mt-3 flex items-center justify-between">
                <span className="text-[11px] font-medium text-[#4C665E]">Markdown Table</span>
                <button
                  onClick={() => copyText('md', activeExp.markdown_table)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-[#0B2A22] hover:underline"
                >
                  {copiedKey === 'md' ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {copiedKey === 'md' ? 'Copied' : 'Copy Markdown'}
                </button>
              </div>
            </div>
          </div>
        </>
      ) : (
        !isRunning && (
          <div className="prism-surface p-12 text-center text-xs text-[#4C665E]">
            Launch a controlled benchmark above (start with <strong>Quick Suite</strong> for a fast 12-run test across all 4 policies) to generate your paper summary table, Energy–Quality Pareto frontier, LaTeX export, and CSV files.
          </div>
        )
      )}
    </div>
  )
}
