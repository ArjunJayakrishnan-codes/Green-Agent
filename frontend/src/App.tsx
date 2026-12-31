import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertCircle } from 'lucide-react'
import { api } from './api'
import { AmbientBiosphere } from './components/AmbientBiosphere'
import { BaselineComparison } from './components/BaselineComparison'
import { ChartsPanel } from './components/ChartsPanel'
import { ExecutionView } from './components/ExecutionView'
import { Header, type NavTabKey } from './components/Header'
import { HomePage } from './components/HomePage'
import { KpiCards } from './components/KpiCards'
import { OracleEvalPanel } from './components/OracleEvalPanel'
import { ResearchPanel } from './components/ResearchPanel'
import { RoutingFlowDiagram } from './components/RoutingFlowDiagram'
import { TaskHistoryTable } from './components/TaskHistoryTable'
import { TaskSubmitForm } from './components/TaskSubmitForm'
import type {
  HealthResponse,
  HistoryResponse,
  MetricsResponse,
  ModelsResponse,
  TaskCreatePayload,
  TaskResponse,
} from './types'

export default function App() {
  const [tab, setTab] = useState<NavTabKey>('home')
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null)
  const [models, setModels] = useState<ModelsResponse | null>(null)
  const [history, setHistory] = useState<HistoryResponse | null>(null)
  const [selectedTask, setSelectedTask] = useState<TaskResponse | null>(null)
  const [loadingMeta, setLoadingMeta] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [runningBaseline, setRunningBaseline] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const pollRef = useRef<number | null>(null)

  const refreshMeta = useCallback(async () => {
    setLoadingMeta(true)
    try {
      const [h, m, hist, mod] = await Promise.all([
        api.getHealth(),
        api.getMetrics(),
        api.getHistory({ limit: 100 }),
        api.getModels(),
      ])
      setHealth(h)
      setMetrics(m)
      setHistory(hist)
      setModels(mod)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach GreenAgent backend.')
    } finally {
      setLoadingMeta(false)
    }
  }, [])

  useEffect(() => {
    refreshMeta()
  }, [refreshMeta])

  useEffect(() => {
    if (pollRef.current) {
      window.clearTimeout(pollRef.current)
      pollRef.current = null
    }
    if (!selectedTask) return
    if (['completed', 'failed'].includes(selectedTask.status)) return

    pollRef.current = window.setTimeout(async () => {
      try {
        const updated = await api.getTask(selectedTask.task_id)
        setSelectedTask(updated)
        if (['completed', 'failed'].includes(updated.status)) {
          refreshMeta()
        }
      } catch (err) {
        console.error('Polling error:', err)
      }
    }, 900)

    return () => {
      if (pollRef.current) window.clearTimeout(pollRef.current)
    }
  }, [selectedTask, refreshMeta])

  const handleSubmitTask = async (payload: TaskCreatePayload) => {
    setSubmitting(true)
    setError(null)
    try {
      const created = await api.submitTask(payload)
      setSelectedTask(created)
      setTab('orchestrate')
      refreshMeta()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Task submission failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleSelectTask = async (taskId: string) => {
    setError(null)
    try {
      const detail = await api.getTask(taskId)
      setSelectedTask(detail)
      setTab('orchestrate')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load task details.')
    }
  }

  const handleRunBaseline = async (taskId: string) => {
    setRunningBaseline(true)
    setError(null)
    try {
      const updated = await api.runBaseline(taskId)
      setSelectedTask(updated)
      await refreshMeta()
      setTab('baseline')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Baseline run failed.')
    } finally {
      setRunningBaseline(false)
    }
  }

  return (
    <div className="relative min-h-screen pb-12">
      <AmbientBiosphere />
      <Header
        activeTab={tab}
        onSelectTab={setTab}
        historyCount={history?.total ?? 0}
        health={health}
        metrics={metrics}
        models={models}
        loading={loadingMeta}
        onRefresh={refreshMeta}
      />

      <main className="mx-auto max-w-[1280px] space-y-5 px-4 pt-6 sm:px-6">
        {loadingMeta && (
          <div className="overflow-hidden rounded-full bg-[#DCE6E1]" aria-label="Loading telemetry">
            <div className="spectrum-beam h-1 w-full rounded-full" />
          </div>
        )}
        {health && health.notes.length > 0 && (
          <div className="flex items-start gap-2.5 rounded-xl border border-[#C97A16]/30 bg-[#FBF1E3] px-4 py-2.5 text-xs text-[#7B4B0E]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#C97A16]" />
            <div className="space-y-0.5">
              {health.notes.map((note, idx) => (
                <div key={idx}>{note}</div>
              ))}
            </div>
          </div>
        )}

        {error && (
          <div className="flex items-start gap-2.5 rounded-xl border border-[#B03A2E]/30 bg-[#FBECEB] px-4 py-2.5 text-xs text-[#812A21]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#B03A2E]" />
            <span>
              <strong className="font-semibold">Error:</strong> {error}
            </span>
          </div>
        )}

        {tab !== 'home' && <KpiCards metrics={metrics} />}

        <div key={tab} className="animate-fade-up space-y-5">
        {tab === 'home' && (
          <HomePage
            health={health}
            metrics={metrics}
            models={models}
            onNavigate={setTab}
          />
        )}

        {tab === 'orchestrate' && (
          <div className="space-y-5">
            <RoutingFlowDiagram models={models} task={selectedTask} metrics={metrics} />
            <TaskSubmitForm
              submitting={submitting}
              disabled={health !== null && !health.ollama_reachable}
              onSubmit={handleSubmitTask}
            />
            {selectedTask && (
              <ExecutionView
                task={selectedTask}
                runningBaseline={runningBaseline}
                onRunBaseline={handleRunBaseline}
              />
            )}
          </div>
        )}

        {tab === 'oracle' && (
          <OracleEvalPanel disabled={health !== null && !health.ollama_reachable} />
        )}

        {tab === 'research' && (
          <ResearchPanel
            disabled={health !== null && !health.ollama_reachable}
            onExperimentDone={refreshMeta}
          />
        )}

        {tab === 'analytics' && <ChartsPanel metrics={metrics} />}

        {tab === 'baseline' && (
          <BaselineComparison
            metrics={metrics}
            comparison={selectedTask?.baseline_comparison ?? null}
          />
        )}

        {tab === 'history' && (
          <TaskHistoryTable
            items={history?.items ?? []}
            selectedTaskId={selectedTask?.task_id ?? null}
            onSelect={handleSelectTask}
          />
        )}
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-[#0B2A22]/15 pt-4 font-mono text-[10px] uppercase tracking-wider text-[#4C665E]">
          <span>
            <strong className="text-[#0B2A22]">GREENAGENT</strong> · Optical Energy Orchestration Sheet
          </span>
          <span>windows_emi · CodeCarbon · SQLite WAL</span>
        </footer>
      </main>
    </div>
  )
}
