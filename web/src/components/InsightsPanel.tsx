import { X } from 'lucide-react'
import { SOURCE_LABELS, fmtCompactInr } from '../lib/format'

export interface InsightStats {
  active: number
  hackathons: number
  offices: number
  totalPrize: number
  avgPrize: number
  organizers: number
}

interface InsightsPanelProps {
  stats: InsightStats
  topicCounts: Array<[string, number]>
  sourceCounts: Array<[string, number]>
  activeTopic: string
  activeSource: string
  onToggleTopic: (topic: string) => void
  onToggleSource: (source: string) => void
  onClose: () => void
}

function Bars({
  title,
  rows,
  active,
  onToggle,
  labelOf,
}: {
  title: string
  rows: Array<[string, number]>
  active: string
  onToggle: (key: string) => void
  labelOf: (key: string) => string
}) {
  const max = rows[0]?.[1] || 1
  return (
    <div>
      <h3 className="eyebrow mb-2">{title}</h3>
      <ul className="space-y-1">
        {rows.slice(0, 6).map(([key, count]) => (
          <li key={key}>
            <button
              type="button"
              onClick={() => onToggle(key)}
              aria-pressed={active === key}
              className={`group flex w-full items-center gap-3 rounded-md px-2 py-1 text-left text-sm transition-colors hover:bg-ink/5 ${
                active === key ? 'bg-accent/10' : ''
              }`}
            >
              <span className="w-36 shrink-0 truncate" title={labelOf(key)}>{labelOf(key)}</span>
              <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-ink/10">
                <span
                  className="block h-full rounded-full bg-accent"
                  style={{ width: `${Math.max(6, Math.round((count / max) * 100))}%` }}
                />
              </span>
              <span className="w-8 text-right tabular-nums text-muted">{count}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Numbers and breakdowns that used to be the hero and metric tiles. Opened from the "Insights" link. */
export function InsightsPanel({
  stats,
  topicCounts,
  sourceCounts,
  activeTopic,
  activeSource,
  onToggleTopic,
  onToggleSource,
  onClose,
}: InsightsPanelProps) {
  const figures: Array<[string, string]> = [
    ['Active & upcoming', String(stats.active)],
    ['Hackathons', String(stats.hackathons)],
    ['Office visits', String(stats.offices)],
    ['Combined prizes', stats.totalPrize ? fmtCompactInr(stats.totalPrize) : '—'],
    ['Average prize', stats.avgPrize ? fmtCompactInr(stats.avgPrize) : '—'],
    ['Organizers', String(stats.organizers)],
  ]
  return (
    <section aria-label="Insights" className="panel animate-panel-in space-y-6 p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold">Insights</h2>
        <button type="button" onClick={onClose} aria-label="Close insights" className="rounded-md p-1 text-muted hover:text-ink">
          <X className="h-4 w-4" />
        </button>
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 lg:grid-cols-6">
        {figures.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="mt-0.5 text-xl font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {(topicCounts.length > 0 || sourceCounts.length > 0) && (
        <div className="grid gap-8 border-t border-line pt-5 lg:grid-cols-2">
          <Bars title="Trending topics" rows={topicCounts} active={activeTopic} onToggle={onToggleTopic} labelOf={k => k} />
          <Bars
            title="Active listings by source"
            rows={sourceCounts}
            active={activeSource}
            onToggle={onToggleSource}
            labelOf={k => SOURCE_LABELS[k] || k}
          />
        </div>
      )}
    </section>
  )
}
