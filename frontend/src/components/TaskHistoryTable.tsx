import { formatCarbon, formatKwh, formatLatency, formatPct } from '../api'
import type { TaskSummaryItem } from '../types'
import { ExportableCard } from './ExportableCard'

interface TaskHistoryTableProps {
  items: TaskSummaryItem[]
  selectedTaskId: string | null
  onSelect: (taskId: string) => void
}

export function TaskHistoryTable({ items, selectedTaskId, onSelect }: TaskHistoryTableProps) {
  if (items.length === 0) {
    return (
      <div className="prism-surface p-12 text-center">
        <div className="text-[19px] font-semibold text-[#0B2A22]">No records yet</div>
        <p className="mt-1 text-xs text-[#4C665E]">Refract a task in <strong>Orchestrate</strong> to populate history.</p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-[22px] font-bold tracking-[-0.02em] text-[#0B2A22]">
          Execution Archive ({items.length})
        </h1>
        <p className="mt-0.5 text-[12.5px] text-[#4C665E]">
          Click any recorded task to reopen its Energy Prism route and carbon receipt.
        </p>
      </div>

      <ExportableCard
        subtitle="Select any entry to reopen its Energy Prism route and carbon receipt."
        filename="greenagent_task_history_table"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12px]">
            <thead>
              <tr className="border-b border-[#0B2A22]/10 font-mono text-[10px] uppercase text-[#4C665E]">
                <th className="py-2.5 pr-4">Prompt</th>
                <th className="py-2.5 pr-3">Cat.</th>
                <th className="py-2.5 pr-3">Level</th>
                <th className="py-2.5 pr-3">Path</th>
                <th className="py-2.5 pr-3 text-right">Energy</th>
                <th className="py-2.5 pr-3 text-right">CO₂</th>
                <th className="py-2.5 pr-3 text-right">Lat.</th>
                <th className="py-2.5 pr-3 text-right">Q</th>
                <th className="py-2.5 pr-3 text-right">Saved</th>
                <th className="py-2.5 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#0B2A22]/[0.06]">
              {items.map((item) => {
                const active = item.task_id === selectedTaskId
                return (
                  <tr
                    key={item.task_id}
                    onClick={() => onSelect(item.task_id)}
                    className={`cursor-pointer transition hover:bg-white/75 ${active ? 'bg-[#E6F5EE]/75' : ''}`}
                  >
                    <td className="max-w-xs truncate py-3 pr-4" title={item.prompt_preview}>
                      <div className="truncate font-semibold text-[#0B2A22]">{item.prompt_preview}</div>
                      <div className="mt-0.5 font-mono text-[9.5px] text-[#73837D]">
                        {new Date(item.created_at).toLocaleString()}
                      </div>
                    </td>
                    <td className="py-3 pr-3 font-mono text-[10.5px] uppercase text-[#4C665E]">{item.category}</td>
                    <td className="py-3 pr-3">
                      {item.complexity_level && (
                        <span
                          className={`rounded-full px-2 py-0.5 font-mono text-[9.5px] uppercase ${item.complexity_level === 'high'
                            ? 'bg-[#E7F2F7] text-[#0B2A22]'
                            : item.complexity_level === 'medium'
                              ? 'bg-[#FBF1E3] text-[#9A5D10]'
                              : 'bg-[#E6F5EE] text-[#0E7A56]'
                            }`}
                        >
                          {item.complexity_level}
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-3 font-mono text-[11px] text-[#0B2A22]">
                      {item.initial_model === item.final_model || !item.escalated
                        ? item.final_model ?? '—'
                        : `${item.initial_model} → ${item.final_model}`}
                    </td>
                    <td className="receipt-mono py-3 pr-3 text-right font-mono font-semibold text-[#0E7A56]">
                      <div>{formatKwh(item.energy_kwh)}</div>
                      <div className="text-[9px] font-normal uppercase text-[#73837D]">{item.measurement_type}</div>
                    </td>
                    <td className="receipt-mono py-3 pr-3 text-right font-mono text-[#3B554D]">{formatCarbon(item.carbon_kg)}</td>
                    <td className="receipt-mono py-3 pr-3 text-right font-mono text-[#3B554D]">{formatLatency(item.total_latency_ms)}</td>
                    <td className="receipt-mono py-3 pr-3 text-right font-mono">
                      {item.quality_score !== null ? item.quality_score.toFixed(2) : '—'}
                    </td>
                    <td className="receipt-mono py-3 pr-3 text-right font-mono">
                      {item.has_measured_baseline ? (
                        <span className="font-semibold text-[#0E7A56]">{formatPct(item.energy_saved_pct)}</span>
                      ) : (
                        <span className="text-[#94A39E]">—</span>
                      )}
                    </td>
                    <td className="py-3 text-right font-mono text-[10px] uppercase">
                      <span className={item.status === 'completed' ? 'text-[#0E7A56]' : item.status === 'failed' ? 'text-[#B84434]' : 'text-[#0B2A22]'}>
                        {item.status}
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </ExportableCard>
    </div>
  )
}
