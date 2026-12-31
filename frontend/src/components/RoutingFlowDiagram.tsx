import { useState } from 'react'
import { formatLatency } from '../api'
import type { MetricsResponse, ModelsResponse, TaskResponse } from '../types'

interface RoutingFlowDiagramProps {
  models: ModelsResponse | null
  task: TaskResponse | null
  metrics: MetricsResponse | null
}

/**
 * Refined Sankey Energy Prism inside a clean gallery card.
 * Ribbon widths scale dynamically with observed mean energy (µWh).
 * Click any model lens node to inspect live statistics in the bottom bar.
 */
export function RoutingFlowDiagram({ models, task, metrics }: RoutingFlowDiagramProps) {
  const [selectedLens, setSelectedLens] = useState<string | null>(null)

  const tiers = models?.configured_tiers ?? {
    small: 'qwen2.5:0.5b',
    medium: 'qwen2.5:3b',
    large: 'qwen2.5:7b',
  }

  const statByModel = new Map((metrics?.model_stats ?? []).map((s) => [s.model, s]))

  const nodes = [
    { id: 'small', model: tiers.small, label: 'Small Tier', y: 58, color: '#0C5B4B' },
    { id: 'medium', model: tiers.medium, label: 'Medium Tier', y: 138, color: '#235789' },
    { id: 'large', model: tiers.large, label: 'Large Tier', y: 218, color: '#C97A16' },
  ]

  const observedEnergies = nodes.map((n) => (statByModel.get(n.model)?.avg_energy_kwh ?? 0) * 1_000_000)
  const maxEnergy = Math.max(...observedEnergies, 1)
  const ribbonWidth = (idx: number, base: number) => {
    const e = observedEnergies[idx]
    if (e <= 0) return base
    return Math.round(5 + (e / maxEnergy) * 18)
  }

  const visited = new Set<string>()
  const escalatedFrom = new Set<string>()
  if (task) {
    for (const a of task.attempts) {
      if (!a.is_baseline) {
        visited.add(a.model)
        if (a.escalation_reason) escalatedFrom.add(a.model)
      }
    }
    if (task.routing_decision?.selected_model) visited.add(task.routing_decision.selected_model)
    if (task.final_model) visited.add(task.final_model)
  }

  const finalModel = task?.final_model ?? task?.routing_decision?.selected_model ?? null
  const activeRun = Boolean(task && !['completed', 'failed'].includes(task.status))
  const inspectedNode = nodes.find((n) => n.model === selectedLens) ?? null
  const inspectedStat = inspectedNode ? statByModel.get(inspectedNode.model) : null

  return (
    <section className="prism-surface overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ECF0EE] px-6 py-4">
        <div>
          <h2 className="text-[16px] font-bold tracking-[-0.015em] text-[#14201C]">
            {task
              ? `Energy Prism — ${task.complexity?.level?.toUpperCase() ?? 'Task'} → ${finalModel ?? 'routing…'}`
              : 'Energy Prism'}
          </h2>
          <p className="mt-0.5 text-[12px] text-[#566660]">
            Stream thickness reflects observed mean energy (µWh) per model tier. Click any model lens for live metrics.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-[11px] font-medium text-[#566660]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#0C5B4B]" /> Small
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#235789]" /> Medium
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#C97A16]" /> Large / Escalation
          </span>
        </div>
      </div>

      <div className="px-4 py-4 sm:px-6">
        <div className="w-full overflow-x-auto">
          <svg
            viewBox="0 0 1120 276"
            className="h-auto w-full min-w-[740px]"
            role="img"
            aria-label="Energy Prism routing flow"
          >
            <defs>
              <linearGradient id="prismSmall" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#0C5B4B" stopOpacity="0.14" />
                <stop offset="100%" stopColor="#0C5B4B" stopOpacity="0.32" />
              </linearGradient>
              <linearGradient id="prismMed" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#235789" stopOpacity="0.12" />
                <stop offset="100%" stopColor="#235789" stopOpacity="0.28" />
              </linearGradient>
              <linearGradient id="prismLarge" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#C97A16" stopOpacity="0.12" />
                <stop offset="100%" stopColor="#C97A16" stopOpacity="0.28" />
              </linearGradient>
            </defs>

            {/* Proportional Energy Streams */}
            {nodes.map((n, idx) => {
              const w = ribbonWidth(idx, 6 + idx * 5)
              const isFinal = finalModel === n.model
              const isVisited = visited.has(n.model)
              const isEsc = escalatedFrom.has(n.model)
              const grad = idx === 0 ? 'url(#prismSmall)' : idx === 1 ? 'url(#prismMed)' : 'url(#prismLarge)'
              const activeStroke = isEsc ? '#C97A16' : n.color

              return (
                <g key={n.id}>
                  <path
                    d={`M 218 138 C 318 138, 336 ${n.y}, 436 ${n.y}`}
                    fill="none"
                    stroke={grad}
                    strokeWidth={w}
                    strokeOpacity={task && !isVisited ? 0.25 : 1}
                  />
                  <path
                    d={`M 684 ${n.y} C 784 ${n.y}, 802 138, 902 138`}
                    fill="none"
                    stroke={grad}
                    strokeWidth={w}
                    strokeOpacity={task && !isVisited ? 0.22 : 1}
                  />
                  {(isFinal || isVisited) && (
                    <>
                      <path
                        d={`M 218 138 C 318 138, 336 ${n.y}, 436 ${n.y}`}
                        fill="none"
                        stroke={activeStroke}
                        strokeWidth={2}
                        className={activeRun ? 'stream-active' : ''}
                      />
                      <path
                        d={`M 684 ${n.y} C 784 ${n.y}, 802 138, 902 138`}
                        fill="none"
                        stroke={activeStroke}
                        strokeWidth={2}
                        className={activeRun ? 'stream-active' : ''}
                      />
                    </>
                  )}
                </g>
              )
            })}

            {/* Escalation arc */}
            {task?.escalated && (
              <path
                d="M 996 92 C 996 14, 560 14, 560 28"
                fill="none"
                stroke="#C97A16"
                strokeWidth="1.75"
                strokeDasharray="5 5"
              />
            )}

            {/* Left Node: Classifier */}
            <g transform="translate(24, 92)">
              <rect
                width="194"
                height="92"
                rx="14"
                fill="#F6F8F7"
                stroke="#D6DDD9"
                strokeWidth="1.25"
              />
              <text x="20" y="32" fontSize="10" fontFamily="JetBrains Mono" fill="#0C5B4B" fontWeight="600">
                01 · CLASSIFIER
              </text>
              <text x="20" y="59" fontSize="22" fontFamily="Space Grotesk" fontWeight="700" fill="#14201C">
                {task?.complexity ? task.complexity.score.toFixed(2) : '0-LLM'}
              </text>
              <text x="20" y="77" fontSize="10.5" fontFamily="JetBrains Mono" fill="#566660">
                {task?.complexity ? `${task.complexity.level.toUpperCase()} complexity` : 'Rule-based scoring'}
              </text>
            </g>

            {/* Center Nodes: Clickable Model Lenses */}
            {nodes.map((n, idx) => {
              const st = statByModel.get(n.model)
              const isFinal = finalModel === n.model
              const isSel = selectedLens === n.model
              const isEsc = escalatedFrom.has(n.model)
              const avgUwh = st?.avg_energy_kwh ? (st.avg_energy_kwh * 1_000_000).toFixed(0) : null

              return (
                <g
                  key={n.id}
                  transform={`translate(436, ${n.y - 30})`}
                  onClick={() => setSelectedLens((cur) => (cur === n.model ? null : n.model))}
                  style={{ cursor: 'pointer' }}
                >
                  <rect
                    width="248"
                    height="60"
                    rx="12"
                    fill={isFinal ? n.color : '#FFFFFF'}
                    stroke={isSel ? '#14201C' : isEsc ? '#C97A16' : isFinal ? n.color : '#D6DDD9'}
                    strokeWidth={isSel || isFinal ? 1.8 : 1.2}
                  />
                  <rect
                    x="14"
                    y="19"
                    width="6"
                    height="22"
                    rx="3"
                    fill={isFinal ? 'rgba(255,255,255,0.6)' : n.color}
                  />
                  <text
                    x="32"
                    y="27"
                    fontSize="13"
                    fontFamily="JetBrains Mono"
                    fontWeight="600"
                    fill={isFinal ? '#FFFFFF' : '#14201C'}
                  >
                    {n.model.length > 20 ? `${n.model.slice(0, 19)}…` : n.model}
                  </text>
                  <text
                    x="32"
                    y="45"
                    fontSize="10"
                    fontFamily="JetBrains Mono"
                    fill={isFinal ? 'rgba(255,255,255,0.85)' : '#566660'}
                  >
                    {avgUwh ? `${avgUwh} µWh avg · ${st?.run_count ?? 0} runs` : n.label}
                    {isEsc ? ' · RETRY' : idx === 0 && !avgUwh ? ' · leanest' : ''}
                  </text>
                </g>
              )
            })}

            {/* Right Node: Verify + Receipt */}
            <g transform="translate(902, 92)">
              <rect
                width="194"
                height="92"
                rx="14"
                fill={task?.status === 'completed' ? '#0C5B4B' : '#F6F8F7'}
                stroke={task?.status === 'completed' ? '#0C5B4B' : '#D6DDD9'}
                strokeWidth="1.25"
              />
              <text
                x="20"
                y="32"
                fontSize="10"
                fontFamily="JetBrains Mono"
                fontWeight="600"
                fill={task?.status === 'completed' ? '#A8E5D4' : '#0C5B4B'}
              >
                03 · VERIFY &amp; EMI
              </text>
              <text
                x="20"
                y="59"
                fontSize="22"
                fontFamily="Space Grotesk"
                fontWeight="700"
                fill={task?.status === 'completed' ? '#FFFFFF' : '#14201C'}
              >
                {task?.quality_score !== null && task?.quality_score !== undefined
                  ? `Q ${task.quality_score.toFixed(2)}`
                  : 'Receipt'}
              </text>
              <text
                x="20"
                y="77"
                fontSize="10.5"
                fontFamily="JetBrains Mono"
                fill={task?.status === 'completed' ? 'rgba(255,255,255,0.8)' : '#566660'}
              >
                {task?.status === 'completed' ? 'Measured & logged' : 'Gate + carbon ledger'}
              </text>
            </g>
          </svg>
        </div>
      </div>

      {/* Integrated Model Lens Inspector */}
      {inspectedNode && (
        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[#ECF0EE] bg-[#F8FAF9] px-6 py-3.5 text-xs">
          <div className="flex items-center gap-3">
            <span className="h-3 w-3 rounded-full" style={{ backgroundColor: inspectedNode.color }} />
            <div>
              <span className="font-mono text-[13px] font-semibold text-[#14201C]">{inspectedNode.model}</span>
              <span className="ml-2 text-[#566660]">{inspectedNode.label}</span>
            </div>
          </div>
          <div className="flex flex-wrap gap-6 font-mono text-[11.5px]">
            <span><span className="text-[#566660]">Runs </span><strong>{inspectedStat?.run_count ?? 0}</strong></span>
            <span>
              <span className="text-[#566660]">Energy </span>
              <strong className="text-[#0C5B4B]">
                {inspectedStat?.avg_energy_kwh ? `${(inspectedStat.avg_energy_kwh * 1_000_000).toFixed(1)} µWh` : '—'}
              </strong>
            </span>
            <span>
              <span className="text-[#566660]">Latency </span>
              <strong>{inspectedStat?.avg_latency_ms ? formatLatency(inspectedStat.avg_latency_ms) : '—'}</strong>
            </span>
            <span>
              <span className="text-[#566660]">Accepted </span>
              <strong className="text-[#235789]">
                {inspectedStat?.acceptance_rate !== null && inspectedStat?.acceptance_rate !== undefined
                  ? `${inspectedStat.acceptance_rate}%`
                  : '—'}
              </strong>
            </span>
          </div>
          <button
            type="button"
            onClick={() => setSelectedLens(null)}
            className="text-[11.5px] font-medium text-[#566660] hover:text-[#14201C]"
          >
            Dismiss
          </button>
        </div>
      )}
    </section>
  )
}
