import {
  ArrowRight,
  BarChart3,
  Cpu,
  FlaskConical,
  Gauge,
  Leaf,
  Receipt,
  Scale,
  ShieldCheck,
  Sparkles,
  Zap,
} from 'lucide-react'
import { formatCarbon, formatKwh } from '../api'
import type { HealthResponse, MetricsResponse, ModelsResponse } from '../types'
import type { NavTabKey } from './Header'

interface HomePageProps {
  health: HealthResponse | null
  metrics: MetricsResponse | null
  models: ModelsResponse | null
  onNavigate: (tab: NavTabKey) => void
}

const PIPELINE_STEPS = [
  {
    step: '01',
    title: 'Sense Complexity',
    desc: 'Scores prompt length, math/code signals, and reasoning depth before spending inference energy.',
    accent: '#0E7A56',
    bg: '#E6F5EE',
    icon: Gauge,
  },
  {
    step: '02',
    title: 'Route Adaptively',
    desc: 'Selects the smallest capable local Ollama model tier while respecting your carbon budget.',
    accent: '#1A6B8A',
    bg: '#EAF4F8',
    icon: Sparkles,
  },
  {
    step: '03',
    title: 'Meter Real Energy',
    desc: 'Records CPU power and CO₂e via CodeCarbon with clear measured vs. estimated labels.',
    accent: '#C87A1A',
    bg: '#FBF3E6',
    icon: Zap,
  },
  {
    step: '04',
    title: 'Verify & Receipt',
    desc: 'Escalates only when quality falls short and emits a per-task Sustainability Receipt.',
    accent: '#0B2A22',
    bg: '#EDF2F0',
    icon: Receipt,
  },
]

const PILLARS = [
  {
    title: 'Right-Sized Local AI',
    body: 'Reserves heavy compute for complex reasoning and coding while handling everyday prompts on lightweight models.',
    icon: Leaf,
    color: '#0E7A56',
  },
  {
    title: 'Honest Carbon Accounting',
    body: 'Logs latency, tokens, energy, CO₂e, and hardware measurement scope — no fabricated precision or hidden assumptions.',
    icon: ShieldCheck,
    color: '#1A6B8A',
  },
  {
    title: 'Research-Ready Benchmarks',
    body: 'Compares routing policies on identical Math, Coding, and Reasoning sets with 3× PNG, CSV, and LaTeX exports.',
    icon: BarChart3,
    color: '#C87A1A',
  },
]

function BiosphereIllustration({
  smallLabel,
  mediumLabel,
  largeLabel,
}: {
  smallLabel: string
  mediumLabel: string
  largeLabel: string
}) {
  return (
    <div className="relative mx-auto w-full max-w-[440px] select-none">
      <svg viewBox="0 0 440 380" className="h-auto w-full" fill="none" aria-hidden="true">
        <defs>
          <radialGradient id="homeGlow" cx="50%" cy="48%" r="46%">
            <stop offset="0%" stopColor="#1FB881" stopOpacity="0.22" />
            <stop offset="55%" stopColor="#1A6B8A" stopOpacity="0.10" />
            <stop offset="100%" stopColor="#F3F7F4" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="trunkGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#0E7A56" />
            <stop offset="100%" stopColor="#0B2A22" />
          </linearGradient>
          <linearGradient id="leafJade" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#1FB881" />
            <stop offset="100%" stopColor="#0E7A56" />
          </linearGradient>
          <linearGradient id="leafStream" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#359AB8" />
            <stop offset="100%" stopColor="#1A6B8A" />
          </linearGradient>
          <linearGradient id="leafSun" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#E6A646" />
            <stop offset="100%" stopColor="#C87A1A" />
          </linearGradient>
        </defs>

        {/* Soft ambient aura */}
        <circle cx="220" cy="190" r="175" fill="url(#homeGlow)" />

        {/* Subtle rotating wind rings */}
        <circle
          cx="220"
          cy="185"
          r="138"
          stroke="#0E7A56"
          strokeOpacity="0.16"
          strokeWidth="1.2"
          strokeDasharray="6 10"
          className="wind-stream-path-slow"
        />
        <circle
          cx="220"
          cy="185"
          r="104"
          stroke="#1A6B8A"
          strokeOpacity="0.18"
          strokeWidth="1.1"
          strokeDasharray="5 9"
          className="wind-stream-path"
        />

        {/* Living ground arc */}
        <path
          d="M62 322 C130 296, 310 296, 378 322"
          stroke="#0E7A56"
          strokeOpacity="0.28"
          strokeWidth="2"
          strokeLinecap="round"
        />

        {/* Branching sustainable routing streams */}
        <path
          d="M220 308 V206"
          stroke="url(#trunkGrad)"
          strokeWidth="5"
          strokeLinecap="round"
        />
        {/* Left branch → Small tier */}
        <path
          d="M220 232 C178 228, 134 202, 108 164"
          stroke="#0E7A56"
          strokeWidth="2.8"
          strokeLinecap="round"
          className="stream-active"
        />
        {/* Center branch → Medium tier */}
        <path
          d="M220 206 C220 162, 220 128, 220 96"
          stroke="#1A6B8A"
          strokeWidth="2.8"
          strokeLinecap="round"
          className="stream-active"
        />
        {/* Right branch → Large tier */}
        <path
          d="M220 232 C262 228, 306 202, 332 164"
          stroke="#C87A1A"
          strokeWidth="2.8"
          strokeLinecap="round"
          className="stream-active"
        />

        {/* Central Seed / Classifier Hub */}
        <g>
          <circle cx="220" cy="236" r="24" fill="#FFFFFF" stroke="#0E7A56" strokeWidth="2.2" />
          <circle cx="220" cy="236" r="15" fill="#E6F5EE" />
          <path
            d="M220 245 C213 241 211 234 214 228 C216 225 220 223 220 223 C220 223 224 225 226 228 C229 234 227 241 220 245 Z"
            fill="#0E7A56"
          />
          <path d="M220 243 V227" stroke="#FFFFFF" strokeWidth="1.2" strokeLinecap="round" />
        </g>

        {/* Left Leaf Node (Small Tier) */}
        <g className="leaf-sway" style={{ transformOrigin: '108px 164px' }}>
          <path
            d="M108 164 C78 156, 62 128, 76 102 C92 98, 120 118, 118 148 Z"
            fill="url(#leafJade)"
            opacity="0.94"
          />
          <path d="M107 161 C94 140, 86 122, 77 104" stroke="#FFFFFF" strokeOpacity="0.65" strokeWidth="1.3" strokeLinecap="round" />
        </g>
        <g transform="translate(36, 174)">
          <rect width="128" height="36" rx="18" fill="#FFFFFF" stroke="#0E7A56" strokeOpacity="0.3" strokeWidth="1.2" />
          <circle cx="18" cy="18" r="5" fill="#1FB881" />
          <text x="31" y="16" fill="#0B2A22" fontSize="10.5" fontWeight="700" fontFamily="JetBrains Mono, monospace">
            {smallLabel}
          </text>
          <text x="31" y="27" fill="#4C665E" fontSize="8.5" fontFamily="Plus Jakarta Sans, sans-serif">
            Ultra-low energy
          </text>
        </g>

        {/* Center Leaf Node (Medium Tier) */}
        <g className="leaf-sway" style={{ transformOrigin: '220px 96px', animationDelay: '-1.8s' }}>
          <path
            d="M220 96 C192 84, 186 48, 220 28 C254 48, 248 84, 220 96 Z"
            fill="url(#leafStream)"
            opacity="0.94"
          />
          <path d="M220 92 V34" stroke="#FFFFFF" strokeOpacity="0.65" strokeWidth="1.3" strokeLinecap="round" />
        </g>
        <g transform="translate(154, 110)">
          <rect width="132" height="36" rx="18" fill="#FFFFFF" stroke="#1A6B8A" strokeOpacity="0.3" strokeWidth="1.2" />
          <circle cx="18" cy="18" r="5" fill="#1A6B8A" />
          <text x="31" y="16" fill="#0B2A22" fontSize="10.5" fontWeight="700" fontFamily="JetBrains Mono, monospace">
            {mediumLabel}
          </text>
          <text x="31" y="27" fill="#4C665E" fontSize="8.5" fontFamily="Plus Jakarta Sans, sans-serif">
            Balanced capability
          </text>
        </g>

        {/* Right Leaf Node (Large Tier) */}
        <g className="leaf-sway" style={{ transformOrigin: '332px 164px', animationDelay: '-3.2s' }}>
          <path
            d="M332 164 C362 156, 378 128, 364 102 C348 98, 320 118, 322 148 Z"
            fill="url(#leafSun)"
            opacity="0.94"
          />
          <path d="M333 161 C346 140, 354 122, 363 104" stroke="#FFFFFF" strokeOpacity="0.65" strokeWidth="1.3" strokeLinecap="round" />
        </g>
        <g transform="translate(274, 174)">
          <rect width="130" height="36" rx="18" fill="#FFFFFF" stroke="#C87A1A" strokeOpacity="0.32" strokeWidth="1.2" />
          <circle cx="18" cy="18" r="5" fill="#C87A1A" />
          <text x="31" y="16" fill="#0B2A22" fontSize="10.5" fontWeight="700" fontFamily="JetBrains Mono, monospace">
            {largeLabel}
          </text>
          <text x="31" y="27" fill="#4C665E" fontSize="8.5" fontFamily="Plus Jakarta Sans, sans-serif">
            Complex reasoning
          </text>
        </g>

        {/* Subtle bottom pill caption */}
        <g transform="translate(132, 314)">
          <rect width="176" height="28" rx="14" fill="#0B2A22" />
          <text x="88" y="18" textAnchor="middle" fill="#D8F3E5" fontSize="10" fontWeight="600" fontFamily="JetBrains Mono, monospace">
            COMPLEXITY → SMALLEST TIER
          </text>
        </g>
      </svg>
    </div>
  )
}

export function HomePage({ health, metrics, models, onNavigate }: HomePageProps) {
  const configured = models?.configured_tiers ?? {}
  const shortModel = (name: string | undefined, fallback: string) => {
    if (!name) return fallback
    const parts = name.split(':')
    return parts.length > 1 ? parts[1].toUpperCase() : name.slice(0, 10).toUpperCase()
  }

  const smallLabel = shortModel(configured.small, 'SMALL')
  const mediumLabel = shortModel(configured.medium, 'MEDIUM')
  const largeLabel = shortModel(configured.large, 'LARGE')
  const modelCount = models?.available_models.length || health?.ollama_models_count || 0
  const meterShort = health?.codecarbon_mode
    ? health.codecarbon_mode.split(' ')[0].replace('codecarbon:', '')
    : 'hardware meter'

  return (
    <div className="animate-fade-up space-y-8 pb-6">
      {/* Hero Section */}
      <section className="prism-surface relative overflow-hidden p-7 sm:p-10 lg:p-12">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-[#1FB881]/15 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-24 h-72 w-72 rounded-full bg-[#1A6B8A]/10 blur-3xl"
        />

        <div className="relative grid grid-cols-1 items-center gap-10 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-[#0E7A56]/25 bg-[#E6F5EE] px-3.5 py-1.5 font-mono text-[10.5px] font-semibold uppercase tracking-wider text-[#0E7A56]">
              <span className="eco-live-ring h-2 w-2 rounded-full bg-[#1FB881]" />
              Local-First · Metered via {meterShort}
            </div>

            <h1 className="font-display text-4xl font-bold leading-[1.06] tracking-[-0.03em] text-[#0B2A22] sm:text-5xl">
              AI intelligence that{' '}
              <span className="bg-gradient-to-r from-[#0E7A56] via-[#1A6B8A] to-[#C87A1A] bg-clip-text text-transparent">
                treads lightly
              </span>
              .
            </h1>

            <p className="max-w-xl text-[15px] leading-relaxed text-[#3B554D]">
              <strong>GreenAgent</strong> is a complexity-aware local LLM orchestrator that routes
              each prompt to the smallest capable model on your machine. It meters real CPU energy
              and CO₂e emissions, escalates only when needed, and issues a{' '}
              <strong>Sustainability Receipt</strong> for every task.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                onClick={() => onNavigate('orchestrate')}
                className="inline-flex items-center gap-2 rounded-full bg-[#0E7A56] px-5 py-2.5 text-sm font-semibold text-white shadow-[0_10px_24px_-8px_rgba(14,122,86,0.5)] transition hover:-translate-y-0.5 hover:bg-[#0B2A22]"
              >
                Launch Orchestrator
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => onNavigate('oracle')}
                className="inline-flex items-center gap-2 rounded-full border border-[#0B2A22]/15 bg-white px-5 py-2.5 text-sm font-semibold text-[#0B2A22] shadow-sm transition hover:-translate-y-0.5 hover:border-[#0E7A56]/40 hover:bg-[#F3F7F4]"
              >
                <FlaskConical className="h-4 w-4 text-[#0E7A56]" />
                Explore Carbon Lab
              </button>
              <button
                type="button"
                onClick={() => onNavigate('baseline')}
                className="inline-flex items-center gap-1.5 rounded-full px-3 py-2 text-sm font-semibold text-[#3B554D] transition hover:text-[#0E7A56]"
              >
                <Scale className="h-4 w-4" />
                Compare Policies
              </button>
            </div>
          </div>

          <div className="lg:col-span-5">
            <BiosphereIllustration
              smallLabel={smallLabel}
              mediumLabel={mediumLabel}
              largeLabel={largeLabel}
            />
          </div>
        </div>

        {/* Live telemetry strip (100% real backend data) */}
        <div className="relative mt-9 grid grid-cols-2 gap-3 border-t border-[#0B2A22]/10 pt-6 sm:grid-cols-4">
          <div className="rounded-xl bg-[#F3F7F4] px-4 py-3">
            <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#4C665E]">
              Tasks Orchestrated
            </div>
            <div className="mt-1 font-display text-2xl font-bold text-[#0B2A22] receipt-mono">
              {metrics ? metrics.total_tasks : '—'}
            </div>
          </div>
          <div className="rounded-xl bg-[#F3F7F4] px-4 py-3">
            <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#4C665E]">
              Energy Recorded
            </div>
            <div className="mt-1 font-display text-2xl font-bold text-[#0E7A56] receipt-mono">
              {metrics ? formatKwh(metrics.total_energy_kwh) : '—'}
            </div>
          </div>
          <div className="rounded-xl bg-[#F3F7F4] px-4 py-3">
            <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#4C665E]">
              CO₂e Accounted
            </div>
            <div className="mt-1 font-display text-2xl font-bold text-[#1A6B8A] receipt-mono">
              {metrics ? formatCarbon(metrics.total_carbon_kg) : '—'}
            </div>
          </div>
          <div className="rounded-xl bg-[#F3F7F4] px-4 py-3">
            <div className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#4C665E]">
              <Cpu className="h-3 w-3 text-[#C87A1A]" />
              Local Models
            </div>
            <div className="mt-1 font-display text-2xl font-bold text-[#0B2A22] receipt-mono">
              {modelCount}
            </div>
          </div>
        </div>
      </section>

      {/* 4-Step Pipeline */}
      <section className="space-y-3.5">
        <div className="flex flex-wrap items-end justify-between gap-2 px-1">
          <div>
            <div className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-[#0E7A56]">
              How It Works
            </div>
            <h2 className="mt-0.5 font-display text-2xl font-bold tracking-[-0.02em] text-[#0B2A22]">
              A carbon-conscious lifecycle for every prompt
            </h2>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('orchestrate')}
            className="inline-flex items-center gap-1 text-xs font-semibold text-[#0E7A56] transition hover:text-[#0B2A22]"
          >
            Try it live <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
          {PIPELINE_STEPS.map(({ step, title, desc, accent, bg, icon: Icon }) => (
            <div
              key={step}
              className="prism-surface prism-surface-hover flex flex-col p-5"
              style={{ borderTopWidth: 3, borderTopColor: accent }}
            >
              <div className="flex items-center justify-between">
                <div
                  className="flex h-9 w-9 items-center justify-center rounded-xl"
                  style={{ backgroundColor: bg, color: accent }}
                >
                  <Icon className="h-5 w-5" />
                </div>
                <span className="font-mono text-[10.5px] font-semibold text-[#4C665E]">{step}</span>
              </div>
              <h3 className="mt-3.5 font-display text-base font-bold text-[#0B2A22]">{title}</h3>
              <p className="mt-1 text-xs leading-relaxed text-[#4C665E]">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Environmental Mission Pillars */}
      <section className="grid grid-cols-1 gap-3.5 md:grid-cols-3">
        {PILLARS.map(({ title, body, icon: Icon, color }) => (
          <div key={title} className="prism-surface prism-surface-hover p-5">
            <div
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl"
              style={{ backgroundColor: `${color}18`, color }}
            >
              <Icon className="h-5 w-5" />
            </div>
            <h3 className="mt-3 font-display text-[17px] font-bold text-[#0B2A22]">{title}</h3>
            <p className="mt-1.5 text-xs leading-relaxed text-[#4C665E]">{body}</p>
          </div>
        ))}
      </section>
    </div>
  )
}
