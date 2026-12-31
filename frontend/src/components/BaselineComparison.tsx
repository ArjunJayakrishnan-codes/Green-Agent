import { useEffect, useState } from 'react'
import {
  Car,
  CheckCircle2,
  Clock,
  Leaf,
  Lightbulb,
  Minus,
  Scale,
  SlidersHorizontal,
  Smartphone,
  Trophy,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { API_BASE_URL, formatCarbon, formatKwh, formatLatency, formatPct } from '../api'
import type { BaselineComparison as BaselineComparisonType, MetricsResponse } from '../types'
import { EcoLoader } from './EcoLoader'
import { ExportableCard } from './ExportableCard'

interface MatrixSummary {
  matrix_id: string
  name: string
  suite_id: string
  status: string
  completed_cells: number
  total_cells: number
}

interface PolicyRow {
  policy: string
  label: string
  accuracy_pct: number
  mean_energy_uwh: number
  mean_carbon_mg: number
  mean_latency_s: number
  p95_latency_s: number | null
  optimal_hit_rate_pct: number
  escalation_rate_pct: number
}

interface ModelRow {
  model: string
  accuracy_pct: number | null
  mean_energy_uwh: number | null
  domain_accuracy: Record<string, number>
}

interface MatrixDetail {
  matrix_id: string
  name: string
  suite_id: string
  complete_problem_count: number
  policies: PolicyRow[]
  model_overview: ModelRow[]
}

interface BaselineComparisonProps {
  metrics: MetricsResponse | null
  comparison: BaselineComparisonType | null
}

const COMPARE_OPTIONS = [
  { key: 'largest_baseline', label: 'Always Largest' },
  { key: 'complexity_rule', label: 'Static Rules (L/M/H)' },
  { key: 'cascade_small', label: 'Try Small First' },
  { key: 'smallest_only', label: 'Always Smallest' },
]

const DOMAIN_FILTERS = [
  { key: 'all', label: 'All Topics' },
  { key: 'math', label: 'Math' },
  { key: 'coding', label: 'Coding' },
  { key: 'mcq', label: 'Reasoning' },
] as const

const SCALE_PRESETS = [100, 1000, 10000, 100000]
const DOMAIN_COLORS = ['#93A8A1', '#1A6B8A', '#0E7A56']

const TOOLTIP_STYLE = {
  backgroundColor: 'rgba(255,255,255,0.97)',
  border: '1px solid rgba(11,42,34,0.12)',
  borderRadius: '12px',
  fontSize: '12px',
  fontFamily: '"JetBrains Mono", monospace',
  color: '#0B2A22',
  boxShadow: '0 10px 24px -10px rgba(11,42,34,0.18)',
}

export function BaselineComparison({ metrics, comparison }: BaselineComparisonProps) {
  const [matrices, setMatrices] = useState<MatrixSummary[]>([])
  const [selectedId, setSelectedId] = useState<string>('')
  const [detail, setDetail] = useState<MatrixDetail | null>(null)
  const [baselineKey, setBaselineKey] = useState<string>('largest_baseline')
  const [greenVariant, setGreenVariant] = useState<'retry' | 'direct'>('retry')
  const [threshold, setThreshold] = useState<number>(0.65)
  const [domainFilter, setDomainFilter] = useState<'all' | 'math' | 'coding' | 'mcq'>('all')
  const [tasksPerDay, setTasksPerDay] = useState<number>(10000)
  const [loadingThreshold, setLoadingThreshold] = useState(false)
  const [loadingList, setLoadingList] = useState(true)

  useEffect(() => {
    setLoadingList(true)
    fetch(`${API_BASE_URL}/api/eval/matrices`)
      .then((r) => (r.ok ? r.json() : []))
      .then((list: MatrixSummary[]) => {
        const done = list.filter((m) => m.status === 'completed')
        setMatrices(done)
        if (done.length > 0) setSelectedId(done[0].matrix_id)
      })
      .catch(() => {})
      .finally(() => setLoadingList(false))
  }, [])

  useEffect(() => {
    if (!selectedId) return
    const timer = window.setTimeout(() => {
      setLoadingThreshold(true)
      fetch(`${API_BASE_URL}/api/eval/matrices/${selectedId}?threshold=${threshold.toFixed(2)}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((d: MatrixDetail | null) => setDetail(d))
        .catch(() => {})
        .finally(() => setLoadingThreshold(false))
    }, 120)
    return () => window.clearTimeout(timer)
  }, [selectedId, threshold])

  const policies = detail?.policies ?? []
  const greenRow = policies.find(
    (p) =>
      p.policy === 'green_adaptive' &&
      (greenVariant === 'retry'
        ? !p.label.toLowerCase().includes('direct')
        : p.label.toLowerCase().includes('direct')),
  )
  const baseRow = policies.find((p) => p.policy === baselineKey)

  const accDiff = greenRow && baseRow ? greenRow.accuracy_pct - baseRow.accuracy_pct : 0
  const energySavedPct =
    greenRow && baseRow && baseRow.mean_energy_uwh > 0
      ? ((baseRow.mean_energy_uwh - greenRow.mean_energy_uwh) / baseRow.mean_energy_uwh) * 100
      : 0
  const speedup =
    greenRow && baseRow && greenRow.mean_latency_s > 0
      ? baseRow.mean_latency_s / greenRow.mean_latency_s
      : 1

  // Real-world linear annual impact projection computed strictly from measured per-task delta
  const annualTasks = tasksPerDay * 365
  const deltaEnergyUwh = greenRow && baseRow ? baseRow.mean_energy_uwh - greenRow.mean_energy_uwh : 0
  const deltaCarbonMg = greenRow && baseRow ? baseRow.mean_carbon_mg - greenRow.mean_carbon_mg : 0
  const annualKwhSaved = (deltaEnergyUwh * annualTasks) / 1_000_000_000 // µWh -> kWh
  const annualKgCo2Saved = (deltaCarbonMg * annualTasks) / 1_000_000 // mg -> kg
  // Standard transparent EPA/DOE approximate conversion factors:
  const phoneCharges = annualKwhSaved / 0.012 // ~12 Wh per smartphone charge
  const ledBulbHours = annualKwhSaved / 0.01 // 10 W LED bulb
  const kmDrivingAvoided = annualKgCo2Saved / 0.17 // ~170 g CO₂ / km avg passenger car

  const h2hData =
    greenRow && baseRow
      ? [
          {
            metric: 'Energy (µWh)',
            GreenAgent: Number(greenRow.mean_energy_uwh.toFixed(1)),
            Baseline: Number(baseRow.mean_energy_uwh.toFixed(1)),
          },
          {
            metric: 'CO₂ (mg)',
            GreenAgent: Number(greenRow.mean_carbon_mg.toFixed(1)),
            Baseline: Number(baseRow.mean_carbon_mg.toFixed(1)),
          },
          {
            metric: 'Latency (s × 10)',
            GreenAgent: Number((greenRow.mean_latency_s * 10).toFixed(1)),
            Baseline: Number((baseRow.mean_latency_s * 10).toFixed(1)),
          },
        ]
      : []

  const allDomains = ['math', 'coding', 'mcq'] as const
  const activeDomains = domainFilter === 'all' ? allDomains : [domainFilter]
  const domainData = detail
    ? activeDomains.map((dom) => {
        const row: Record<string, string | number> = {
          topic: dom === 'mcq' ? 'Reasoning (MCQ)' : dom === 'coding' ? 'Coding' : 'Math',
        }
        for (const m of detail.model_overview) {
          row[m.model] = m.domain_accuracy[dom] ?? 0
        }
        return row
      })
    : []

  const baseLabel = COMPARE_OPTIONS.find((o) => o.key === baselineKey)?.label ?? 'Baseline'

  // 2D Pareto Frontier SVG math
  const W = 820
  const H = 315
  const PAD = { l: 58, r: 42, t: 30, b: 48 }
  const maxE = Math.max(...policies.map((p) => p.mean_energy_uwh), 100) * 1.12
  const minA = Math.max(0, Math.floor((Math.min(...policies.map((p) => p.accuracy_pct), 40) - 8) / 10) * 10)
  const xOf = (e: number) => PAD.l + (e / maxE) * (W - PAD.l - PAD.r)
  const yOf = (a: number) => H - PAD.b - ((a - minA) / (102 - minA)) * (H - PAD.t - PAD.b)

  const realPolicies = policies.filter((p) => p.policy !== 'oracle')
  const sortedByE = [...realPolicies].sort((a, b) => a.mean_energy_uwh - b.mean_energy_uwh)
  const frontier: PolicyRow[] = []
  let bestAcc = -1
  for (const p of sortedByE) {
    if (p.accuracy_pct > bestAcc) {
      frontier.push(p)
      bestAcc = p.accuracy_pct
    }
  }
  const frontierPath = frontier
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xOf(p.mean_energy_uwh).toFixed(1)} ${yOf(p.accuracy_pct).toFixed(1)}`)
    .join(' ')

  return (
    <div className="space-y-5">
      {detail && greenRow && baseRow ? (
        <>
          {/* Interactive Control Studio */}
          <section className="prism-surface animate-fade-up overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#0B2A22]/[0.08] px-6 py-4">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#0E7A56] to-[#1A6B8A] text-white shadow-sm">
                  <Scale className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="font-display text-[17px] font-bold tracking-[-0.015em] text-[#0B2A22]">
                    Interactive Policy Comparison
                  </h2>
                  <p className="text-[12px] text-[#4C665E]">
                    <strong className="text-[#0B2A22]">{detail.name}</strong> · Run ID{' '}
                    <code className="select-all rounded bg-[#F3F7F4] px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-[#0B2A22] ring-1 ring-[#0B2A22]/10">
                      {detail.matrix_id.slice(0, 8)}
                    </code>{' '}
                    · Verified on <strong className="text-[#0B2A22]">{detail.complete_problem_count} identical problems</strong>.
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {matrices.length > 0 && (
                  <select
                    value={selectedId}
                    onChange={(e) => setSelectedId(e.target.value)}
                    className="rounded-full border border-[#0B2A22]/15 bg-[#F3F7F4] px-3.5 py-1.5 font-mono text-[11px] text-[#0B2A22] focus:border-[#0E7A56] focus:outline-none"
                  >
                    {matrices.map((m) => (
                      <option key={m.matrix_id} value={m.matrix_id}>
                        {m.name} · {m.matrix_id.slice(0, 6)} ({m.completed_cells} checks)
                      </option>
                    ))}
                  </select>
                )}
                <div className="inline-flex rounded-full border border-[#0B2A22]/15 bg-[#F3F7F4] p-0.5 text-[11.5px] font-semibold">
                  <button
                    type="button"
                    onClick={() => setGreenVariant('retry')}
                    className={`rounded-full px-3.5 py-1 transition ${
                      greenVariant === 'retry'
                        ? 'bg-[#0B2A22] text-white shadow-sm'
                        : 'text-[#4C665E] hover:text-[#0B2A22]'
                    }`}
                  >
                    + Retry
                  </button>
                  <button
                    type="button"
                    onClick={() => setGreenVariant('direct')}
                    className={`rounded-full px-3.5 py-1 transition ${
                      greenVariant === 'direct'
                        ? 'bg-[#0B2A22] text-white shadow-sm'
                        : 'text-[#4C665E] hover:text-[#0B2A22]'
                    }`}
                  >
                    Direct
                  </button>
                </div>
              </div>
            </div>

            {/* Baseline Pills + Live Threshold Slider */}
            <div className="flex flex-wrap items-center justify-between gap-4 bg-[#F7FAF8] px-6 py-3.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="mr-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#4C665E]">
                  Compare vs:
                </span>
                {COMPARE_OPTIONS.map((opt) => {
                  const active = baselineKey === opt.key
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      onClick={() => setBaselineKey(opt.key)}
                      className={`rounded-full px-3.5 py-1.5 text-[12px] font-semibold transition-all duration-200 ${
                        active
                          ? 'bg-[#0E7A56] text-white shadow-[0_4px_12px_-4px_rgba(14,122,86,0.55)]'
                          : 'border border-[#0B2A22]/15 bg-white text-[#3B554D] hover:border-[#0E7A56]/40 hover:text-[#0B2A22]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  )
                })}
              </div>

              <div className="flex items-center gap-3">
                <SlidersHorizontal className="h-3.5 w-3.5 text-[#0E7A56]" />
                <label className="font-mono text-[11px] font-medium text-[#3B554D]">
                  Quality τ = <strong className="text-[#0B2A22]">{threshold.toFixed(2)}</strong>
                  {loadingThreshold ? ' …' : ''}
                </label>
                <input
                  type="range"
                  min={0.5}
                  max={0.9}
                  step={0.05}
                  value={threshold}
                  onChange={(e) => setThreshold(Number(e.target.value))}
                  className="eco-slider w-28 sm:w-36"
                  aria-label="Quality acceptance threshold"
                />
              </div>
            </div>
          </section>

          {/* 3 Headline Impact Cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <ImpactTile
              icon={<Trophy className="h-4 w-4 text-[#0E7A56]" />}
              label="Accuracy Difference"
              headline={
                accDiff > 0
                  ? `+${accDiff.toFixed(1)} pts`
                  : accDiff === 0
                    ? 'Tied #1'
                    : `${accDiff.toFixed(1)} pts`
              }
              sub={`${greenRow.accuracy_pct.toFixed(1)}% vs ${baseRow.accuracy_pct.toFixed(1)}% (${baseLabel})`}
              tone={accDiff >= 0 ? 'good' : 'bad'}
            />
            <ImpactTile
              icon={<Leaf className="h-4 w-4 text-[#0E7A56]" />}
              label="Energy Difference"
              headline={
                energySavedPct >= 0
                  ? `${energySavedPct.toFixed(1)}% less`
                  : `${Math.abs(energySavedPct).toFixed(1)}% more`
              }
              sub={`${greenRow.mean_energy_uwh.toFixed(1)} µWh vs ${baseRow.mean_energy_uwh.toFixed(1)} µWh / task`}
              tone={energySavedPct >= 0 ? 'good' : 'bad'}
            />
            <ImpactTile
              icon={<Clock className="h-4 w-4 text-[#1A6B8A]" />}
              label="Latency Speedup"
              headline={`${speedup.toFixed(2)}×`}
              sub={`${greenRow.mean_latency_s.toFixed(2)} s vs ${baseRow.mean_latency_s.toFixed(2)} s / task`}
              tone={speedup >= 1 ? 'info' : 'bad'}
            />
          </div>

          {/* Real-World Environmental Impact Simulator */}
          <ExportableCard
            title="Real-World Environmental Impact Projection"
            subtitle={`Linear annual projection from your measured per-task delta (${deltaEnergyUwh >= 0 ? '−' : '+'}${Math.abs(deltaEnergyUwh).toFixed(1)} µWh/task) vs. ${baseLabel}.`}
            filename={`greenagent_env_impact_${baselineKey}`}
            extraActions={
              <div className="flex flex-wrap items-center gap-1 rounded-full bg-[#F3F7F4] p-0.5 font-mono text-[10.5px]">
                {SCALE_PRESETS.map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setTasksPerDay(n)}
                    className={`rounded-full px-2.5 py-1 transition ${
                      tasksPerDay === n
                        ? 'bg-[#0E7A56] font-semibold text-white'
                        : 'text-[#4C665E] hover:text-[#0B2A22]'
                    }`}
                  >
                    {n.toLocaleString()}/day
                  </button>
                ))}
              </div>
            }
          >
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <EcoEquivalent
                icon={<Leaf className="h-4 w-4 text-[#0E7A56]" />}
                label="Annual Energy Saved"
                value={`${annualKwhSaved >= 0 ? '' : '−'}${Math.abs(annualKwhSaved).toFixed(1)} kWh`}
                sub={`${(annualTasks / 1_000_000).toFixed(2)}M tasks / yr`}
                positive={annualKwhSaved >= 0}
              />
              <EcoEquivalent
                icon={<Smartphone className="h-4 w-4 text-[#1A6B8A]" />}
                label="Phone Charges Equiv."
                value={`${Math.abs(Math.round(phoneCharges)).toLocaleString()}`}
                sub="~12 Wh per full charge"
                positive={phoneCharges >= 0}
              />
              <EcoEquivalent
                icon={<Lightbulb className="h-4 w-4 text-[#C87A1A]" />}
                label="10W LED Bulb Hours"
                value={`${Math.abs(Math.round(ledBulbHours)).toLocaleString()} h`}
                sub="Continuous lighting equiv."
                positive={ledBulbHours >= 0}
              />
              <EcoEquivalent
                icon={<Car className="h-4 w-4 text-[#0E7A56]" />}
                label="Car Travel Avoided"
                value={`${Math.abs(kmDrivingAvoided).toFixed(0)} km`}
                sub={`${Math.abs(annualKgCo2Saved).toFixed(1)} kg CO₂eq (${Math.round(170)} g/km)`}
                positive={annualKgCo2Saved >= 0}
              />
            </div>
          </ExportableCard>

          {/* 2 Publication Bar Charts with Interactive Topic Filter */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <ExportableCard
              title={`GreenAgent vs. ${baseLabel}`}
              subtitle="Lower bars indicate less energy, lower carbon, and faster response time."
              filename={`greenagent_vs_${baselineKey}`}
            >
              <div className="h-[280px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={h2hData} barGap={8}>
                    <CartesianGrid vertical={false} stroke="#E4ECE8" />
                    <XAxis dataKey="metric" tick={{ fontSize: 11.5, fill: '#2B423B' }} axisLine={{ stroke: '#C8D6D0' }} tickLine={false} />
                    <YAxis tick={{ fontSize: 11, fill: '#4C665E' }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: 11.5, paddingTop: 8 }} />
                    <Bar dataKey="GreenAgent" name={greenRow.label} fill="#0E7A56" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="Baseline" name={baseLabel} fill="#93A8A1" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ExportableCard>

            <ExportableCard
              title="Accuracy by Topic — Why No Single Model Wins"
              subtitle="Filter a specific domain to inspect which local model leads."
              filename="greenagent_domain_specialization"
              extraActions={
                <div className="flex flex-wrap gap-1 rounded-full bg-[#F3F7F4] p-0.5 text-[10.5px]">
                  {DOMAIN_FILTERS.map((df) => (
                    <button
                      key={df.key}
                      type="button"
                      onClick={() => setDomainFilter(df.key)}
                      className={`rounded-full px-2.5 py-0.5 font-medium transition ${
                        domainFilter === df.key
                          ? 'bg-[#0B2A22] text-white'
                          : 'text-[#4C665E] hover:text-[#0B2A22]'
                      }`}
                    >
                      {df.label}
                    </button>
                  ))}
                </div>
              }
            >
              <div className="h-[280px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={domainData} barGap={6}>
                    <CartesianGrid vertical={false} stroke="#E4ECE8" />
                    <XAxis dataKey="topic" tick={{ fontSize: 11.5, fill: '#2B423B' }} axisLine={{ stroke: '#C8D6D0' }} tickLine={false} />
                    <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: '#4C665E' }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: 11.5, paddingTop: 8 }} />
                    {detail.model_overview.map((m, i) => (
                      <Bar
                        key={m.model}
                        dataKey={m.model}
                        name={m.model}
                        fill={DOMAIN_COLORS[i % DOMAIN_COLORS.length]}
                        radius={[6, 6, 0, 0]}
                      />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ExportableCard>
          </div>

          {/* Head-to-Head Scorecard */}
          <ExportableCard
            title="Head-to-Head Scorecard"
            subtitle={`Direct comparison across n=${detail.complete_problem_count} verified tasks at τ=${threshold.toFixed(2)}.`}
            filename={`greenagent_scorecard_vs_${baselineKey}`}
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13px]">
                <thead>
                  <tr className="border-b border-[#0B2A22]/10 font-mono text-[10.5px] uppercase tracking-wider text-[#4C665E]">
                    <th className="py-3 pr-4">Metric</th>
                    <th className="py-3 pr-4 text-[#0E7A56]">{greenRow.label}</th>
                    <th className="py-3 pr-4 text-[#4C665E]">{baseLabel}</th>
                    <th className="hidden w-48 py-3 pr-4 sm:table-cell">Relative Scale</th>
                    <th className="py-3 text-right">Outcome</th>
                  </tr>
                </thead>
                <tbody className="receipt-mono divide-y divide-[#0B2A22]/[0.06]">
                  <ScoreRow
                    label="Correct Answers (%)"
                    ours={`${greenRow.accuracy_pct.toFixed(1)}%`}
                    theirs={`${baseRow.accuracy_pct.toFixed(1)}%`}
                    ourVal={greenRow.accuracy_pct}
                    theirVal={baseRow.accuracy_pct}
                    verdict={accDiff > 0 ? 'win' : accDiff === 0 ? 'tie' : 'loss'}
                    delta={accDiff === 0 ? 'Tie' : `${accDiff > 0 ? '+' : ''}${accDiff.toFixed(1)} pts`}
                  />
                  <ScoreRow
                    label="Mean Energy / Task"
                    ours={`${greenRow.mean_energy_uwh.toFixed(1)} µWh`}
                    theirs={`${baseRow.mean_energy_uwh.toFixed(1)} µWh`}
                    ourVal={greenRow.mean_energy_uwh}
                    theirVal={baseRow.mean_energy_uwh}
                    verdict={energySavedPct > 0.2 ? 'win' : energySavedPct < -0.2 ? 'loss' : 'tie'}
                    delta={energySavedPct >= 0 ? `${energySavedPct.toFixed(1)}% saved` : `${Math.abs(energySavedPct).toFixed(1)}% more`}
                  />
                  <ScoreRow
                    label="Est. Carbon / Task"
                    ours={`${greenRow.mean_carbon_mg.toFixed(1)} mg CO₂`}
                    theirs={`${baseRow.mean_carbon_mg.toFixed(1)} mg CO₂`}
                    ourVal={greenRow.mean_carbon_mg}
                    theirVal={baseRow.mean_carbon_mg}
                    verdict={greenRow.mean_carbon_mg < baseRow.mean_carbon_mg ? 'win' : greenRow.mean_carbon_mg === baseRow.mean_carbon_mg ? 'tie' : 'loss'}
                    delta={`${baseRow.mean_carbon_mg - greenRow.mean_carbon_mg >= 0 ? '−' : '+'}${Math.abs(baseRow.mean_carbon_mg - greenRow.mean_carbon_mg).toFixed(1)} mg`}
                  />
                  <ScoreRow
                    label="Mean Latency / Task"
                    ours={`${greenRow.mean_latency_s.toFixed(2)} s`}
                    theirs={`${baseRow.mean_latency_s.toFixed(2)} s`}
                    ourVal={greenRow.mean_latency_s}
                    theirVal={baseRow.mean_latency_s}
                    verdict={speedup > 1.01 ? 'win' : speedup < 0.99 ? 'loss' : 'tie'}
                    delta={`${speedup.toFixed(2)}×`}
                  />
                  <ScoreRow
                    label="p95 Latency"
                    ours={greenRow.p95_latency_s ? `${greenRow.p95_latency_s.toFixed(2)} s` : '—'}
                    theirs={baseRow.p95_latency_s ? `${baseRow.p95_latency_s.toFixed(2)} s` : '—'}
                    ourVal={greenRow.p95_latency_s ?? 0}
                    theirVal={baseRow.p95_latency_s ?? 0}
                    verdict={(greenRow.p95_latency_s ?? 0) <= (baseRow.p95_latency_s ?? 0) ? 'win' : 'loss'}
                    delta={(greenRow.p95_latency_s ?? 0) <= (baseRow.p95_latency_s ?? 0) ? 'Lower tail' : 'Higher tail'}
                  />
                </tbody>
              </table>
            </div>
          </ExportableCard>

          {/* Clickable Interactive 2D Pareto Frontier — Collision-Free Leader Labels */}
          <ExportableCard
            title="Interactive Accuracy × Energy Pareto Frontier"
            subtitle="Click any runnable baseline dot (or legend pill below) to switch your comparison target."
            filename="greenagent_pareto_frontier"
          >
            {(() => {
              const colorForPolicy = (p: PolicyRow) => {
                if (p.policy === 'green_adaptive' && !p.label.toLowerCase().includes('direct')) return '#0E7A56'
                if (p.policy === 'green_adaptive') return '#1FB881'
                if (p.policy === 'cascade_small') return '#1A6B8A'
                if (p.policy === 'complexity_rule') return '#64748B'
                if (p.policy === 'largest_baseline') return '#B84434'
                if (p.policy === 'smallest_only') return '#7C6F9F'
                return '#C87A1A'
              }

              // Compute collision-free horizontal/vertical callout positions using short crisp labels
              const shortName = (p: PolicyRow) => {
                if (p.policy === 'oracle') return 'Best Possible*'
                if (p.policy === 'green_adaptive' && !p.label.toLowerCase().includes('direct')) return 'GreenAgent (+Retry)'
                if (p.policy === 'green_adaptive') return 'GreenAgent (Direct)'
                if (p.policy === 'cascade_small') return 'Try Small First'
                if (p.policy === 'complexity_rule') return 'Static Rules'
                if (p.policy === 'largest_baseline') return 'Always Largest'
                if (p.policy === 'smallest_only') return 'Always Smallest'
                return p.label
              }

              const placed = policies.map((p) => {
                const cx = xOf(p.mean_energy_uwh)
                const cy = yOf(p.accuracy_pct)
                // Place clustered top-right points cleanly into staggered slots with leader lines
                let lx = cx
                let ly = cy - 18
                let anchor: 'start' | 'middle' | 'end' = 'middle'
                if (p.policy === 'green_adaptive' && !p.label.toLowerCase().includes('direct')) {
                  lx = cx - 18
                  ly = cy - 30
                  anchor = 'end'
                } else if (p.policy === 'cascade_small') {
                  lx = cx + 22
                  ly = cy - 26
                  anchor = 'start'
                } else if (p.policy === 'complexity_rule') {
                  lx = cx + 26
                  ly = cy + 8
                  anchor = 'start'
                } else if (p.policy === 'green_adaptive') {
                  lx = cx - 18
                  ly = cy + 24
                  anchor = 'end'
                } else if (p.policy === 'oracle') {
                  lx = cx
                  ly = cy - 20
                  anchor = 'middle'
                } else if (p.policy === 'largest_baseline') {
                  lx = cx
                  ly = cy + 26
                  anchor = 'middle'
                } else if (p.policy === 'smallest_only') {
                  lx = cx + 12
                  ly = cy - 18
                  anchor = 'start'
                }
                return { p, cx, cy, lx, ly, anchor, col: colorForPolicy(p), name: shortName(p) }
              })

              return (
                <>
                  <div className="w-full overflow-x-auto">
                    <svg viewBox={`0 0 ${W} ${H + 14}`} className="h-auto w-full min-w-[660px]">
                      <defs>
                        <linearGradient id="ecoOptZone" x1="0" y1="0" x2="1" y2="1">
                          <stop offset="0%" stopColor="#0E7A56" stopOpacity="0.09" />
                          <stop offset="100%" stopColor="#0E7A56" stopOpacity="0" />
                        </linearGradient>
                      </defs>
                      <rect x={PAD.l} y={PAD.t} width={(W - PAD.l - PAD.r) * 0.5} height={(H - PAD.t - PAD.b) * 0.44} fill="url(#ecoOptZone)" rx="10" />
                      <text x={PAD.l + 12} y={PAD.t + 16} fontSize="9.5" fontFamily="JetBrains Mono" fill="#0E7A56" fontWeight="600">
                        OPTIMAL REGION
                      </text>

                      {[minA, 50, 60, 70, 80, 90, 100]
                        .filter((v) => v >= minA && v <= 100)
                        .map((v) => (
                          <g key={v}>
                            <line x1={PAD.l} y1={yOf(v)} x2={W - PAD.r} y2={yOf(v)} stroke="#E4ECE8" strokeDasharray="3 4" />
                            <text x={PAD.l - 10} y={yOf(v) + 4} textAnchor="end" fontSize="10" fontFamily="JetBrains Mono" fill="#4C665E">
                              {v}%
                            </text>
                          </g>
                        ))}
                      {[0, 0.25, 0.5, 0.75, 1].map((f) => {
                        const val = Math.round(maxE * f)
                        return (
                          <g key={f}>
                            <line x1={xOf(val)} y1={PAD.t} x2={xOf(val)} y2={H - PAD.b} stroke="#EFF4F1" />
                            <text x={xOf(val)} y={H - PAD.b + 16} textAnchor="middle" fontSize="10" fontFamily="JetBrains Mono" fill="#4C665E">
                              {val}
                            </text>
                          </g>
                        )
                      })}
                      <text x={(W + PAD.l - PAD.r) / 2} y={H - 4} textAnchor="middle" fontSize="10" fontFamily="JetBrains Mono" fill="#0B2A22">
                        Mean Energy per Task (µWh) — lower is greener
                      </text>

                      {/* Pareto Frontier */}
                      <path d={frontierPath} fill="none" stroke="#0E7A56" strokeWidth="1.75" strokeDasharray="5 5" strokeOpacity="0.5" />

                      {/* Active Delta Vector Line */}
                      <line
                        x1={xOf(baseRow.mean_energy_uwh)}
                        y1={yOf(baseRow.accuracy_pct)}
                        x2={xOf(greenRow.mean_energy_uwh)}
                        y2={yOf(greenRow.accuracy_pct)}
                        stroke="#0B2A22"
                        strokeWidth="1.6"
                        strokeDasharray="3 3"
                        opacity="0.6"
                      />

                      {/* Subtle leader lines */}
                      {placed.map(({ p, cx, cy, lx, ly }) => (
                        <line
                          key={`l-${p.label}`}
                          x1={cx}
                          y1={cy}
                          x2={lx}
                          y2={ly + (ly < cy ? 3 : -8)}
                          stroke="#93A8A1"
                          strokeWidth="1"
                          strokeOpacity="0.7"
                        />
                      ))}

                      {/* Dots */}
                      {placed.map(({ p, cx, cy, col }) => {
                        const isGreen = p.label === greenRow.label
                        const isPartner = p.policy === baselineKey
                        const isTheo = p.policy === 'oracle'
                        const clickable = ['largest_baseline', 'complexity_rule', 'cascade_small', 'smallest_only'].includes(p.policy)
                        return (
                          <g
                            key={`d-${p.label}`}
                            onClick={() => clickable && setBaselineKey(p.policy)}
                            style={{ cursor: clickable ? 'pointer' : 'default' }}
                          >
                            <title>{`${p.label}\nAccuracy: ${p.accuracy_pct.toFixed(1)}%\nEnergy: ${p.mean_energy_uwh.toFixed(1)} µWh\nLatency: ${p.mean_latency_s.toFixed(2)} s`}</title>
                            {(isGreen || isPartner) && (
                              <circle cx={cx} cy={cy} r={isGreen ? 14 : 11} fill={col} fillOpacity="0.18" />
                            )}
                            <circle
                              cx={cx}
                              cy={cy}
                              r={isGreen ? 7.5 : isPartner ? 6.5 : 5.5}
                              fill={isTheo ? '#FFFFFF' : col}
                              stroke={isTheo ? '#C87A1A' : '#FFFFFF'}
                              strokeWidth={isTheo ? 2.4 : 1.7}
                            />
                          </g>
                        )
                      })}

                      {/* Clean Haloed Labels */}
                      {placed.map(({ p, lx, ly, anchor, name, col }) => {
                        const isGreen = p.label === greenRow.label
                        const isPartner = p.policy === baselineKey
                        return (
                          <text
                            key={`t-${p.label}`}
                            x={lx}
                            y={ly}
                            textAnchor={anchor}
                            fontSize="10.5"
                            fontWeight={isGreen || isPartner ? '700' : '600'}
                            fontFamily="Plus Jakarta Sans"
                            fill={isGreen ? '#0E7A56' : '#0B2A22'}
                            stroke="#FFFFFF"
                            strokeWidth="4"
                            paintOrder="stroke"
                            strokeLinejoin="round"
                          >
                            {name}
                            <tspan fill={col} fontFamily="JetBrains Mono" fontSize="9.5" fontWeight="500">
                              {' '}
                              {p.mean_energy_uwh.toFixed(0)}µWh
                            </tspan>
                          </text>
                        )
                      })}
                    </svg>
                  </div>

                  {/* Interactive Legend Bar */}
                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#0B2A22]/[0.07] pt-3">
                    {placed.map(({ p, col, name }) => {
                      const clickable = ['largest_baseline', 'complexity_rule', 'cascade_small', 'smallest_only'].includes(p.policy)
                      const active = p.policy === baselineKey
                      return (
                        <button
                          key={`leg-${p.label}`}
                          type="button"
                          disabled={!clickable}
                          onClick={() => clickable && setBaselineKey(p.policy)}
                          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                            active
                              ? 'border-[#0B2A22] bg-[#F3F7F4] text-[#0B2A22] font-semibold'
                              : clickable
                                ? 'border-[#0B2A22]/10 bg-white text-[#4C665E] hover:border-[#0E7A56]/40 hover:text-[#0B2A22]'
                                : 'border-transparent bg-[#F7FAF8] text-[#4C665E] cursor-default'
                          }`}
                        >
                          <span
                            className="h-2.5 w-2.5 rounded-full"
                            style={{
                              backgroundColor: p.policy === 'oracle' ? '#FFFFFF' : col,
                              border: p.policy === 'oracle' ? '2px solid #C87A1A' : 'none',
                            }}
                          />
                          <span>{name}</span>
                          <span className="font-mono text-[10px] text-[#668077]">
                            {p.accuracy_pct.toFixed(1)}%
                          </span>
                        </button>
                      )
                    })}
                  </div>
                </>
              )
            })()}
          </ExportableCard>
        </>
      ) : loadingList || loadingThreshold || (selectedId && !detail) ? (
        <EcoLoader
          label="Loading comparison matrix…"
          sublabel="Fetching verified Carbon Lab runs and Pareto points"
        />
      ) : (
        <div className="prism-surface p-12 text-center">
          <div className="font-display text-[20px] font-bold text-[#0B2A22]">No completed Carbon Lab run yet</div>
          <p className="mt-1 text-xs text-[#4C665E]">
            Run a suite in <strong>Carbon Lab</strong> to populate this interactive comparison.
          </p>
        </div>
      )}

      {/* Optional Individual Live Task Baseline */}
      {comparison && (
        <ExportableCard
          title="Selected Task — Live Same-Task Baseline"
          subtitle={`Reference policy: ${comparison.baseline_type}`}
          filename="greenagent_paired_baseline"
          headerBadges={
            comparison.energy_saved_pct !== null ? (
              <span className={`rounded-full px-3 py-1 font-mono text-[10.5px] font-semibold ${comparison.energy_saved_pct >= 0 ? 'bg-[#E6F5EE] text-[#0E7A56]' : 'bg-[#FBECEB] text-[#B84434]'}`}>
                {comparison.energy_saved_pct >= 0 ? '−' : '+'}
                {Math.abs(comparison.energy_saved_pct).toFixed(1)}% energy
              </span>
            ) : undefined
          }
        >
          <div className="grid grid-cols-2 gap-4 text-[12px] sm:grid-cols-4">
            <div>
              <div className="font-mono text-[9.5px] uppercase text-[#4C665E]">Energy</div>
              <div className="receipt-mono font-mono font-semibold text-[#0B2A22]">{formatKwh(comparison.adaptive_energy_kwh)}</div>
              <div className="font-mono text-[10px] text-[#6B827A]">vs {formatKwh(comparison.baseline_energy_kwh)}</div>
            </div>
            <div>
              <div className="font-mono text-[9.5px] uppercase text-[#4C665E]">Carbon</div>
              <div className="receipt-mono font-mono font-semibold text-[#0B2A22]">{formatCarbon(comparison.adaptive_carbon_kg)}</div>
              <div className="font-mono text-[10px] text-[#6B827A]">saved {formatCarbon(comparison.carbon_saved_kg)}</div>
            </div>
            <div>
              <div className="font-mono text-[9.5px] uppercase text-[#4C665E]">Latency</div>
              <div className="receipt-mono font-mono font-semibold text-[#0B2A22]">{formatLatency(comparison.adaptive_latency_ms)}</div>
              <div className="font-mono text-[10px] text-[#6B827A]">vs {formatLatency(comparison.baseline_latency_ms)}</div>
            </div>
            <div>
              <div className="font-mono text-[9.5px] uppercase text-[#4C665E]">Saved</div>
              <div className="receipt-mono font-mono font-semibold text-[#0E7A56]">{formatPct(comparison.energy_saved_pct)}</div>
            </div>
          </div>
        </ExportableCard>
      )}

      {metrics && metrics.measured_baseline_count > 0 && (
        <div className="px-1 font-mono text-[11px] text-[#4C665E]">
          {metrics.measured_baseline_count} individual Orchestrate task(s) also include paired same-task baselines ({formatPct(metrics.paired_energy_saved_pct)} aggregate saved).
        </div>
      )}
    </div>
  )
}

function ImpactTile({
  icon,
  label,
  headline,
  sub,
  tone,
}: {
  icon: React.ReactNode
  label: string
  headline: string
  sub: string
  tone: 'good' | 'info' | 'bad'
}) {
  const numColor = tone === 'good' ? 'text-[#0E7A56]' : tone === 'info' ? 'text-[#1A6B8A]' : 'text-[#B84434]'
  const bar = tone === 'good' ? 'bg-[#0E7A56]' : tone === 'info' ? 'bg-[#1A6B8A]' : 'bg-[#B84434]'
  return (
    <div className="prism-surface prism-surface-hover animate-fade-up relative overflow-hidden p-5">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-[#4C665E]">
          {label}
        </span>
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F3F7F4]">
          {icon}
        </span>
      </div>
      <div className={`receipt-mono mt-2 font-display text-[34px] font-bold leading-none tracking-[-0.03em] ${numColor}`}>
        {headline}
      </div>
      <div className="mt-2 text-[12px] text-[#4C665E]">{sub}</div>
      <span className={`absolute inset-x-0 bottom-0 h-[3px] ${bar}`} />
    </div>
  )
}

function EcoEquivalent({
  icon,
  label,
  value,
  sub,
  positive,
}: {
  icon: React.ReactNode
  label: string
  value: string
  sub: string
  positive: boolean
}) {
  return (
    <div className={`rounded-2xl p-4 transition ${positive ? 'bg-[#F3F7F4]' : 'bg-[#FBECEB]'}`}>
      <div className="flex items-center gap-2 text-[11px] font-semibold text-[#4C665E]">
        {icon}
        <span>{label}</span>
      </div>
      <div className={`receipt-mono mt-2 font-display text-[24px] font-bold leading-none ${positive ? 'text-[#0B2A22]' : 'text-[#B84434]'}`}>
        {value}
      </div>
      <div className="mt-1.5 text-[11px] text-[#5E7870]">{sub}</div>
    </div>
  )
}

function ScoreRow({
  label,
  ours,
  theirs,
  ourVal,
  theirVal,
  verdict,
  delta,
}: {
  label: string
  ours: string
  theirs: string
  ourVal: number
  theirVal: number
  verdict: 'win' | 'tie' | 'loss'
  delta: string
}) {
  const max = Math.max(ourVal, theirVal, 0.001)
  const ourPct = Math.min(100, (ourVal / max) * 100)
  const theirPct = Math.min(100, (theirVal / max) * 100)
  const badge =
    verdict === 'win'
      ? 'bg-[#E6F5EE] text-[#0E7A56]'
      : verdict === 'tie'
        ? 'bg-[#EDF3F0] text-[#3B554D]'
        : 'bg-[#FBECEB] text-[#B84434]'

  return (
    <tr className="transition hover:bg-[#F7FAF8]">
      <td className="py-3.5 pr-4 font-sans font-semibold text-[#0B2A22]">{label}</td>
      <td className="py-3.5 pr-4 font-mono font-semibold text-[#0E7A56]">{ours}</td>
      <td className="py-3.5 pr-4 font-mono text-[#4C665E]">{theirs}</td>
      <td className="hidden py-3.5 pr-4 sm:table-cell">
        <div className="space-y-1.5">
          <div className="h-2 w-full overflow-hidden rounded-full bg-[#E6ECE9]">
            <div
              className="h-full rounded-full bg-[#0E7A56] transition-all duration-500 ease-out"
              style={{ width: `${ourPct}%` }}
            />
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-[#E6ECE9]">
            <div
              className="h-full rounded-full bg-[#93A8A1] transition-all duration-500 ease-out"
              style={{ width: `${theirPct}%` }}
            />
          </div>
        </div>
      </td>
      <td className="py-3.5 text-right">
        <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-sans text-[11px] font-semibold ${badge}`}>
          {verdict === 'win' ? <CheckCircle2 className="h-3 w-3" /> : verdict === 'tie' ? <Minus className="h-3 w-3" /> : null}
          {delta}
        </span>
      </td>
    </tr>
  )
}
