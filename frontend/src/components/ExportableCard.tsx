import { useRef, useState } from 'react'
import { Check, Download, Loader2 } from 'lucide-react'
import { exportElementAsPng } from '../utils/exportPng'

interface ExportableCardProps {
  title?: React.ReactNode
  subtitle?: React.ReactNode
  filename: string
  headerBadges?: React.ReactNode
  extraActions?: React.ReactNode
  className?: string
  children: React.ReactNode
}

export function ExportableCard({
  title,
  subtitle,
  filename,
  headerBadges,
  extraActions,
  className = '',
  children,
}: ExportableCardProps) {
  const cardRef = useRef<HTMLDivElement | null>(null)
  const [exporting, setExporting] = useState(false)
  const [done, setDone] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const handleExport = async () => {
    if (!cardRef.current || exporting) return
    setExporting(true)
    setErr(null)
    try {
      await exportElementAsPng(cardRef.current, filename, { backgroundColor: '#FFFFFF' })
      setDone(true)
      window.setTimeout(() => setDone(false), 1800)
    } catch (e) {
      console.error('PNG export failed:', e)
      setErr('Export failed')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div ref={cardRef} className={`prism-surface animate-fade-up p-5 sm:p-6 ${className}`}>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          {title && (
            <div className="font-display text-[16px] font-semibold tracking-[-0.015em] text-[#0B2A22]">
              {title}
            </div>
          )}
          {subtitle && (
            <p className="mt-0.5 text-[12px] leading-relaxed text-[#4C665E]">
              {subtitle}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {headerBadges}
          <div className="flex flex-wrap items-center gap-1.5" data-export-ignore="true">
            {extraActions}
            <button
              type="button"
              onClick={handleExport}
              disabled={exporting}
              title="Export crisp 3× PNG image"
              className="inline-flex items-center gap-1.5 rounded-full border border-[#0B2A22]/15 bg-[#F3F7F4] px-3 py-1.5 font-mono text-[10.5px] font-medium text-[#0B2A22] transition hover:border-[#0E7A56] hover:bg-[#0E7A56] hover:text-white disabled:opacity-50"
            >
              {exporting ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : done ? (
                <Check className="h-3 w-3" />
              ) : (
                <Download className="h-3 w-3" />
              )}
              {done ? 'Saved' : exporting ? 'Saving…' : 'PNG'}
            </button>
          </div>
        </div>
      </div>
      {err && (
        <div className="mb-2 text-xs text-[#B84434]" data-export-ignore="true">
          {err}
        </div>
      )}
      {children}
    </div>
  )
}
