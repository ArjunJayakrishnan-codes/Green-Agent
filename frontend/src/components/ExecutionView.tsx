import { useState } from 'react'
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  FileJson,
  Loader2,
  Scale,
  ShieldAlert,
} from 'lucide-react'
import { formatCarbon, formatKwh, formatLatency, formatPct } from '../api'
import type { TaskResponse } from '../types'
import { ExportableCard } from './ExportableCard'

interface ExecutionViewProps {
  task: TaskResponse
  runningBaseline: boolean
  onRunBaseline: (taskId: string) => void
}

export function ExecutionView({ task, runningBaseline, onRunBaseline }: ExecutionViewProps) {
  const [showReceiptJson, setShowReceiptJson] = useState(false)
  const isActive = !['completed', 'failed'].includes(task.status)

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      <div className="prism-surface space-y-4 p-6 lg:col-span-8">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase">
              <span
                className={`rounded-full px-2.5 py-0.5 font-semibold ${isActive
                  ? 'bg-[#E7F2F7] text-[#0B2A22]'
                  : task.status === 'completed'
                    ? 'bg-[#E6F5EE] text-[#0E7A56]'
                    : 'bg-[#FBECEB] text-[#B84434]'
                  }`}
              >
                {isActive && <Loader2 className="mr-1 inline h-3 w-3 animate-spin" />}
                {task.status.replace('_', ' ')}
              </span>
              {task.complexity && (
                <span className="rounded-full bg-[#EFF2F0] px-2.5 py-0.5 text-[#0B2A22]">
                  {task.complexity.level} · {task.complexity.score.toFixed(2)}
                </span>
              )}
              <span className="text-[#73837D]">{task.task_id}</span>
            </div>
            <p className="mt-2.5 text-[15px] font-medium text-[#0B2A22]">{task.prompt}</p>
          </div>
          {task.status === 'completed' && !task.baseline_attempt && (
            <button
              onClick={() => onRunBaseline(task.task_id)}
              disabled={runningBaseline}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-[#0B2A22]/15 bg-white px-3.5 py-1.5 font-mono text-[10.5px] font-semibold text-[#0B2A22] transition hover:bg-[#0B2A22] hover:text-white disabled:opacity-50"
            >
              {runningBaseline ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Scale className="h-3.5 w-3.5" />}
              Run Baseline
            </button>
          )}
        </div>

        {task.error_message && (
          <div className="flex items-start gap-2 rounded-2xl bg-[#FBECEB] p-3 text-xs text-[#812A21]">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{task.error_message}</span>
          </div>
        )}

        {task.final_response && (
          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[10.5px] text-[#4C665E]">
              <span>
                OUTPUT · <strong className="text-[#0B2A22]">{task.final_model}</strong>
              </span>
              <span className="flex items-center gap-3">
                {task.quality_score !== null && <span>Q={task.quality_score.toFixed(2)}</span>}
                {task.escalated && (
                  <span className="text-[#C87A1A]">ESCALATED ×{task.escalation_count}</span>
                )}
              </span>
            </div>
            <div className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-2xl bg-[#F3F7F4] p-5 font-mono text-[12px] leading-relaxed text-[#0B2A22] ring-1 ring-[#E3E8E5]">
              {task.final_response}
            </div>
            <p className="mt-2 flex items-center gap-1.5 text-[11px] text-[#4C665E]">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-[#C87A1A]" />
              Heuristic checks verify completeness, syntax, and refusal cues — they do not guarantee factual correctness.
            </p>
          </div>
        )}

        {task.attempts.length > 0 && (
          <div className="border-t border-[#0B2A22]/[0.08] pt-4">
            <div className="mb-2 font-mono text-[10px] uppercase tracking-wider text-[#4C665E]">
              Execution Trace ({task.attempts.length})
            </div>
            <div className="space-y-2">
              {task.attempts.map((a) => (
                <div key={a.id} className="rounded-xl bg-[#F3F7F4] px-3.5 py-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2 font-mono">
                    <span className="font-semibold text-[#0B2A22]">
                      #{a.attempt_number} {a.model}
                    </span>
                    <span className={a.quality_status === 'accepted' ? 'text-[#0E7A56]' : 'text-[#C87A1A]'}>
                      {a.quality_status ?? a.status}
                    </span>
                  </div>
                  <div className="receipt-mono mt-1 font-mono text-[10.5px] text-[#4C665E]">
                    {formatLatency(a.latency_ms)} · {formatKwh(a.energy_kwh)} · Q={a.quality_score?.toFixed(2) ?? '—'}
                  </div>
                  {a.escalation_reason && (
                    <div className="mt-1 text-[11px] text-[#7B4B0E]">↳ {a.escalation_reason}</div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Sustainability Receipt Column */}
      <div className="lg:col-span-4">
        {task.receipt && (
          <ExportableCard
            title="Sustainability Receipt"
            subtitle={new Date(task.receipt.timestamp).toLocaleString()}
            filename={`greenagent_receipt_${task.task_id.slice(0, 8)}`}
            className="relative overflow-hidden"
            headerBadges={
              <span className="rounded-full bg-[#E6F5EE] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-[#0E7A56]">
                {task.receipt.measurement_type}
              </span>
            }
          >
            <span className="spectrum-beam absolute inset-x-0 top-0 h-[3px]" aria-hidden="true" />
            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-2xl bg-[#E6F5EE] p-3">
                <div className="font-mono text-[9.5px] uppercase text-[#0E7A56]">Energy</div>
                <div className="receipt-mono mt-0.5 text-[18px] font-bold text-[#0B2A22]">
                  {formatKwh(task.receipt.energy_kwh)}
                </div>
              </div>
              <div className="rounded-2xl bg-[#E7F2F7] p-3">
                <div className="font-mono text-[9.5px] uppercase text-[#0B2A22]">CO₂eq</div>
                <div className="receipt-mono mt-0.5 text-[18px] font-bold text-[#0B2A22]">
                  {formatCarbon(task.receipt.carbon_kg)}
                </div>
              </div>
            </div>
            <div className="receipt-mono mt-4 divide-y divide-[#0B2A22]/[0.07] text-[11.5px]">
              <ReceiptLine label="Route" value={`${task.receipt.initial_model} → ${task.receipt.final_model}`} />
              <ReceiptLine label="Latency" value={formatLatency(task.receipt.total_latency_ms)} />
              <ReceiptLine label="Grid" value={`${task.receipt.carbon_intensity_g_per_kwh} g/kWh`} />
              <ReceiptLine label="Sensor" value={task.receipt.measurement_method} />
              <ReceiptLine label="Tokens" value={`${task.receipt.total_input_tokens ?? '—'} / ${task.receipt.total_output_tokens ?? '—'}`} />
              {task.receipt.baseline_type && (
                <ReceiptLine label="Saved" value={formatPct(task.receipt.energy_saved_pct)} />
              )}
            </div>
            <p className="mt-3 text-[10.5px] leading-relaxed text-[#4C665E]">
              {task.receipt.measurement_limitations}
            </p>
            <button
              onClick={() => setShowReceiptJson((v) => !v)}
              data-export-ignore="true"
              className="mt-3 inline-flex items-center gap-1.5 font-mono text-[10.5px] text-[#0E7A56] hover:underline"
            >
              <FileJson className="h-3.5 w-3.5" />
              {showReceiptJson ? 'Hide' : 'View'} JSON
              {showReceiptJson ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            {showReceiptJson && (
              <pre className="mt-2 max-h-56 overflow-auto rounded-xl bg-[#0B2A22] p-3 font-mono text-[10.5px] text-[#89DFC7]">
                {JSON.stringify(task.receipt, null, 2)}
              </pre>
            )}
          </ExportableCard>
        )}
      </div>
    </div>
  )
}

function ReceiptLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-2 py-2">
      <span className="text-[#4C665E]">{label}</span>
      <span className="max-w-[65%] truncate font-mono text-[11px] font-semibold text-[#0B2A22]" title={value}>
        {value}
      </span>
    </div>
  )
}
