import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { MetricsResponse } from '../types'
import { ExportableCard } from './ExportableCard'

const COMPLEXITY_COLORS: Record<string, string> = {
  low: '#0E7A56',
  medium: '#C87A1A',
  high: '#0B2A22',
}

const TOOLTIP_STYLE = {
  backgroundColor: 'rgba(255,255,255,0.96)',
  border: '1px solid rgba(20,32,28,0.1)',
  borderRadius: '12px',
  fontSize: '12px',
  fontFamily: '"JetBrains Mono", monospace',
  color: '#0B2A22',
}

export function ChartsPanel({ metrics }: { metrics: MetricsResponse | null }) {
  if (!metrics || metrics.completed_tasks === 0) {
    return (
      <div className="prism-surface p-12 text-center">
        <div className="text-[19px] font-semibold text-[#0B2A22]">No telemetry yet</div>
        <p className="mt-1 text-xs text-[#4C665E]">Refract a task in <strong>Orchestrate</strong> to populate charts.</p>
      </div>
    )
  }

  const timeData = metrics.timeseries.map((pt, i) => ({
    label: `#${i + 1}`,
    energy_mwh: pt.energy_kwh !== null ? Number((pt.energy_kwh * 1_000_000).toFixed(2)) : null,
    baseline_mwh:
      pt.baseline_energy_kwh !== null
        ? Number((pt.baseline_energy_kwh * 1_000_000).toFixed(2))
        : null,
    carbon_mg: pt.carbon_g !== null ? Number((pt.carbon_g * 1000).toFixed(3)) : null,
    model: pt.model,
    latency_s: Number((pt.latency_ms / 1000).toFixed(2)),
  }))

  const modelData = metrics.model_stats
    .filter((m) => m.run_count > 0 || m.configured_tier)
    .map((m) => ({
      model: m.model.replace('qwen2.5:', 'qwen '),
      avg_energy_uwh: m.avg_energy_kwh !== null ? Number((m.avg_energy_kwh * 1_000_000).toFixed(2)) : 0,
      avg_latency_s: m.avg_latency_ms !== null ? Number((m.avg_latency_ms / 1000).toFixed(2)) : 0,
      quality_pct: m.avg_quality_score !== null ? Number((m.avg_quality_score * 100).toFixed(1)) : 0,
      runs: m.run_count,
    }))

  const complexityData = Object.entries(metrics.complexity_distribution).map(([name, value]) => ({
    name: name.toUpperCase(),
    value,
    key: name,
  }))

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[22px] font-bold tracking-[-0.02em] text-[#0B2A22]">
          Longitudinal Energy &amp; Carbon
        </h1>
        <p className="mt-0.5 text-[12.5px] text-[#4C665E]">
          Measured per-task energy draw, carbon emissions, and observed model performance.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <ExportableCard
          title="Energy per Task (µWh)"
          subtitle="Adaptive energy draw versus paired largest-model baseline."
          filename="greenagent_energy_per_task"
        >
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={timeData}>
                <CartesianGrid vertical={false} stroke="rgba(20,32,28,0.07)" />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#4C665E', fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#4C665E', fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: 10.5, fontFamily: 'JetBrains Mono', paddingTop: 8 }} />
                <Line type="monotone" dataKey="energy_mwh" name="GreenAgent (µWh)" stroke="#0E7A56" strokeWidth={2.25} dot={{ r: 3, fill: '#0E7A56' }} connectNulls />
                <Line type="monotone" dataKey="baseline_mwh" name="Baseline (µWh)" stroke="#0B2A22" strokeDasharray="4 4" strokeWidth={1.75} dot={{ r: 2.5, fill: '#0B2A22' }} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ExportableCard>

        <ExportableCard
          title="Carbon per Task (mg CO₂eq)"
          subtitle="Hardware energy draw × regional grid intensity."
          filename="greenagent_carbon_per_task"
        >
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={timeData}>
                <CartesianGrid vertical={false} stroke="rgba(20,32,28,0.07)" />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#4C665E', fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#4C665E', fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="carbon_mg" name="CO₂eq (mg)" fill="#0B2A22" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ExportableCard>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <ExportableCard
          title="Model Comparison"
          subtitle="Mean energy (µWh), latency (s), and heuristic quality (%)."
          filename="greenagent_model_comparison"
          className="lg:col-span-8"
        >
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={modelData} barGap={5}>
                <CartesianGrid vertical={false} stroke="rgba(20,32,28,0.07)" />
                <XAxis dataKey="model" tick={{ fontSize: 11, fill: '#0B2A22', fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#4C665E', fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: 10.5, fontFamily: 'JetBrains Mono', paddingTop: 8 }} />
                <Bar dataKey="avg_energy_uwh" name="Avg Energy (µWh)" fill="#0E7A56" radius={[6, 6, 0, 0]} />
                <Bar dataKey="avg_latency_s" name="Avg Latency (s)" fill="#0B2A22" radius={[6, 6, 0, 0]} />
                <Bar dataKey="quality_pct" name="Avg Quality (%)" fill="#C87A1A" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ExportableCard>

        <ExportableCard
          title="Complexity Split"
          subtitle="Zero-LLM rule-based classifier."
          filename="greenagent_complexity_distribution"
          className="lg:col-span-4"
        >
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={complexityData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={82}
                  paddingAngle={3}
                  stroke="#FFFFFF"
                  strokeWidth={2}
                  label={({ name, value }) => `${name}: ${value}`}
                >
                  {complexityData.map((entry) => (
                    <Cell key={entry.key} fill={COMPLEXITY_COLORS[entry.key] ?? '#7C8C86'} />
                  ))}
                </Pie>
                <Tooltip contentStyle={TOOLTIP_STYLE} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </ExportableCard>
      </div>

      <ExportableCard
        title="Observed Model Summary"
        subtitle="Aggregated runs persisted in SQLite."
        filename="greenagent_model_telemetry_table"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12.5px]">
            <thead>
              <tr className="border-b border-[#0B2A22]/10 font-mono text-[10px] uppercase text-[#4C665E]">
                <th className="py-2.5 pr-4">Model</th>
                <th className="py-2.5 pr-4">Tier</th>
                <th className="py-2.5 pr-4 text-right">Runs</th>
                <th className="py-2.5 pr-4 text-right">Accept</th>
                <th className="py-2.5 pr-4 text-right">Avg / p95</th>
                <th className="py-2.5 pr-4 text-right">Energy</th>
                <th className="py-2.5 pr-4 text-right">Q</th>
                <th className="py-2.5 text-right">Tok/s</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#0B2A22]/[0.06]">
              {metrics.model_stats.map((m) => (
                <tr key={m.model} className="hover:bg-white/60">
                  <td className="py-2.5 pr-4 font-mono text-xs font-semibold text-[#0B2A22]">
                    {m.model}
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-[10.5px] uppercase text-[#4C665E]">{m.tier}</td>
                  <td className="receipt-mono py-2.5 pr-4 text-right font-mono">{m.run_count}</td>
                  <td className="receipt-mono py-2.5 pr-4 text-right font-mono">
                    {m.acceptance_rate !== null ? `${m.acceptance_rate}%` : '—'}
                  </td>
                  <td className="receipt-mono py-2.5 pr-4 text-right font-mono">
                    {m.avg_latency_ms !== null
                      ? `${(m.avg_latency_ms / 1000).toFixed(2)}s / ${((m.p95_latency_ms ?? 0) / 1000).toFixed(2)}s`
                      : '—'}
                  </td>
                  <td className="receipt-mono py-2.5 pr-4 text-right font-mono font-semibold text-[#0E7A56]">
                    {m.avg_energy_kwh !== null ? `${(m.avg_energy_kwh * 1_000_000).toFixed(2)} µWh` : '—'}
                  </td>
                  <td className="receipt-mono py-2.5 pr-4 text-right font-mono">
                    {m.avg_quality_score !== null ? m.avg_quality_score.toFixed(2) : '—'}
                  </td>
                  <td className="receipt-mono py-2.5 text-right font-mono text-[#4C665E]">
                    {m.avg_tokens_per_second !== null ? m.avg_tokens_per_second : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ExportableCard>
    </div>
  )
}
