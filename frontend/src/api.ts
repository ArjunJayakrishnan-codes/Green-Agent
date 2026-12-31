import type {
  BenchmarkSuiteInfo,
  ExperimentCreatePayload,
  ExperimentDetailResponse,
  ExperimentSummaryItem,
  HealthResponse,
  HistoryResponse,
  MetricsResponse,
  ModelsResponse,
  SustainabilityReceipt,
  TaskCreatePayload,
  TaskResponse,
} from './types'

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${url}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const data = await res.json()
      if (data?.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch {
      // keep status text
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  getHealth: () => requestJson<HealthResponse>('/api/health'),
  getModels: () => requestJson<ModelsResponse>('/api/models'),
  getMetrics: () => requestJson<MetricsResponse>('/api/metrics'),
  getHistory: (params?: { limit?: number; offset?: number; category?: string; complexity?: string }) => {
    const qs = new URLSearchParams()
    if (params?.limit) qs.set('limit', String(params.limit))
    if (params?.offset) qs.set('offset', String(params.offset))
    if (params?.category) qs.set('category', params.category)
    if (params?.complexity) qs.set('complexity', params.complexity)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return requestJson<HistoryResponse>(`/api/history${suffix}`)
  },
  getTask: (taskId: string) => requestJson<TaskResponse>(`/api/tasks/${taskId}`),
  getReceipt: (taskId: string) => requestJson<SustainabilityReceipt>(`/api/tasks/${taskId}/receipt`),
  submitTask: (payload: TaskCreatePayload) =>
    requestJson<TaskResponse>('/api/tasks', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  runBaseline: (taskId: string) =>
    requestJson<TaskResponse>(`/api/tasks/${taskId}/baseline`, {
      method: 'POST',
    }),
  getBenchmarkSuites: () => requestJson<BenchmarkSuiteInfo[]>('/api/benchmarks/suites'),
  listExperiments: () => requestJson<ExperimentSummaryItem[]>('/api/experiments'),
  getExperiment: (experimentId: string) =>
    requestJson<ExperimentDetailResponse>(`/api/experiments/${experimentId}`),
  createExperiment: (payload: ExperimentCreatePayload) =>
    requestJson<ExperimentDetailResponse>('/api/experiments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  exportExperimentUrl: (
    experimentId: string,
    format: 'csv_tasks' | 'csv_summary' | 'latex' | 'markdown' | 'json',
  ) => `/api/experiments/${experimentId}/export?format=${format}`,
}

export function formatKwh(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  if (value === 0) return '0 kWh'
  if (value < 0.0001) return `${(value * 1_000_000).toFixed(2)} µWh`
  if (value < 0.01) return `${(value * 1000).toFixed(4)} Wh`
  return `${value.toFixed(6)} kWh`
}

export function formatCarbon(kg: number | null | undefined): string {
  if (kg === null || kg === undefined) return '—'
  const g = kg * 1000
  if (g === 0) return '0 g CO₂'
  if (g < 0.001) return `${(g * 1000).toFixed(3)} mg CO₂`
  if (g < 1) return `${g.toFixed(4)} g CO₂`
  return `${g.toFixed(3)} g CO₂`
}

export function formatLatency(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '—'
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(2)} s`
}

export function formatPct(val: number | null | undefined): string {
  if (val === null || val === undefined) return '—'
  return `${val.toFixed(1)}%`
}
