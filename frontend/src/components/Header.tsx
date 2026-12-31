import { useState } from 'react'
import { ChevronDown, Cpu, Database, RefreshCw, Server, X } from 'lucide-react'
import type { HealthResponse, MetricsResponse, ModelsResponse } from '../types'

export type NavTabKey =
  | 'home'
  | 'orchestrate'
  | 'oracle'
  | 'baseline'
  | 'analytics'
  | 'research'
  | 'history'

interface HeaderProps {
  activeTab: NavTabKey
  onSelectTab: (tab: NavTabKey) => void
  historyCount: number
  health: HealthResponse | null
  metrics: MetricsResponse | null
  models: ModelsResponse | null
  loading: boolean
  onRefresh: () => void
}

const NAV_ITEMS: Array<{ key: NavTabKey; label: string }> = [
  { key: 'home', label: 'Home' },
  { key: 'orchestrate', label: 'Orchestrate' },
  { key: 'oracle', label: 'Carbon Lab' },
  { key: 'baseline', label: 'Compare' },
  { key: 'analytics', label: 'Telemetry' },
  { key: 'research', label: 'Experiments' },
  { key: 'history', label: 'History' },
]

/**
 * Custom original GreenAgent emblem: a symmetrical leaf whose central vein
 * splits into three adaptive routing branches inside a deep-canopy badge.
 */
function GreenAgentLogo() {
  return (
    <svg viewBox="0 0 36 36" className="leaf-sway h-9 w-9 shrink-0" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="gaBadgeGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#0E7A56" />
          <stop offset="60%" stopColor="#0B3B31" />
          <stop offset="100%" stopColor="#1A6B8A" />
        </linearGradient>
      </defs>
      <rect width="36" height="36" rx="11" fill="url(#gaBadgeGrad)" />
      {/* Sculptural leaf silhouette */}
      <path
        d="M18 28C11.5 25.5 8.5 19.5 10.5 12.8C12 8.2 18 6.5 18 6.5C18 6.5 24 8.2 25.5 12.8C27.5 19.5 24.5 25.5 18 28Z"
        fill="rgba(255,255,255,0.14)"
        stroke="#FFFFFF"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      {/* Central vein splitting into 3 routing branches */}
      <path d="M18 26.5V16.5" stroke="#FFFFFF" strokeWidth="1.45" strokeLinecap="round" />
      <path d="M18 19.5L13.5 14.5" stroke="#72F0C2" strokeWidth="1.45" strokeLinecap="round" />
      <path d="M18 16.5V11" stroke="#FFFFFF" strokeWidth="1.45" strokeLinecap="round" />
      <path d="M18 19.5L22.5 14.5" stroke="#F8C677" strokeWidth="1.45" strokeLinecap="round" />
      {/* Living sunlit dew node */}
      <circle cx="18" cy="10.5" r="1.6" fill="#72F0C2" />
    </svg>
  )
}

export function Header({
  activeTab,
  onSelectTab,
  historyCount,
  health,
  metrics,
  models,
  loading,
  onRefresh,
}: HeaderProps) {
  const [modelsOpen, setModelsOpen] = useState(false)
  const availableModels = models?.available_models ?? []
  const meterLabel = health?.codecarbon_mode
    ? health.codecarbon_mode.split(' ')[0].replace('codecarbon:', '')
    : 'checking'
  const budget = metrics?.carbon_budget
  const utilPct = Math.min(100, budget?.utilization_pct ?? 0)
  const allOk = Boolean(health?.ollama_reachable && health?.database_ok)

  return (
    <header className="sticky top-0 z-40 border-b border-[#0B2A22]/10 bg-[#F3F7F4]/95 backdrop-blur-xl">
      <div className="eco-horizon-line h-[2.5px] w-full" aria-hidden="true" />
      <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
        {/* Brand */}
        <button
          type="button"
          onClick={() => onSelectTab('home')}
          className="group flex items-center gap-3 text-left"
        >
          <span className="transition-transform duration-300 group-hover:scale-105">
            <GreenAgentLogo />
          </span>
          <div className="leading-none">
            <div className="font-display text-[19px] font-bold tracking-[-0.025em] text-[#0B2A22]">
              GreenAgent
            </div>
            <div className="mt-0.5 text-[10.5px] font-medium text-[#4C665E]">
              Sustainable AI Orchestration
            </div>
          </div>
        </button>

        {/* Clean Living Navigation */}
        <nav aria-label="Main navigation" className="flex flex-wrap items-center gap-1">
          {NAV_ITEMS.map(({ key, label }) => {
            const active = activeTab === key
            return (
              <button
                key={key}
                type="button"
                onClick={() => {
                  onSelectTab(key)
                  setModelsOpen(false)
                }}
                className={`relative inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-[13px] font-semibold transition-all duration-200 ${
                  active
                    ? 'bg-[#0B2A22] text-white shadow-[0_6px_16px_-6px_rgba(11,42,34,0.45)]'
                    : 'text-[#3B554D] hover:bg-white/80 hover:text-[#0B2A22]'
                }`}
              >
                {active && (
                  <span className="animate-living-dot h-1.5 w-1.5 rounded-full bg-[#1FB881]" />
                )}
                <span>{label}</span>
                {key === 'history' && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] leading-none receipt-mono ${
                      active ? 'bg-white/20 text-white' : 'bg-[#0B2A22]/[0.08] text-[#0B2A22]'
                    }`}
                  >
                    {historyCount}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        {/* Runtime Status Dropdown */}
        <div className="relative flex items-center gap-2">
          <button
            type="button"
            onClick={() => setModelsOpen((v) => !v)}
            className="inline-flex items-center gap-2 rounded-full border border-[#0B2A22]/15 bg-white px-3.5 py-1.5 text-[12px] font-semibold text-[#0B2A22] shadow-sm transition hover:border-[#0E7A56]/40 hover:bg-[#F3F7F4]"
            title="View installed Ollama models and power sensor details"
          >
            <span
              className={`h-2 w-2 rounded-full ${
                allOk ? 'eco-live-ring bg-[#1FB881]' : 'bg-[#B84434]'
              }`}
            />
            <span className="font-mono text-[11px]">
              {availableModels.length || health?.ollama_models_count || 0} models
            </span>
            <ChevronDown className={`h-3.5 w-3.5 text-[#4C665E] transition ${modelsOpen ? 'rotate-180' : ''}`} />
          </button>

          <button
            type="button"
            onClick={onRefresh}
            title="Refresh telemetry"
            className="flex h-8 w-8 items-center justify-center rounded-full border border-[#0B2A22]/15 bg-white text-[#0B2A22] shadow-sm transition hover:border-[#0E7A56]/40 hover:text-[#0E7A56]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>

          {modelsOpen && (
            <>
              <div
                className="fixed inset-0 z-40"
                onClick={() => setModelsOpen(false)}
                aria-hidden="true"
              />
              <div className="animate-fade-up absolute right-0 top-12 z-50 w-[340px] max-w-[92vw] rounded-2xl border border-[#0B2A22]/15 bg-white p-5 shadow-[0_24px_60px_-14px_rgba(11,42,34,0.3)] ring-1 ring-[#0B2A22]/5 sm:w-[400px]">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <h3 className="font-display text-[15px] font-bold text-[#0B2A22]">
                    Runtime &amp; Installed Models
                  </h3>
                  <p className="text-[11px] text-[#4C665E]">Local Ollama &amp; power telemetry</p>
                </div>
                <button
                  type="button"
                  onClick={() => setModelsOpen(false)}
                  className="rounded-full p-1 text-[#4C665E] hover:bg-[#F3F7F4] hover:text-[#0B2A22]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="space-y-2 rounded-xl bg-[#F3F7F4] p-3.5 text-[12px]">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-[#3B554D]">
                    <Server className="h-3.5 w-3.5 text-[#0E7A56]" /> Ollama
                  </span>
                  <span className="font-mono text-[11px] font-semibold text-[#0B2A22]">
                    {health?.ollama_reachable ? `Online · ${health.ollama_models_count}` : 'Offline'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-[#3B554D]">
                    <Cpu className="h-3.5 w-3.5 text-[#1A6B8A]" /> Power Meter
                  </span>
                  <span className="font-mono text-[11px] font-semibold text-[#0E7A56]">{meterLabel}</span>
                </div>
                <p className="rounded-lg bg-white px-2.5 py-2 text-[11px] leading-relaxed text-[#4C665E]">
                  <strong className="font-mono text-[#0B2A22]">windows_emi</strong> = Windows Energy Meter Interface, a built-in hardware CPU energy counter read by CodeCarbon at whole-machine scope.
                </p>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-[#3B554D]">
                    <Database className="h-3.5 w-3.5 text-[#C87A1A]" /> Storage
                  </span>
                  <span className="font-mono text-[11px] font-semibold text-[#0B2A22]">
                    {health?.database_ok ? 'SQLite WAL' : 'Error'}
                  </span>
                </div>
                {budget && budget.budget_g_per_hour > 0 && (
                  <div className="border-t border-[#0B2A22]/10 pt-2">
                    <div className="mb-1 flex justify-between font-mono text-[10.5px]">
                      <span className="text-[#4C665E]">1h Carbon Budget</span>
                      <span className="font-semibold text-[#0B2A22]">
                        {utilPct.toFixed(0)}%{budget.dual_lambda > 0 ? ` · λ=${budget.dual_lambda.toFixed(2)}` : ''}
                      </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-[#DCE6E1]">
                      <div className="spectrum-beam h-full rounded-full transition-all duration-500" style={{ width: `${utilPct}%` }} />
                    </div>
                  </div>
                )}
              </div>

              <div className="mt-3.5">
                <div className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#4C665E]">
                  Ollama Models ({availableModels.length})
                </div>
                <div className="max-h-52 space-y-1.5 overflow-y-auto pr-1">
                  {availableModels.map((m) => (
                    <div
                      key={m.name}
                      className={`flex items-center justify-between gap-2 rounded-xl px-3 py-2 ${
                        m.configured_tier ? 'bg-[#E6F5EE] ring-1 ring-[#0E7A56]/25' : 'bg-[#F3F7F4]'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="truncate font-mono text-[11px] font-semibold text-[#0B2A22]" title={m.name}>
                          {m.name}
                        </div>
                        <div className="font-mono text-[9.5px] text-[#4C665E]">
                          {m.parameter_size ?? '—'} · {m.size_gb !== null ? `${m.size_gb.toFixed(2)} GB` : '—'}
                        </div>
                      </div>
                      {m.configured_tier && (
                        <span className="shrink-0 rounded-full bg-[#0E7A56] px-2 py-0.5 font-mono text-[9px] font-semibold uppercase text-white">
                          {m.configured_tier}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
              </div>
            </>
          )}
        </div>
      </div>
    </header>
  )
}
