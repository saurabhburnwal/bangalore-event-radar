import { useMemo } from 'react'
import { ExternalLink } from 'lucide-react'
import { SOURCE_LABELS, istDateTime } from '../lib/format'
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

  const card = 'rounded-xl border border-line bg-surface p-5'

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[2rem] font-bold leading-tight tracking-tight">Feed status</h1>
          <p className="mt-1 text-base text-muted">
            {last
              ? `${lastLabel} · Last usable check ${istDateTime.format(Date.parse(last))} IST`
              : 'Feed telemetry unavailable.'}
          </p>
        </div>
        <a
          href={`https://github.com/${repository}/actions/workflows/poll.yml`}
          target="_blank"
          rel="noopener noreferrer"
          className="ctl"
        >
          Open poll workflow
          <ExternalLink className="h-3.5 w-3.5" aria-hidden />
        </a>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className={card}>
          <h2 className="eyebrow">Hourly coverage (7d)</h2>
          <strong className="mt-2 block text-2xl font-semibold tabular-nums">
            {measured?.hours ? `${Math.round((100 * measured.covered) / measured.hours)}%` : '—'}
          </strong>
          <p className="mt-1 text-sm text-muted">
            {measured
              ? `${measured.covered} of ${measured.hours} completed hours in the last 7 days`
              : 'Completed hours over the last 7 days'}
          </p>
        </div>
        <div className={card}>
          <h2 className="eyebrow">Longest gap</h2>
          <strong className="mt-2 block text-2xl font-semibold tabular-nums">
            {measured ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : '—'}
          </strong>
          <p className="mt-1 text-sm text-muted">Between usable polls</p>
        </div>
      </div>

      {hourlyBars.length > 0 && (
        <div className={card}>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="eyebrow">Hourly poll uptime ({hourlyBars.length}h)</h2>
            <div className="flex items-center gap-3 text-xs text-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-accent" /> Usable poll
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-urgent/40" /> No poll
              </span>
            </div>
          </div>
          <div className="grid auto-rows-3 grid-cols-42 gap-0.5 sm:flex sm:h-8">
            {hourlyBars.map(bar => (
              <div
                key={bar.slot}
                title={`${bar.label} IST · ${bar.count} usable poll${bar.count === 1 ? '' : 's'}`}
                className={`flex-1 rounded-sm transition-opacity hover:opacity-80 ${
                  bar.count > 0 ? 'bg-accent' : 'bg-urgent/40'
                }`}
              />
            ))}
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full min-w-[46rem] text-left text-sm">
          <thead>
            <tr className="border-b border-line text-xs text-muted [&>th]:px-4 [&>th]:py-3 [&>th]:font-medium">
              <th scope="col">Source</th>
              <th scope="col">Latest attempt</th>
              <th scope="col">Events read</th>
              <th scope="col">Last usable check (IST)</th>
              <th scope="col">Freshness</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {entries.map(([key, row]) => {
              const fresh = stale(row.last_usable, now)
              const healthy = row.outcome === 'complete'
              const pct = row.events ? Math.max(6, Math.round((row.events / maxEvents) * 100)) : 0
              return (
                <tr key={key} className="hover:bg-ink/[0.04] [&>td]:px-4 [&>td]:py-3">
                  <th scope="row" className="px-4 py-3 font-medium">
                    <span className={`inline-flex items-center gap-2 ${healthy ? 'text-ink' : 'text-urgent'}`}>
                      <span className={`h-2 w-2 shrink-0 rounded-full ${healthy ? 'bg-accent' : 'bg-urgent'}`} aria-hidden />
                      {SOURCE_LABELS[key] || key}
                    </span>
                  </th>
                  <td className={healthy ? 'text-muted' : 'font-medium text-urgent'}>{row.outcome || 'Unknown'}</td>
                  <td>
                    <div className="flex items-center gap-2.5">
                      <span className="w-8 tabular-nums">{row.events ?? '—'}</span>
                      {pct > 0 && (
                        <div className="h-1.5 w-24 overflow-hidden rounded-full bg-ink/10">
                          <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
                        </div>
                      )}
                    </div>
                  </td>
                  <td className="tabular-nums text-muted">
                    {row.last_usable ? `${istDateTime.format(Date.parse(row.last_usable))} IST` : '—'}
                  </td>
                  <td className={fresh === 'Fresh' ? 'text-muted' : 'font-medium text-urgent'}>{fresh}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
