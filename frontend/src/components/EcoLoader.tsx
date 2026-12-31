/**
 * Environmental Biosphere loading indicator used across tab switches
 * and async API fetches. Subtle, GPU-composited, reduced-motion safe.
 */

export function EcoLoader({
  label = 'Loading live telemetry…',
  sublabel = 'Fetching sustainable compute metrics',
  compact = false,
}: {
  label?: string
  sublabel?: string
  compact?: boolean
}) {
  return (
    <div
      className={`prism-surface flex flex-col items-center justify-center text-center animate-fade-up ${
        compact ? 'px-6 py-8' : 'px-8 py-14'
      }`}
      role="status"
      aria-live="polite"
    >
      <div className="relative flex h-16 w-16 items-center justify-center">
        {/* Rotating emerald wind ring */}
        <svg viewBox="0 0 64 64" className="absolute inset-0 h-16 w-16 animate-spin" style={{ animationDuration: '2.4s' }}>
          <defs>
            <linearGradient id="ecoLoaderRing" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#0E7A56" />
              <stop offset="55%" stopColor="#1FB881" />
              <stop offset="100%" stopColor="#1A6B8A" stopOpacity="0.15" />
            </linearGradient>
          </defs>
          <circle
            cx="32"
            cy="32"
            r="26"
            fill="none"
            stroke="url(#ecoLoaderRing)"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeDasharray="112 52"
          />
        </svg>

        {/* Breathing botanical leaf core */}
        <svg viewBox="0 0 28 28" className="leaf-sway h-7 w-7 text-[#0E7A56]" fill="currentColor" aria-hidden="true">
          <path d="M14 2.5C8.2 7.2 5.8 13.4 8.1 19.3C9.2 22.1 11.4 24.4 14 26C16.6 24.4 18.8 22.1 19.9 19.3C22.2 13.4 19.8 7.2 14 2.5Z" />
          <path d="M14 6.5V24" stroke="#FFFFFF" strokeWidth="1.4" strokeLinecap="round" fill="none" />
        </svg>
      </div>

      <div className="mt-4 font-display text-base font-bold text-[#0B2A22]">{label}</div>
      <p className="mt-0.5 text-xs text-[#4C665E]">{sublabel}</p>

      {/* Soft animated skeleton bars */}
      <div className="mt-5 w-full max-w-xs space-y-2">
        <div className="h-2 w-full overflow-hidden rounded-full bg-[#E6ECE9]">
          <div className="spectrum-beam h-full w-3/4 rounded-full opacity-70" />
        </div>
        <div className="mx-auto h-2 w-2/3 overflow-hidden rounded-full bg-[#E6ECE9]">
          <div className="spectrum-beam h-full w-1/2 rounded-full opacity-50" />
        </div>
      </div>
    </div>
  )
}
