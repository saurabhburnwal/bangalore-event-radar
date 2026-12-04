import { useState } from 'react'
import {
  Bookmark,
  Building2,
  Calendar,
  Check,
  Clock,
  ExternalLink,
  Flame,
  MapPin,
  Share2,
  Sparkles,
  Users,
} from 'lucide-react'
import {
  MODE_LABELS,
  SOURCE_LABELS,
  SOURCE_STYLE,
  eventStatus,
  fmtCountdown,
  fmtInr,
  fmtTeam,
  fmtWhen,
  isClosingSoon,
  istShortDate,
  parseMs,
  safeUrl,
} from '../lib/format'
import type { EventItem } from '../types'

interface EventCardProps {
  ev: EventItem
  nowMs: number
  closingHours: number
  saved: boolean
  compact?: boolean
  activeTopic?: string
  onToggleSave: (id: string) => void
  onOpen: (ev: EventItem) => void
  onSelectTopic?: (topic: string) => void
  onCopyLink?: (ev: EventItem) => void
}

export function EventCard({
  ev,
  nowMs,
  closingHours,
  saved,
  compact = false,
  activeTopic,
  onToggleSave,
  onOpen,
  onSelectTopic,
  onCopyLink,
}: EventCardProps) {
  const [copied, setCopied] = useState(false)
  const status = eventStatus(ev, nowMs)
  const url = safeUrl(ev.url)
  const teamLabel = fmtTeam(ev)
  const dlMs = parseMs(ev.reg_deadline)
  const whereText = ev.where || (ev.mode === 'online' ? 'Online' : 'Bengaluru')
  const sourceStyle = SOURCE_STYLE[ev.source] ?? SOURCE_STYLE.googlealerts
  const sourceLabel = (ev.sources || [ev.source]).map(s => SOURCE_LABELS[s] || s).join(' · ')
  const closingSoon = status !== 'past' && isClosingSoon(ev, nowMs, closingHours)
  const countdown =
    status === 'upcoming'
      ? fmtCountdown(ev.start, nowMs, 'Starts in')
      : closingSoon
        ? fmtCountdown(ev.reg_deadline, nowMs, 'Closes in')
        : ''

  const handleCopy = () => {
    if (!url) return
    navigator.clipboard?.writeText(url).catch(() => {})
    setCopied(true)
    onCopyLink?.(ev)
    window.setTimeout(() => setCopied(false), 1500)
  }

  if (compact) {
    return (
      <article
        className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-white px-4 py-3 transition-all dark:bg-[#111520] ${
          ev.office
            ? 'border-amber-500/35 border-l-4 border-l-amber-500 dark:border-amber-400/25 dark:border-l-amber-400'
            : 'border-slate-200/80 dark:border-white/[0.08]'
        } hover:border-teal-500/40 dark:hover:border-teal-400/35 dark:hover:bg-[#141927]`}
      >
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                status === 'ongoing'
                  ? 'bg-emerald-500/12 text-emerald-700 dark:text-emerald-300'
                  : status === 'upcoming'
                    ? 'bg-sky-500/12 text-sky-700 dark:text-sky-300'
                    : 'bg-slate-200/70 text-slate-600 dark:bg-white/[0.06] dark:text-slate-400'
              }`}
            >
              {status === 'ongoing' ? 'Ongoing' : status === 'upcoming' ? 'Upcoming' : 'Past'}
            </span>
            <span className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ring-1 ${sourceStyle.badge}`}>
              {SOURCE_LABELS[ev.source] || ev.source}
            </span>
            {ev.office && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-800 dark:text-amber-300">
                <Building2 className="h-2.5 w-2.5" />
                Office Visit
              </span>
            )}
            {countdown && (
              <span className="rounded-full bg-teal-500/12 px-2 py-0.5 text-[10px] font-semibold tabular-nums text-teal-700 dark:text-teal-300">
                {countdown}
              </span>
            )}
          </div>

          <h3 className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
            <button
              type="button"
              onClick={() => onOpen(ev)}
              className="cursor-pointer text-left hover:text-teal-600 dark:hover:text-teal-300"
            >
              {ev.title}
            </button>
          </h3>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
            <span className="tabular-nums">{fmtWhen(ev)}</span>
            <span>{whereText}</span>
            {ev.prize_inr > 0 && (
              <span className="font-semibold text-emerald-600 dark:text-emerald-300">{fmtInr(ev.prize_inr)}</span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onToggleSave(ev.id)}
            aria-label={saved ? 'Remove from Saved' : 'Save event'}
            className={`flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border transition-colors ${
              saved
                ? 'border-amber-400/50 bg-amber-500/15 text-amber-500 dark:text-amber-300'
                : 'border-slate-200 bg-slate-50 text-slate-400 hover:text-slate-700 dark:border-white/[0.08] dark:bg-white/[0.03] dark:hover:text-slate-200'
            }`}
          >
            <Bookmark className={`h-3.5 w-3.5 ${saved ? 'fill-current' : ''}`} />
          </button>
          {url && (
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Open listing"
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-500 transition-colors hover:border-teal-500/40 hover:text-teal-600 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-slate-400 dark:hover:text-teal-300"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      </article>
    )
  }

  return (
    <article
      className={`group relative flex flex-col gap-3 overflow-hidden rounded-2xl border bg-white p-4 transition-all duration-150 dark:bg-[#111520] ${
        ev.office
          ? 'border-amber-500/35 border-t-2 border-t-amber-500 dark:border-amber-400/25 dark:border-t-amber-400'
          : 'border-slate-200/80 dark:border-white/[0.08]'
      } hover:-translate-y-0.5 hover:border-teal-500/45 hover:shadow-lg hover:shadow-teal-950/10 dark:hover:border-teal-400/40 dark:hover:bg-[#141927] dark:hover:shadow-black/40`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
              status === 'ongoing'
                ? 'bg-emerald-500/12 text-emerald-700 ring-1 ring-emerald-500/25 dark:text-emerald-300'
                : status === 'upcoming'
                  ? 'bg-sky-500/12 text-sky-700 ring-1 ring-sky-500/25 dark:text-sky-300'
                  : 'bg-slate-200/70 text-slate-600 dark:bg-white/[0.06] dark:text-slate-400'
            }`}
          >
            {status === 'ongoing' && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />}
            {status === 'ongoing' ? 'Ongoing' : status === 'upcoming' ? 'Upcoming' : 'Past'}
          </span>

          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-white/[0.06] dark:text-slate-300">
            {MODE_LABELS[ev.mode] || ev.mode || 'Event'}
          </span>

          {countdown && (
            <span className="rounded-full bg-teal-500/12 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-teal-700 ring-1 ring-teal-500/25 dark:text-teal-300">
              {countdown}
            </span>
          )}

          {ev.office && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-semibold text-amber-800 ring-1 ring-amber-500/30 dark:text-amber-300">
              <Building2 className="h-3 w-3" />
              Office Visit
            </span>
          )}

          {ev.ppi && (
            <span className="inline-flex items-center gap-1 rounded-full bg-violet-500/15 px-2 py-0.5 text-[11px] font-semibold text-violet-800 ring-1 ring-violet-500/30 dark:text-violet-300">
              <Sparkles className="h-3 w-3" />
              Internship / PPO
            </span>
          )}

          {ev.filling && (
            <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 text-[11px] font-semibold text-rose-700 ring-1 ring-rose-500/30 dark:text-rose-300">
              <Flame className="h-3 w-3" />
              Filling Fast
            </span>
          )}

          {closingSoon && !countdown && (
            <span className="inline-flex items-center gap-1 rounded-full bg-orange-500/15 px-2 py-0.5 text-[11px] font-semibold text-orange-700 ring-1 ring-orange-500/30 dark:text-orange-300">
              <Clock className="h-3 w-3" />
              Closing Soon
            </span>
          )}

          {ev.sold_out && (
            <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-white/[0.08] dark:text-slate-400">
              Waitlist
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {url && (
            <button
              type="button"
              onClick={handleCopy}
              aria-label="Copy event link"
              title="Copy link"
              className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-400 opacity-75 transition-all hover:border-slate-300 hover:text-slate-700 group-hover:opacity-100 dark:border-white/[0.08] dark:bg-white/[0.03] dark:hover:border-white/20 dark:hover:text-slate-200"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Share2 className="h-3.5 w-3.5" />}
            </button>
          )}
          <button
            type="button"
            onClick={() => onToggleSave(ev.id)}
            aria-label={saved ? 'Remove from Saved' : 'Save event'}
            title={saved ? 'Remove from Saved' : 'Save event'}
            className={`flex h-7 w-7 cursor-pointer items-center justify-center rounded-lg border transition-colors ${
              saved
                ? 'border-amber-400/50 bg-amber-500/15 text-amber-500 dark:text-amber-300'
                : 'border-slate-200 bg-slate-50 text-slate-400 hover:border-slate-300 hover:text-slate-700 dark:border-white/[0.08] dark:bg-white/[0.03] dark:hover:border-white/20 dark:hover:text-slate-200'
            }`}
          >
            <Bookmark className={`h-3.5 w-3.5 ${saved ? 'fill-current' : ''}`} />
          </button>
        </div>
      </div>

      <h3 className="text-[15px] font-semibold leading-snug tracking-tight text-slate-900 dark:text-slate-100">
        <button
          type="button"
          onClick={() => onOpen(ev)}
          className="cursor-pointer text-left transition-colors hover:text-teal-600 dark:hover:text-teal-300"
        >
          {ev.title}
        </button>
      </h3>

      <div className="flex flex-col gap-1.5 text-xs text-slate-600 dark:text-slate-400">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 tabular-nums">
            <Calendar className="h-3.5 w-3.5 shrink-0 text-slate-400 dark:text-slate-500" />
            {fmtWhen(ev)}
          </span>
          {ev.prize_inr > 0 && (
            <span className="rounded-md bg-emerald-500/12 px-2 py-0.5 font-semibold tabular-nums text-emerald-700 dark:text-emerald-300">
              {fmtInr(ev.prize_inr)}
            </span>
          )}
        </div>

        <div className="flex items-start gap-1.5">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400 dark:text-slate-500" />
          <span className="line-clamp-1">
            {whereText}
            {ev.host ? ` · ${ev.host}` : ''}
          </span>
        </div>

        {(teamLabel || (dlMs !== null && status !== 'past')) && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500 dark:text-slate-400">
            {teamLabel && (
              <span className="inline-flex items-center gap-1">
                <Users className="h-3 w-3" />
                {teamLabel}
              </span>
            )}
            {dlMs !== null && status !== 'past' && (
              <span className="inline-flex items-center gap-1 tabular-nums">
                <Clock className="h-3 w-3" />
                Closes {istShortDate.format(dlMs)}
              </span>
            )}
          </div>
        )}
      </div>

      {ev.topics?.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {ev.topics.map(topic => {
            const isSelected = activeTopic === topic
            if (onSelectTopic) {
              return (
                <button
                  key={topic}
                  type="button"
                  onClick={() => onSelectTopic(topic)}
                  title={`Filter by ${topic}`}
                  className={`cursor-pointer rounded-md border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                    isSelected
                      ? 'border-teal-500/50 bg-teal-500/15 text-teal-700 dark:text-teal-200'
                      : 'border-slate-200/80 bg-slate-100/80 text-slate-700 hover:border-teal-500/40 hover:text-teal-700 dark:border-white/[0.07] dark:bg-white/[0.04] dark:text-slate-300 dark:hover:border-teal-400/35 dark:hover:text-teal-200'
                  }`}
                >
                  {topic}
                </button>
              )
            }
            return (
              <span
                key={topic}
                className="rounded-md border border-slate-200/80 bg-slate-100/80 px-2 py-0.5 text-[11px] font-medium text-slate-700 dark:border-white/[0.07] dark:bg-white/[0.04] dark:text-slate-300"
              >
                {topic}
              </span>
            )
          })}
        </div>
      )}

      <div className="mt-auto flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs dark:border-white/[0.06]">
        <span className={`inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[11px] font-semibold ring-1 ${sourceStyle.badge}`}>
          <span>{sourceLabel}</span>
        </span>
        {url && (
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-semibold text-teal-700 transition-colors hover:text-teal-600 dark:text-teal-300 dark:hover:text-teal-200"
          >
            Listing
            <ExternalLink className="h-3 w-3" />
          </a>
        )}
      </div>
    </article>
  )
}
