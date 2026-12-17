import { ArrowRight, Bookmark, Calendar, Coffee, MapPin, Trophy, Users, Utensils, Zap } from 'lucide-react'
import type { MouseEvent } from 'react'
import {
  TYPE_LABELS,
  deadlineInfo,
  eventType,
  feeLabel,
  fmtDateShort,
  fmtInr,
  fmtTeam,
  foodDrinkLabel,
  safeUrl,
  sourceColor,
  sourceText,
  whereText,
} from '../lib/format'
import type { EventItem } from '../types'

interface EventCardProps {
  ev: EventItem
  nowMs: number
  closingHours: number
  saved: boolean
  /** One-row list layout instead of the card. */
  compact?: boolean
  onToggleSave: (id: string) => void
  onOpen: (ev: EventItem) => void
}

function describe(ev: EventItem): string {
  if (ev.summary) return ev.summary
  const host = ev.host || ev.org
  return host ? `Hosted by ${host}` : ''
}

function location(ev: EventItem): string {
  const where = whereText(ev)
  if (ev.mode === 'hybrid') return `${where} (Hybrid)`
  if (ev.mode === 'online' && !/online/i.test(where)) return `${where} (Online)`
  return where
}

const TAG_COLORS: Record<string, string> = {
  prize: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
  food: 'bg-orange-500/15 text-orange-700 dark:text-orange-300',
  ppi: 'bg-violet-500/15 text-violet-700 dark:text-violet-300',
  perks: 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
}

function perkTag(perks: string): string {
  const first = perks.split(/\s\/\s|\n/)[0].trim()
  return first.length > 34 ? `${first.slice(0, 33).trimEnd()}…` : first
}

export function EventCard({ ev, nowMs, closingHours, saved, compact = false, onToggleSave, onOpen }: EventCardProps) {
  const type = eventType(ev)
  const url = safeUrl(ev.url)
  const team = fmtTeam(ev)
  const deadline = deadlineInfo(ev, nowMs, closingHours)
  const desc = describe(ev)
  const action = type === 'hackathon' || type === 'meetup' ? 'Register' : 'Apply'
  const typeColor = type === 'office' ? 'text-amber-700 dark:text-amber-300' : ''
  const fee = feeLabel(ev)
  const feeTag = fee && <span className="tag bg-amber-500/15 text-amber-800 dark:text-amber-300">{fee}</span>

  const tags: Array<{ key: string; icon: typeof Trophy; text: string }> = []
  if (ev.prize_inr > 0) tags.push({ key: 'prize', icon: Trophy, text: `${fmtInr(ev.prize_inr)} prize pool` })
  const foodDrink = foodDrinkLabel(ev)
  if (foodDrink) tags.push({ key: 'food', icon: ev.food_drink === 'drinks' ? Coffee : Utensils, text: foodDrink })
  if (ev.ppi) tags.push({ key: 'ppi', icon: Zap, text: 'Internship / PPO' })
  if (tags.length < 3 && ev.perks) tags.push({ key: 'perks', icon: Zap, text: perkTag(ev.perks) })

  const stop = (e: MouseEvent) => e.stopPropagation()
  const open = (e: MouseEvent) => {
    e.stopPropagation()
    onOpen(ev)
  }

  const bookmark = (
    <button
      type="button"
      onClick={e => {
        stop(e)
        onToggleSave(ev.id)
      }}
      aria-label={saved ? `Remove ${ev.title} from Saved` : `Save ${ev.title}`}
      aria-pressed={saved}
      title={saved ? 'Remove from Saved' : 'Save event'}
      className={`-m-1 shrink-0 rounded-md p-1 transition-colors ${
        saved ? 'text-accent' : 'text-muted hover:text-ink'
      }`}
    >
      <Bookmark className={`h-[18px] w-[18px] ${saved ? 'fill-current' : ''}`} />
    </button>
  )

  const register = url ? (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      onClick={stop}
      aria-label={`${action} for ${ev.title} (opens in a new tab)`}
      className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold text-ink transition-colors hover:text-accent"
    >
      {action}
      <ArrowRight className="h-4 w-4" aria-hidden />
    </a>
  ) : null

  const deadlineText = deadline.text ? (
    <span
      className={`text-sm ${
        deadline.urgent
          ? 'font-semibold text-urgent'
          : deadline.text === 'Happening now'
            ? 'font-medium text-emerald-700 dark:text-emerald-300'
            : 'text-muted'
      }`}
    >
      {deadline.text}
    </span>
  ) : (
    <span />
  )

  if (compact) {
    return (
      <article
        onClick={() => onOpen(ev)}
        className="event-card flex cursor-pointer flex-wrap items-center gap-x-5 gap-y-2 px-4 py-3"
      >
        <div className="min-w-0 flex-1 basis-64">
          <p className="eyebrow truncate">
            <span className={typeColor}>{TYPE_LABELS[type]}</span> · <span className={sourceColor(ev)}>{sourceText(ev)}</span>
          </p>
          <h3 className="truncate text-[15px] font-semibold leading-snug">
            <button type="button" onClick={open} title={ev.title} className="block max-w-full truncate text-left">
              {ev.title}
            </button>
          </h3>
        </div>
        <span className="inline-flex items-center gap-1.5 text-sm text-muted">
          <Calendar className="h-4 w-4 shrink-0" aria-hidden />
          {fmtDateShort(ev)}
        </span>
        <span className="inline-flex max-w-[16rem] items-center gap-1.5 text-sm text-muted">
          <MapPin className="h-4 w-4 shrink-0" aria-hidden />
          <span className="truncate" title={location(ev)}>
            {location(ev)}
          </span>
        </span>
        {feeTag}
        <span className="min-w-[9rem]">{deadlineText}</span>
        <div className="ml-auto flex items-center gap-4">
          {register}
          {bookmark}
        </div>
      </article>
    )
  }

  return (
    <article onClick={() => onOpen(ev)} className="event-card flex cursor-pointer flex-col p-5">
      <div className="flex items-start justify-between gap-3">
        <p className="eyebrow min-w-0 truncate">
          <span className={typeColor}>{TYPE_LABELS[type]}</span> · <span className={sourceColor(ev)}>{sourceText(ev)}</span>
        </p>
        {bookmark}
      </div>

      <h3 className="mt-2 text-[17px] font-semibold leading-snug tracking-tight">
        <button type="button" onClick={open} title={ev.title} className="line-clamp-2 text-left">
          {ev.title}
        </button>
      </h3>

      {desc && (
        <p className="mt-1 line-clamp-1 text-sm text-muted" title={desc}>
          {desc}
        </p>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm">
        <span className="inline-flex items-center gap-1.5">
          <Calendar className="h-4 w-4 shrink-0 text-muted" aria-hidden />
          {fmtDateShort(ev)}
        </span>
        <span className="inline-flex min-w-0 max-w-full items-center gap-1.5">
          <MapPin className="h-4 w-4 shrink-0 text-muted" aria-hidden />
          <span className="truncate" title={location(ev)}>
            {location(ev)}
          </span>
        </span>
        {team && (
          <span className="inline-flex items-center gap-1.5">
            <Users className="h-4 w-4 shrink-0 text-muted" aria-hidden />
            {team}
          </span>
        )}
      </div>

      {(fee || tags.length > 0) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {feeTag}
          {tags.slice(0, 3).map(({ key, icon: Icon, text }) => (
            <span key={key} title={key === 'perks' ? ev.perks : text} className={`tag max-w-full ${TAG_COLORS[key] ?? ''}`}>
              <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden />
              <span className="truncate">{text}</span>
            </span>
          ))}
        </div>
      )}

      <div className="mt-auto pt-4">
        <div className="flex min-h-[2.25rem] items-center justify-between gap-3 border-t border-line pt-3">
          {deadlineText}
          {register}
        </div>
      </div>
    </article>
  )
}
