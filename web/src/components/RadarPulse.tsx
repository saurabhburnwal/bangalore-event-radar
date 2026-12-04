interface RadarPulseProps {
  activeCount: number
  officeCount: number
  hackathonCount: number
}

export function RadarPulse({ activeCount, officeCount, hackathonCount }: RadarPulseProps) {
  return (
    <div
      className="relative flex h-28 w-28 shrink-0 items-center justify-center sm:h-32 sm:w-32"
      aria-hidden="true"
      title={`${activeCount} active events (${hackathonCount} hackathons, ${officeCount} office visits)`}
    >
      <svg viewBox="0 0 120 120" className="h-full w-full overflow-visible">
        <defs>
          <linearGradient id="radar-beam" x1="50%" y1="50%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="rgb(20 184 166)" stopOpacity="0.38" />
            <stop offset="100%" stopColor="rgb(20 184 166)" stopOpacity="0" />
          </linearGradient>
        </defs>

        {/* Concentric radar rings */}
        <circle cx="60" cy="60" r="54" fill="none" className="stroke-teal-500/20 dark:stroke-teal-400/20" strokeWidth="1" />
        <circle cx="60" cy="60" r="37" fill="none" className="stroke-teal-500/20 dark:stroke-teal-400/15" strokeWidth="1" strokeDasharray="3 3" />
        <circle cx="60" cy="60" r="20" fill="none" className="stroke-teal-500/25 dark:stroke-teal-400/20" strokeWidth="1" />

        {/* Crosshairs */}
        <line x1="60" y1="6" x2="60" y2="114" className="stroke-teal-500/15 dark:stroke-teal-400/15" strokeWidth="1" />
        <line x1="6" y1="60" x2="114" className="stroke-teal-500/15 dark:stroke-teal-400/15" strokeWidth="1" />

        {/* Sweeping cone */}
        <g className="animate-radar-spin">
          <path d="M60,60 L60,6 A54,54 0 0,1 108,33 Z" fill="url(#radar-beam)" />
          <line x1="60" y1="60" x2="60" y2="6" className="stroke-teal-500/70 dark:stroke-teal-300/70" strokeWidth="1.5" />
        </g>

        {/* Event blips */}
        {officeCount > 0 && (
          <g className="animate-radar-ping">
            <circle cx="84" cy="36" r="5" className="fill-amber-400/30" />
            <circle cx="84" cy="36" r="2.5" className="fill-amber-400" />
          </g>
        )}
        {hackathonCount > 0 && (
          <g className="animate-radar-ping" style={{ animationDelay: '0.9s' }}>
            <circle cx="34" cy="44" r="5" className="fill-teal-400/30" />
            <circle cx="34" cy="44" r="2.5" className="fill-teal-400" />
          </g>
        )}
        {activeCount > 0 && (
          <g className="animate-radar-ping" style={{ animationDelay: '1.7s' }}>
            <circle cx="76" cy="85" r="4.5" className="fill-indigo-400/30" />
            <circle cx="76" cy="85" r="2.2" className="fill-indigo-400" />
          </g>
        )}

        {/* Center beacon */}
        <circle cx="60" cy="60" r="3.5" className="fill-teal-500 dark:fill-teal-300" />
      </svg>
    </div>
  )
}
