import { formatCarbon, formatKwh, formatLatency, formatPct } from '../api'
import type { MetricsResponse } from '../types'

export function KpiCards({ metrics }: { metrics: MetricsResponse | null }) {
  const hasPaired = (metrics?.measured_baseline_count ?? 0) > 0
  const savingsText = hasPaired
    ? formatPct(metrics?.paired_energy_saved_pct)
    : metrics?.estimated_reference_savings_pct !== null &&
        metrics?.estimated_reference_savings_pct !== undefined
      ? `~${formatPct(metrics.estimated_reference_savings_pct)}`
      : '—'
  const utilPct = Math.min(100, metrics?.carbon_budget?.utilization_pct ?? 0)

  const items = [
    {
      label: 'Energy Saved',
      value: savingsText,
      sub: hasPaired ? `${metrics?.measured_baseline_count} paired` : 'vs largest avg',
      accent: 'text-[#0E7A56]',
      bar: 'bg-[#0E7A56]',
    },
    {
      label: 'Accepted Rate',
      value: formatPct(metrics?.quality_success_rate),
      sub: `${formatPct(metrics?.escalation_rate)} escalated`,
      accent: 'text-[#0B2A22]',
      bar: 'bg-[#1FB881]',
    },
    {
      label: 'Total Tasks',
      value: metrics ? String(metrics.total_tasks) : '—',
      sub: metrics ? `${metrics.completed_tasks} ok · ${metrics.failed_tasks} err` : 'Loading',
      accent: 'text-[#0B2A22]',
      bar: 'bg-[#1A6B8A]',
    },
    {
      label: 'Total Energy',
      value: metrics ? formatKwh(metrics.total_energy_kwh) : '—',
      sub: 'CPU + RAM sensor',
      accent: 'text-[#0E7A56]',
      bar: 'bg-[#0E7A56]/60',
    },
    {
      label: 'Carbon CO₂eq',
      value: metrics ? formatCarbon(metrics.total_carbon_kg) : '—',
      sub: 'Regional grid',
      accent: 'text-[#1A6B8A]',
      bar: 'bg-[#1A6B8A]/60',
    },
    {
      label: 'Latency / Budget',
      value: metrics ? formatLatency(metrics.avg_latency_ms) : '—',
      sub: `1h budget ${utilPct.toFixed(0)}%`,
      accent: 'text-[#0B2A22]',
      bar: 'bg-[#C87A1A]',
    },
  ]

  return (
    <section
      aria-label="Live biosphere telemetry"
      className="animate-fade-up grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6"
    >
      {items.map((it) => (
        <div
          key={it.label}
          className="prism-surface prism-surface-hover relative overflow-hidden px-4 py-3.5"
        >
          <div className="font-mono text-[9.5px] font-semibold uppercase tracking-[0.12em] text-[#4C665E]">
            {it.label}
          </div>
          <div className={`receipt-mono mt-1 font-display text-[21px] font-bold leading-tight tracking-[-0.025em] ${it.accent}`}>
            {it.value}
          </div>
          <div className="mt-0.5 truncate font-mono text-[9.5px] text-[#668077]">{it.sub}</div>
          <span className={`absolute inset-x-0 bottom-0 h-[2.5px] ${it.bar}`} />
        </div>
      ))}
    </section>
  )
}
