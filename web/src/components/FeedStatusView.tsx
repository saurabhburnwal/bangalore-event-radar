import { useMemo } from 'react'
import { ExternalLink } from 'lucide-react'
import { SOURCE_LABELS, SOURCE_STYLE, istDateTime } from '../lib/format'
import { metrics, stale } from '../lib/status'
import type { StatusData } from '../types'

interface FeedStatusViewProps {
  status: StatusData | null
  repository: string
}

export function FeedStatusView({ status, repository }: FeedStatusViewProps) {
  const now = Date.now()
  const last = status?.last_usable
  const lastLabel = last ? stale(last, now) : 'Unknown'
  const measured = status && status.started_at && Array.isArray(status.polls) ? metrics(status, now) : null
  const minutes = measured ? Math.floor(measured.gap / 60000) : 0
  const entries = Object.entries(status?.sources ?? {})
  const maxEvents = Math.max(1, ...entries.map(([, row]) => row.events ?? 0))

  const hourlyBars = useMemo(() => {
    if (!status?.started_at || !Array.isArray(status.polls)) return []
    const HOUR = 3600000
    const first = Math.ceil(Date.parse(status.started_at) / HOUR) * HOUR
    const current = Math.floor(now / HOUR) * HOUR
    const start = Math.max(first, current - 168 * HOUR)
    const countByHour = new Map<number, number>()
    for (const stamp of status.polls) {
      const ms = Date.parse(stamp)
      if (!Number.isFinite(ms)) continue
      const slot = Math.floor(ms / HOUR) * HOUR
      countByHour.set(slot, (countByHour.get(slot) || 0) + 1)
    }
    const bars: Array<{ slot: number; count: number; label: string }> = []
    for (let t = start; t < current; t += HOUR) {
      bars.push({
        slot: t,
        count: countByHour.get(t) || 0,
        label: istDateTime.format(t),
      })
    }
    return bars
  }, [status, now])

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
            Feed Health &amp; Coverage
          </h2>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            {last
              ? `${lastLabel} · Last usable check ${istDateTime.format(Date.parse(last))} IST`
              : 'Feed telemetry unavailable.'}
          </p>
        </div>
        <a
          href={`https://github.com/${repository}/actions/workflows/poll.yml`}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
        >
          Open Poll Workflow
          <ExternalLink className="h-3.5 w-3.5" />
        </a>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-white/[0.08] dark:bg-[#111520]">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Hourly Coverage (7d)
          </span>
          <strong className="mt-2 block text-3xl font-bold tabular-nums text-slate-900 dark:text-slate-50">
            {measured?.hours ? `${Math.round((100 * measured.covered) / measured.hours)}%` : '—'}
          </strong>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {measured
              ? `${measured.covered} of ${measured.hours} completed hours in last 7 days`
              : 'Completed hours over last 7 days'}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-white/[0.08] dark:bg-[#111520]">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Longest Gap
          </span>
          <strong className="mt-2 block text-3xl font-bold tabular-nums text-slate-900 dark:text-slate-50">
            {measured ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : '—'}
          </strong>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Between usable polls</p>
        </div>
      </div>

      {hourlyBars.length > 0 && (
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-white/[0.08] dark:bg-[#111520]">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Hourly Poll Uptime Timeline ({hourlyBars.length}h)
            </span>
            <div className="flex items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500/80" /> Usable poll
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-slate-200 dark:bg-white/10" /> No poll
              </span>
            </div>
          </div>
          <div className="flex h-8 items-stretch gap-0.5 overflow-hidden rounded-lg">
            {hourlyBars.map(bar => (
              <div
                key={bar.slot}
                title={`${bar.label} IST · ${bar.count} usable poll${bar.count === 1 ? '' : 's'}`}
                className={`flex-1 rounded-[2px] transition-opacity hover:opacity-80 ${
                  bar.count > 0 ? 'bg-emerald-500/80 dark:bg-emerald-400/75' : 'bg-slate-200/80 dark:bg-white/[0.08]'
                }`}
              />
            ))}
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-2xl border border-slate-200/80 bg-white dark:border-white/[0.08] dark:bg-[#111520]">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200/80 bg-slate-50/70 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-slate-400">
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">Latest Attempt</th>
              <th className="px-4 py-3">Events Read</th>
              <th className="px-4 py-3">Last Usable Check (IST)</th>
              <th className="px-4 py-3">Freshness</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-white/[0.06]">
            {entries.map(([key, row]) => {
              const fresh = stale(row.last_usable, now)
              const style = SOURCE_STYLE[key] ?? SOURCE_STYLE.googlealerts
              const pct = row.events ? Math.max(6, Math.round((row.events / maxEvents) * 100)) : 0
              return (
                <tr key={key} className="hover:bg-slate-50/60 dark:hover:bg-white/[0.02]">
                  <td className="px-4 py-3 font-semibold text-slate-900 dark:text-slate-100">
                    <span className={`inline-flex rounded-md px-2 py-0.5 text-xs font-semibold ring-1 ${style.badge}`}>
                      {SOURCE_LABELS[key] || key}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`font-semibold ${
                        row.outcome === 'complete'
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : row.outcome === 'partial'
                            ? 'text-amber-600 dark:text-amber-400'
                            : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {row.outcome || 'Unknown'}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2.5">
                      <span className="w-8 tabular-nums text-slate-700 dark:text-slate-300">{row.events ?? '—'}</span>
                      {pct > 0 && (
                        <div className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-slate-100 dark:bg-white/[0.06] sm:block">
                          <div className={`h-full rounded-full ${style.bar}`} style={{ width: `${pct}%` }} />
                        </div>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 tabular-nums text-slate-600 dark:text-slate-400">
                    {row.last_usable ? `${istDateTime.format(Date.parse(row.last_usable))} IST` : '—'}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`font-semibold ${
                        fresh === 'Fresh'
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-amber-600 dark:text-amber-400'
                      }`}
                    >
                      {fresh}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
