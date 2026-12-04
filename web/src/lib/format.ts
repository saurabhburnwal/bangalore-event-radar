import type { EventItem, EventStatus } from '../types'

export const SOURCE_LABELS: Record<string, string> = {
  luma: 'Luma',
  unstop: 'Unstop',
  devfolio: 'Devfolio',
  devpost: 'Devpost',
  hackerearth: 'HackerEarth',
  meetup: 'Meetup',
  gdg: 'GDG',
  hasgeek: 'Hasgeek',
  hackbriven: 'Hackbriven',
  fossunited: 'FOSS United',
  reliefweb: 'ReliefWeb',
  googlealerts: 'Google Alerts',
}

export const SOURCE_STYLE: Record<string, { badge: string; bar: string; short: string }> = {
  luma: {
    badge: 'bg-pink-500/12 text-pink-700 ring-pink-500/25 dark:text-pink-300',
    bar: 'bg-pink-500',
    short: 'LU',
  },
  unstop: {
    badge: 'bg-blue-500/12 text-blue-700 ring-blue-500/25 dark:text-blue-300',
    bar: 'bg-blue-500',
    short: 'UN',
  },
  devfolio: {
    badge: 'bg-indigo-500/12 text-indigo-700 ring-indigo-500/25 dark:text-indigo-300',
    bar: 'bg-indigo-500',
    short: 'DF',
  },
  devpost: {
    badge: 'bg-cyan-500/12 text-cyan-700 ring-cyan-500/25 dark:text-cyan-300',
    bar: 'bg-cyan-500',
    short: 'DP',
  },
  hackerearth: {
    badge: 'bg-violet-500/12 text-violet-700 ring-violet-500/25 dark:text-violet-300',
    bar: 'bg-violet-500',
    short: 'HE',
  },
  meetup: {
    badge: 'bg-rose-500/12 text-rose-700 ring-rose-500/25 dark:text-rose-300',
    bar: 'bg-rose-500',
    short: 'MU',
  },
  gdg: {
    badge: 'bg-sky-500/12 text-sky-700 ring-sky-500/25 dark:text-sky-300',
    bar: 'bg-sky-500',
    short: 'GD',
  },
  hasgeek: {
    badge: 'bg-orange-500/12 text-orange-700 ring-orange-500/25 dark:text-orange-300',
    bar: 'bg-orange-500',
    short: 'HG',
  },
  hackbriven: {
    badge: 'bg-amber-500/12 text-amber-700 ring-amber-500/25 dark:text-amber-300',
    bar: 'bg-amber-500',
    short: 'HB',
  },
  fossunited: {
    badge: 'bg-emerald-500/12 text-emerald-700 ring-emerald-500/25 dark:text-emerald-300',
    bar: 'bg-emerald-500',
    short: 'FU',
  },
  reliefweb: {
    badge: 'bg-teal-500/12 text-teal-700 ring-teal-500/25 dark:text-teal-300',
    bar: 'bg-teal-500',
    short: 'RW',
  },
  googlealerts: {
    badge: 'bg-slate-500/12 text-slate-700 ring-slate-500/25 dark:text-slate-300',
    bar: 'bg-slate-400',
    short: 'GA',
  },
}

export function fmtCountdown(iso: string | null | undefined, nowMs: number, prefix: string): string {
  if (!iso) return ''
  const target = Date.parse(iso)
  if (!Number.isFinite(target) || target <= nowMs) return ''
  const diffMin = Math.round((target - nowMs) / 60000)
  if (diffMin < 60) return `${prefix} ${diffMin}m`
  const diffHr = Math.round(diffMin / 60)
  if (diffHr < 48) return `${prefix} ${diffHr}h`
  const diffDays = Math.floor(diffHr / 24)
  if (diffDays <= 14) return `${prefix} ${diffDays}d`
  return ''
}

export const MODE_LABELS: Record<string, string> = {
  offline: 'In Person',
  hybrid: 'Hybrid',
  online: 'Online',
}

export const istDateTime = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
  timeZone: 'Asia/Kolkata',
})

export const istDayHeading = new Intl.DateTimeFormat('en-US', {
  weekday: 'long',
  month: 'long',
  day: 'numeric',
  year: 'numeric',
  timeZone: 'Asia/Kolkata',
})

export const istDayKey = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  timeZone: 'Asia/Kolkata',
})

export const istShortDate = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'Asia/Kolkata',
})

export function safeUrl(url: string | null | undefined): string {
  if (typeof url !== 'string' || !url) return ''
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'https:' ? parsed.href : ''
  } catch {
    return ''
  }
}

export function parseMs(iso: string | null | undefined): number | null {
  if (!iso) return null
  const ms = Date.parse(iso)
  return Number.isFinite(ms) ? ms : null
}

export function eventStatus(ev: EventItem, nowMs: number): EventStatus {
  if (ev.archived) return 'past'
  const start = parseMs(ev.start)
  const end = parseMs(ev.end)
  const deadline = parseMs(ev.reg_deadline)
  const endOrStart = end ?? start
  if (endOrStart !== null && endOrStart < nowMs) return 'past'
  if (start !== null && start <= nowMs && (end === null || end >= nowMs)) return 'ongoing'
  if (start === null && deadline !== null && deadline < nowMs) return 'past'
  return 'upcoming'
}

export function isClosingSoon(ev: EventItem, nowMs: number, windowHours = 72): boolean {
  const dl = parseMs(ev.reg_deadline)
  const windowMs = windowHours * 3600000
  return dl !== null && dl > nowMs && dl <= nowMs + windowMs
}

export function fmtInr(n: number): string {
  const num = Math.round(Number(n) || 0)
  if (!num) return ''
  const s = String(num)
  if (s.length <= 3) return `₹${s}`
  const head = s.slice(0, -3).replace(/(\d)(?=(\d\d)+$)/g, '$1,')
  return `₹${head},${s.slice(-3)}`
}

export function fmtCompactInr(n: number): string {
  const num = Number(n) || 0
  if (num >= 10000000) return `₹${(num / 10000000).toFixed(1)}Cr`
  if (num >= 100000) return `₹${(num / 100000).toFixed(1)}L`
  if (num >= 1000) return `₹${Math.round(num / 1000)}K`
  return fmtInr(num)
}

export function fmtTeam(ev: EventItem): string {
  if (!ev.team_min && !ev.team_max) return ''
  if (ev.team_max === 1) return 'Solo only'
  if (!ev.team_max) return (ev.team_min ?? 0) > 1 ? `Team ${ev.team_min}+` : 'Solo allowed'
  if (ev.team_min === ev.team_max) return `Team of ${ev.team_min}`
  return `Team ${ev.team_min}–${ev.team_max}`
}

export function fmtWhen(ev: EventItem): string {
  const s = parseMs(ev.start)
  const e = parseMs(ev.end)
  const dl = parseMs(ev.reg_deadline)
  if (s !== null && e !== null && istDayKey.format(s) !== istDayKey.format(e)) {
    return `${istShortDate.format(s)} – ${istShortDate.format(e)}`
  }
  if (s !== null) return `${istDateTime.format(s)} IST`
  if (dl !== null) return `Apply by ${istDateTime.format(dl)} IST`
  if (e !== null) return `Ends ${istShortDate.format(e)}`
  return 'Date TBA'
}

export function downloadCsv(rows: EventItem[]): void {
  const headers = ['Title', 'Source', 'Type', 'Format', 'Start (IST)', 'Deadline (IST)', 'Prize INR', 'Team Size', 'Location', 'Host', 'Topics', 'URL']
  const esc = (val: unknown) => `"${String(val ?? '').replaceAll('"', '""')}"`
  const lines = [headers.map(esc).join(',')]
  for (const ev of rows) {
    lines.push([
      ev.title,
      SOURCE_LABELS[ev.source] || ev.source,
      ev.kind,
      MODE_LABELS[ev.mode] || ev.mode,
      fmtWhen(ev),
      ev.reg_deadline ? istDateTime.format(Date.parse(ev.reg_deadline)) : '',
      ev.prize_inr || '',
      fmtTeam(ev),
      ev.where || '',
      ev.host || '',
      (ev.topics || []).join('; '),
      safeUrl(ev.url),
    ].map(esc).join(','))
  }
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `bangalore-events-${istDayKey.format(Date.now())}.csv`
  a.click()
  URL.revokeObjectURL(a.href)
}

export function downloadIcs(ev: EventItem): void {
  const start = parseMs(ev.start || ev.reg_deadline) || Date.now()
  const end = parseMs(ev.end) || start + 2 * 3600000
  const fmt = (ms: number) => new Date(ms).toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z')
  const esc = (s: string) => String(s || '').replace(/([,;\\])/g, '\\$1').replace(/\n/g, '\\n')
  const ics = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Bangalore Event Radar//EN',
    'BEGIN:VEVENT',
    `UID:${esc(ev.id)}@bangalore-event-radar`,
    `DTSTAMP:${fmt(Date.now())}`,
    `DTSTART:${fmt(start)}`,
    `DTEND:${fmt(end)}`,
    `SUMMARY:${esc(ev.title)}`,
    `LOCATION:${esc(ev.where || (ev.mode === 'online' ? 'Online' : 'Bengaluru'))}`,
    `URL:${safeUrl(ev.url)}`,
    'END:VEVENT',
    'END:VCALENDAR',
  ].join('\r\n')
  const blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${ev.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 40)}.ics`
  a.click()
  URL.revokeObjectURL(a.href)
}
