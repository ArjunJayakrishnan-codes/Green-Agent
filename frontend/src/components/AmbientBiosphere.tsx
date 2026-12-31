/**
 * Living environmental atmosphere layer representing clean energy flow,
 * sunlit canopy rays, gentle drifting leaves, oxygen/dew motes, and soft
 * layered botanical horizon hills. Pure CSS/SVG, pointer-events-none,
 * GPU-composited, reduced-motion safe.
 */

const LEAVES = [
  { left: '2%', top: '12%', size: 30, dur: '18s', delay: '0s', color: '#0E7A56', opacity: 0.28, variant: 'a' },
  { left: '94%', top: '16%', size: 34, dur: '22s', delay: '-4s', color: '#1FB881', opacity: 0.26, variant: 'b' },
  { left: '6%', top: '42%', size: 22, dur: '16s', delay: '-8s', color: '#3F9A77', opacity: 0.30, variant: 'c' },
  { left: '96%', top: '40%', size: 26, dur: '20s', delay: '-11s', color: '#1A6B8A', opacity: 0.24, variant: 'a' },
  { left: '1%', top: '68%', size: 28, dur: '21s', delay: '-3s', color: '#1FB881', opacity: 0.25, variant: 'b' },
  { left: '92%', top: '66%', size: 32, dur: '24s', delay: '-14s', color: '#0E7A56', opacity: 0.26, variant: 'c' },
  { left: '14%', top: '8%', size: 20, dur: '19s', delay: '-6s', color: '#C87A1A', opacity: 0.22, variant: 'b' },
  { left: '84%', top: '10%', size: 24, dur: '23s', delay: '-9s', color: '#4B9F80', opacity: 0.25, variant: 'a' },
  { left: '9%', top: '82%', size: 24, dur: '17s', delay: '-12s', color: '#1A6B8A', opacity: 0.22, variant: 'c' },
  { left: '88%', top: '80%', size: 26, dur: '25s', delay: '-2s', color: '#C87A1A', opacity: 0.21, variant: 'a' },
]

const OXYGEN_MOTES = [
  { left: '5%', top: '92%', size: 7, dur: '11s', delay: '-1s', color: '#1FB881' },
  { left: '15%', top: '96%', size: 5, dur: '13s', delay: '-4s', color: '#0E7A56' },
  { left: '28%', top: '94%', size: 6, dur: '15s', delay: '-9s', color: '#1A6B8A' },
  { left: '42%', top: '95%', size: 4.5, dur: '12s', delay: '-6s', color: '#1FB881' },
  { left: '56%', top: '97%', size: 6, dur: '14s', delay: '-2s', color: '#C87A1A' },
  { left: '70%', top: '93%', size: 5, dur: '13s', delay: '-11s', color: '#0E7A56' },
  { left: '83%', top: '96%', size: 7, dur: '12s', delay: '-5s', color: '#1FB881' },
  { left: '95%', top: '92%', size: 5.5, dur: '14s', delay: '-8s', color: '#1A6B8A' },
  { left: '22%', top: '86%', size: 4, dur: '16s', delay: '-13s', color: '#3F9A77' },
  { left: '76%', top: '88%', size: 4.5, dur: '15s', delay: '-7s', color: '#1FB881' },
]

export function AmbientBiosphere() {
  return (
    <div
      aria-hidden="true"
      className="ambient-biosphere pointer-events-none fixed inset-0 -z-10 overflow-hidden"
    >
      {/* Slow-breathing sunlit canopy color washes */}
      <div className="canopy-orb canopy-orb-jade" />
      <div className="canopy-orb canopy-orb-stream" />
      <div className="canopy-orb canopy-orb-sun" />

      {/* Diagonal dappled sunlight shafts from top-left canopy */}
      <div className="sunbeam sunbeam-1" />
      <div className="sunbeam sunbeam-2" />
      <div className="sunbeam sunbeam-3" />

      {/* Flowing wind current ribbons across the viewport */}
      <svg
        viewBox="0 0 1440 900"
        preserveAspectRatio="xMidYMid slice"
        className="absolute inset-0 h-full w-full"
        fill="none"
      >
        <path
          d="M-80 180 C180 90, 340 290, 620 190 S1080 90, 1520 210"
          stroke="#0E7A56"
          strokeOpacity="0.14"
          strokeWidth="1.6"
          strokeDasharray="10 14"
          className="wind-stream-path"
        />
        <path
          d="M-60 460 C220 380, 480 540, 760 450 S1180 350, 1520 480"
          stroke="#1A6B8A"
          strokeOpacity="0.11"
          strokeWidth="1.4"
          strokeDasharray="8 16"
          className="wind-stream-path-slow"
        />
        <path
          d="M-80 720 C240 620, 500 790, 820 700 S1220 620, 1520 740"
          stroke="#0E7A56"
          strokeOpacity="0.12"
          strokeWidth="1.5"
          strokeDasharray="12 18"
          className="wind-stream-path-slow"
        />
      </svg>

      {/* Layered organic rolling hills along the bottom edge */}
      <svg
        viewBox="0 0 1440 220"
        preserveAspectRatio="none"
        className="hill-breathe absolute bottom-0 left-0 h-[150px] w-full sm:h-[180px]"
        fill="none"
      >
        <defs>
          <linearGradient id="hillBack" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#1A6B8A" stopOpacity="0.09" />
            <stop offset="50%" stopColor="#1FB881" stopOpacity="0.08" />
            <stop offset="100%" stopColor="#C87A1A" stopOpacity="0.06" />
          </linearGradient>
          <linearGradient id="hillFront" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#0E7A56" stopOpacity="0.11" />
            <stop offset="55%" stopColor="#1FB881" stopOpacity="0.09" />
            <stop offset="100%" stopColor="#1A6B8A" stopOpacity="0.09" />
          </linearGradient>
        </defs>
        <path
          d="M0 128 C240 68, 460 156, 720 112 C980 68, 1200 146, 1440 94 L1440 220 L0 220 Z"
          fill="url(#hillBack)"
        />
        <path
          d="M0 158 C220 118, 420 192, 680 148 C960 100, 1200 182, 1440 132 L1440 220 L0 220 Z"
          fill="url(#hillFront)"
        />
      </svg>

      {/* Gently swaying corner botanical fronds */}
      <svg
        viewBox="0 0 120 180"
        className="frond-sway-left absolute bottom-0 left-0 h-32 w-24 text-[#0E7A56] opacity-[0.22] sm:h-40 sm:w-28"
        fill="none"
      >
        <path d="M18 180 C24 128, 36 82, 62 22" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M30 138 C10 126, 8 106, 28 112" fill="currentColor" fillOpacity="0.65" />
        <path d="M36 122 C58 114, 70 96, 48 96" fill="currentColor" fillOpacity="0.65" />
        <path d="M40 96 C20 84, 18 64, 42 70" fill="currentColor" fillOpacity="0.6" />
        <path d="M48 76 C70 68, 82 52, 58 50" fill="currentColor" fillOpacity="0.6" />
        <path d="M56 48 C40 34, 46 16, 62 22" fill="currentColor" fillOpacity="0.55" />
      </svg>

      <svg
        viewBox="0 0 120 180"
        className="frond-sway-right absolute bottom-0 right-0 h-32 w-24 text-[#1A6B8A] opacity-[0.20] sm:h-40 sm:w-28"
        fill="none"
      >
        <path d="M102 180 C94 128, 82 82, 56 26" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M90 140 C110 128, 112 108, 92 114" fill="currentColor" fillOpacity="0.6" />
        <path d="M84 120 C62 112, 50 94, 72 94" fill="currentColor" fillOpacity="0.6" />
        <path d="M78 96 C98 84, 100 64, 76 70" fill="currentColor" fillOpacity="0.55" />
        <path d="M70 76 C48 68, 36 52, 60 50" fill="currentColor" fillOpacity="0.55" />
        <path d="M62 48 C78 34, 72 18, 56 26" fill="currentColor" fillOpacity="0.5" />
      </svg>

      {/* Drifting sculpted multi-vein leaves along the margins */}
      {LEAVES.map((leaf, idx) => (
        <svg
          key={idx}
          viewBox="0 0 28 28"
          className={`bio-leaf bio-leaf-${leaf.variant} absolute`}
          style={{
            left: leaf.left,
            top: leaf.top,
            width: leaf.size,
            height: leaf.size,
            opacity: leaf.opacity,
            color: leaf.color,
            animationDuration: leaf.dur,
            animationDelay: leaf.delay,
          }}
          fill="currentColor"
        >
          <path d="M14 2.5C8.2 7.2 5.8 13.4 8.1 19.3C9.2 22.1 11.4 24.4 14 26C16.6 24.4 18.8 22.1 19.9 19.3C22.2 13.4 19.8 7.2 14 2.5Z" />
          <path d="M14 6.5V24.5" stroke="#F3F7F4" strokeWidth="1.2" strokeLinecap="round" fill="none" />
          <path d="M14 14L10.2 10.6M14 17.5L17.8 14.2M14 19.5L10.6 16.5" stroke="#F3F7F4" strokeWidth="0.9" strokeLinecap="round" fill="none" />
        </svg>
      ))}

      {/* Rising photosynthesis oxygen / dew motes */}
      {OXYGEN_MOTES.map((p, idx) => (
        <span
          key={idx}
          className="bio-mote absolute rounded-full"
          style={{
            left: p.left,
            top: p.top,
            width: p.size,
            height: p.size,
            backgroundColor: p.color,
            boxShadow: `0 0 10px ${p.color}`,
            animationDuration: p.dur,
            animationDelay: p.delay,
          }}
        />
      ))}
    </div>
  )
}
