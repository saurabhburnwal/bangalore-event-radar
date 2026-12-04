import type { StatusData } from '../types'

const HOUR = 3600000
const STALE_MS = HOUR

export function stale(stamp: string | null | undefined, now: number): 'Fresh' | 'Stale' | 'Unknown' {
  const time = stamp ? Date.parse(stamp) : NaN
  return Number.isFinite(time) ? (now - time < STALE_MS ? 'Fresh' : 'Stale') : 'Unknown'
}

export function metrics(data: StatusData, now: number): { covered: number; hours: number; gap: number } {
  const first = Math.ceil(Date.parse(data.started_at) / HOUR) * HOUR
  const current = Math.floor(now / HOUR) * HOUR
  const start = Math.max(first, current - 168 * HOUR)
  const times = (data.polls ?? [])
    .map(t => Date.parse(t))
    .filter(t => Number.isFinite(t) && t >= Math.max(Date.parse(data.started_at), start - 168 * HOUR) && t <= now)
    .sort((a, b) => a - b)

  const seen = new Set<number>()
  for (const t of times) {
    const slot = Math.floor(t / HOUR) * HOUR
    if (slot >= start && slot < current) seen.add(slot)
  }

  let gap = 0
  let prev = Date.parse(data.started_at)
  for (const t of times) {
    if (t > prev) gap = Math.max(gap, t - prev)
    prev = t
  }
  if (now > prev) gap = Math.max(gap, now - prev)

  const hours = Math.max(0, Math.round((current - start) / HOUR))
  return { covered: seen.size, hours, gap: Math.min(gap, Math.max(hours, 1) * HOUR) }
}
