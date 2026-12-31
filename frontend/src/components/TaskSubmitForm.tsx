import { useState } from 'react'
import { ArrowRight, Loader2 } from 'lucide-react'
import type {
  QualityRequirement,
  RoutingPolicy,
  TaskCategory,
  TaskCreatePayload,
} from '../types'

interface TaskSubmitFormProps {
  submitting: boolean
  disabled?: boolean
  onSubmit: (payload: TaskCreatePayload) => void
}

const PRESETS: Array<{
  code: string
  label: string
  prompt: string
  category: TaskCategory
  quality: QualityRequirement
}> = [
  {
    code: '01',
    label: 'Quick QA',
    prompt: 'What is the capital of Japan and what currency is used there?',
    category: 'qa',
    quality: 'standard',
  },
  {
    code: '02',
    label: 'Python Regex',
    prompt:
      'Write a Python function to validate email addresses using regex and include two example test cases with brief explanation.',
    category: 'coding',
    quality: 'standard',
  },
  {
    code: '03',
    label: 'System Design',
    prompt:
      'Compare SQLite and PostgreSQL for a local-first AI agent platform: 1. Analyze concurrency, persistence, and failure modes step-by-step. 2. Evaluate memory footprint and CPU energy trade-offs. 3. Recommend an architecture with migration criteria.',
    category: 'analysis',
    quality: 'high',
  },
]

export function TaskSubmitForm({ submitting, disabled, onSubmit }: TaskSubmitFormProps) {
  const [prompt, setPrompt] = useState('')
  const [category, setCategory] = useState<string>('auto')
  const [quality, setQuality] = useState<QualityRequirement>('standard')
  const [policy, setPolicy] = useState<RoutingPolicy>('green_adaptive')
  const [runBaseline, setRunBaseline] = useState(false)
  const [maxEscalations, setMaxEscalations] = useState(2)

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!prompt.trim() || submitting || disabled) return
    onSubmit({
      prompt: prompt.trim(),
      category: category === 'auto' ? null : (category as TaskCategory),
      quality_requirement: quality,
      routing_policy: policy,
      run_baseline: runBaseline,
      async_mode: true,
      max_escalations: maxEscalations,
    })
  }

  return (
    <form onSubmit={handleSubmit} className="prism-surface relative overflow-hidden p-5 pl-6 sm:p-6 sm:pl-7">
      <span className="spectrum-beam-vertical absolute inset-y-0 left-0 w-[3px]" aria-hidden="true" />

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="font-mono text-[10.5px] font-semibold uppercase tracking-[0.12em] text-[#0E7A56]">
          Dispatch Task
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {PRESETS.map((ex) => (
            <button
              key={ex.code}
              type="button"
              onClick={() => {
                setPrompt(ex.prompt)
                setCategory(ex.category)
                setQuality(ex.quality)
              }}
              className="border border-[#0B2A22]/20 bg-[#F3F7F4] px-2.5 py-1 font-mono text-[10px] font-medium text-[#0B2A22] transition hover:border-[#0B2A22] hover:bg-[#0B2A22] hover:text-white"
            >
              <span className="mr-1 text-[#0E7A56]">{ex.code}</span>
              {ex.label}
            </button>
          ))}
        </div>
      </div>

      <textarea
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        placeholder="Enter a prompt, coding challenge, math problem, or analysis task..."
        rows={3}
        className="w-full resize-y border border-[#0B2A22]/20 bg-[#F7FAF8] p-3.5 text-[14px] leading-relaxed text-[#0B2A22] placeholder:text-[#6D859F] focus:border-[#0E7A56] focus:bg-white focus:outline-none"
      />

      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            aria-label="Category"
            className="border border-[#0B2A22]/20 bg-white px-2.5 py-1.5 font-mono text-[11px] text-[#0B2A22] focus:border-[#0E7A56] focus:outline-none"
          >
            <option value="auto">Category: Auto</option>
            <option value="qa">Q&amp;A</option>
            <option value="coding">Coding</option>
            <option value="math">Math</option>
            <option value="reasoning">Reasoning</option>
            <option value="analysis">Analysis</option>
            <option value="writing">Writing</option>
            <option value="summarization">Summary</option>
          </select>

          <select
            value={quality}
            onChange={(e) => setQuality(e.target.value as QualityRequirement)}
            aria-label="Quality Floor"
            className="border border-[#0B2A22]/20 bg-white px-2.5 py-1.5 font-mono text-[11px] text-[#0B2A22] focus:border-[#0E7A56] focus:outline-none"
          >
            <option value="low">Floor: Low (0.52)</option>
            <option value="standard">Floor: Std (0.66)</option>
            <option value="high">Floor: High (0.78)</option>
            <option value="strict">Floor: Strict (0.88)</option>
          </select>

          <select
            value={policy}
            onChange={(e) => setPolicy(e.target.value as RoutingPolicy)}
            aria-label="Policy"
            className="border border-[#0B2A22]/20 bg-white px-2.5 py-1.5 font-mono text-[11px] text-[#0B2A22] focus:border-[#0E7A56] focus:outline-none"
          >
            <option value="green_adaptive">GreenAgent Adaptive</option>
            <option value="complexity_rule">Static Rules (L/M/H)</option>
            <option value="cascade_small">Try Small First</option>
          </select>

          <select
            value={maxEscalations}
            onChange={(e) => setMaxEscalations(Number(e.target.value))}
            aria-label="Escalations"
            className="border border-[#0B2A22]/20 bg-white px-2.5 py-1.5 font-mono text-[11px] text-[#0B2A22] focus:border-[#0E7A56] focus:outline-none"
          >
            <option value={0}>Retry: Off</option>
            <option value={1}>Max 1 hop</option>
            <option value={2}>Max 2 hops</option>
            <option value={3}>Max 3 hops</option>
          </select>

          <label className="ml-1 inline-flex cursor-pointer items-center gap-1.5 font-mono text-[10.5px] text-[#3B554D]">
            <input
              type="checkbox"
              checked={runBaseline}
              onChange={(e) => setRunBaseline(e.target.checked)}
              className="h-3.5 w-3.5 accent-[#0E7A56]"
            />
            <span>+ Paired baseline</span>
          </label>
        </div>

        <button
          type="submit"
          disabled={!prompt.trim() || submitting || disabled}
          className="inline-flex h-9 items-center justify-center gap-2 border border-[#0B2A22] bg-[#0B2A22] px-5 font-mono text-[11px] font-semibold uppercase tracking-wider text-white transition hover:border-[#0E7A56] hover:bg-[#0E7A56] disabled:opacity-40"
        >
          {submitting ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              RUNNING
            </>
          ) : (
            <>
              RUN TASK
              <ArrowRight className="h-3.5 w-3.5" />
            </>
          )}
        </button>
      </div>
    </form>
  )
}
