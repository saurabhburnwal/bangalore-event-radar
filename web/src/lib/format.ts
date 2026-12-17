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
  devevents: 'dev.events',
  mlh: 'MLH',
  reskilll: 'Reskilll',
  hack2skill: 'Hack2skill',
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

export const FOOD_DRINK_LABELS = { food: 'Food', drinks: 'Drinks', both: 'Food / Drinks' } as const

/** "Food", "Drinks" or "Food / Drinks"; empty when the listing says neither. */
export function foodDrinkLabel(ev: { food_drink?: string }): string {
  return FOOD_DRINK_LABELS[ev.food_drink as keyof typeof FOOD_DRINK_LABELS] ?? ''
}

export function feeLabel(ev: { fee?: string }): string {
  if (!ev.fee) return ''
  return ev.fee === 'paid' ? 'Paid entry' : `Fee ${ev.fee}`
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

export type EventType = 'hackathon' | 'meetup' | 'office' | 'volunteer'

export const TYPE_LABELS: Record<EventType, string> = {
  hackathon: 'Hackathon',
  meetup: 'Meetup',
  office: 'Office visit',
  volunteer: 'Paid gig',
}

/** Primary type of an event. Office visits and volunteering outrank hackathon; everything else is a meetup. */
export function eventType(ev: EventItem): EventType {
  if (ev.office) return 'office'
  if (ev.kind === 'volunteer') return 'volunteer'
  if (ev.kind === 'hackathon') return 'hackathon'
  return 'meetup'
}

/** A colour per source, so the site name can be told apart at a glance. */
const SOURCE_COLORS: Record<string, string> = {
  luma: 'text-pink-700 dark:text-pink-300',
  unstop: 'text-blue-700 dark:text-blue-300',
  devfolio: 'text-indigo-700 dark:text-indigo-300',
  devpost: 'text-cyan-700 dark:text-cyan-300',
  hackerearth: 'text-violet-700 dark:text-violet-300',
  meetup: 'text-rose-700 dark:text-rose-300',
  gdg: 'text-sky-700 dark:text-sky-300',
  hasgeek: 'text-orange-700 dark:text-orange-300',
  hackbriven: 'text-amber-700 dark:text-amber-300',
  fossunited: 'text-emerald-700 dark:text-emerald-300',
  reliefweb: 'text-teal-700 dark:text-teal-300',
  devevents: 'text-fuchsia-700 dark:text-fuchsia-300',
  mlh: 'text-red-700 dark:text-red-300',
  reskilll: 'text-lime-700 dark:text-lime-300',
  hack2skill: 'text-purple-700 dark:text-purple-300',
}

export function sourceColor(ev: EventItem): string {
  return SOURCE_COLORS[ev.sources?.[0] || ev.source] || ''
}

/** "Luma" for one source, "Luma +1" when the event is listed on several. */
export function sourceText(ev: EventItem): string {
  const list = ev.sources?.length ? ev.sources : [ev.source]
  const first = SOURCE_LABELS[list[0]] || list[0] || ''
  return list.length > 1 ? `${first} +${list.length - 1}` : first
}

export function whereText(ev: EventItem): string {
  return ev.where || (ev.mode === 'online' ? 'Online' : 'Bengaluru')
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function istYmd(ms: number): { y: number; m: number; d: number } {
  const [y, m, d] = istDayKey.format(ms).split('-').map(Number)
  return { y, m, d }
}

/** Compact date for cards and tables: "Dec 19 – 20, 2026". */
export function fmtDateShort(ev: EventItem): string {
  const s = parseMs(ev.start)
  const e = parseMs(ev.end)
  if (s !== null) {
    const a = istYmd(s)
    const b = e !== null ? istYmd(e) : a
    const same = a.y === b.y && a.m === b.m && a.d === b.d
    if (same) return `${MONTHS[a.m - 1]} ${a.d}, ${a.y}`
    if (a.y === b.y && a.m === b.m) return `${MONTHS[a.m - 1]} ${a.d} – ${b.d}, ${a.y}`
    if (a.y === b.y) return `${MONTHS[a.m - 1]} ${a.d} – ${MONTHS[b.m - 1]} ${b.d}, ${a.y}`
    return `${MONTHS[a.m - 1]} ${a.d}, ${a.y} – ${MONTHS[b.m - 1]} ${b.d}, ${b.y}`
  }
  if (e !== null) {
    const b = istYmd(e)
    return `Ends ${MONTHS[b.m - 1]} ${b.d}, ${b.y}`
  }
  const dl = parseMs(ev.reg_deadline)
  if (dl !== null) {
    const b = istYmd(dl)
    return `Apply by ${MONTHS[b.m - 1]} ${b.d}, ${b.y}`
  }
  return 'Date TBA'
}

export function fmtDayMonth(ms: number): string {
  const a = istYmd(ms)
  return `${MONTHS[a.m - 1]} ${a.d}`
}

export function fmtDayMonthYear(ms: number): string {
  const a = istYmd(ms)
  return `${MONTHS[a.m - 1]} ${a.d}, ${a.y}`
}

const istClock = new Intl.DateTimeFormat('en-IN', {
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
  timeZone: 'Asia/Kolkata',
})

function dayDiff(targetMs: number, nowMs: number): number {
  const t = istYmd(targetMs)
  const n = istYmd(nowMs)
  return Math.round((Date.UTC(t.y, t.m - 1, t.d) - Date.UTC(n.y, n.m - 1, n.d)) / 86400000)
}

export interface DeadlineInfo {
  text: string
  /** True when the text should use the urgency colour. */
  urgent: boolean
}

/**
 * Footer line for a card or row. Built only from real fields: registration deadline,
 * filling/sold-out flags, and the start date. Returns empty text when nothing is known.
 */
export function deadlineInfo(ev: EventItem, nowMs: number, closingHours: number): DeadlineInfo {
  const status = eventStatus(ev, nowMs)
  if (status === 'past') {
    const end = parseMs(ev.end || ev.start)
    // Undated listings count as past once their deadline passes, even if an end date is still ahead.
    if (end === null || end >= nowMs) return { text: 'Registration closed', urgent: false }
    return { text: `Ended ${fmtDayMonthYear(end)}`, urgent: false }
  }
  const dl = parseMs(ev.reg_deadline)
  if (dl !== null && dl > nowMs) {
    const flag = ev.filling ? 'Filling fast · ' : ev.sold_out ? 'Waitlist · ' : ''
    if (isClosingSoon(ev, nowMs, closingHours)) {
      const days = dayDiff(dl, nowMs)
      const clock = istClock.format(dl).toUpperCase()
      if (days <= 0) return { text: `${flag}Closes today, ${clock}`, urgent: true }
      if (days === 1) return { text: `${flag}Closes tomorrow, ${clock}`, urgent: true }
      return { text: `${flag}Closes in ${days} days (${fmtDayMonth(dl)})`, urgent: true }
    }
    return { text: `${flag}Closes ${fmtDayMonthYear(dl)}`, urgent: !!ev.filling }
  }
  if (dl !== null) return { text: 'Registration closed', urgent: false }
  if (ev.filling) return { text: 'Filling fast', urgent: true }
  if (ev.sold_out) return { text: 'Waitlist only', urgent: false }
  if (status === 'ongoing') return { text: 'Happening now', urgent: false }
  const starts = fmtCountdown(ev.start, nowMs, 'Starts in')
  return { text: starts, urgent: false }
}

function modeRank(ev: EventItem): number {
  if (ev.office) return 0
  return ev.mode === 'online' ? 2 : 1
}

// Internship and PPO offers are sometimes written only in the perks text.
const OFFER_PERK = /\bintern(s|ships?)?\b|\bpp[oi]s?\b|pre[- ]placement|\bjob offer/i

/**
 * The priority list: internship/PPO, then prize pool, then food. Each one outranks
 * everything below it put together. A fee or drinks alone count for nothing.
 */
function rewardRank(ev: EventItem): number {
  const offer = ev.ppi || OFFER_PERK.test(ev.perks || '')
  const food = ev.food_drink === 'food' || ev.food_drink === 'both'
  return (offer ? 4 : 0) + (ev.prize_inr > 0 ? 2 : 0) + (food ? 1 : 0)
}

/** Order within a group: the priority list, then office visits, in-person, online. */
export function compareDiscover(a: EventItem, b: EventItem): number {
  return rewardRank(b) - rewardRank(a)
    || modeRank(a) - modeRank(b)
    || (b.prize_inr || 0) - (a.prize_inr || 0)
    || (b.score || 0) - (a.score || 0)
}

export interface DiscoverGroup {
  key: string
  label: string
  items: EventItem[]
}

export function groupDiscoverByDay(items: EventItem[], past = false): DiscoverGroup[] {
  const groups = new Map<string, DiscoverGroup>()
  for (const ev of items) {
    const ms = parseMs(ev.start || ev.reg_deadline || ev.end)
    const key = ms !== null ? istDayKey.format(ms) : 'tba'
    const label = ms !== null ? istDayHeading.format(ms) : 'Date TBA'
    if (!groups.has(key)) groups.set(key, { key, label, items: [] })
    groups.get(key)!.items.push(ev)
  }
  for (const group of groups.values()) {
    group.items.sort(compareDiscover)
  }
  return [...groups.values()].sort((a, b) => {
    if (a.key === 'tba') return 1
    if (b.key === 'tba') return -1
    return past ? b.key.localeCompare(a.key) : a.key.localeCompare(b.key)
  })
}
