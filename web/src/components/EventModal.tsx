import { useEffect, useState } from 'react'
import { Bookmark, Building2, CalendarPlus, Check, ExternalLink, MapPin, Share2, Sparkles, X } from 'lucide-react'
import {
  MODE_LABELS,
  SOURCE_LABELS,
  SOURCE_STYLE,
  downloadIcs,
  eventStatus,
  fmtInr,
  fmtTeam,
  fmtWhen,
  istDateTime,
  parseMs,
  safeUrl,
} from '../lib/format'
import type { EventItem } from '../types'

interface EventModalProps {
  ev: EventItem | null
  saved: boolean
  onClose: () => void
  onToggleSave: (id: string) => void
  onDownloadIcs?: (ev: EventItem) => void
  onCopyLink?: (ev: EventItem) => void
  onSelectTopic?: (topic: string) => void
}

export function EventModal({
  ev,
  saved,
  onClose,
  onToggleSave,
  onDownloadIcs,
  onCopyLink,
  onSelectTopic,
}: EventModalProps) {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    setCopied(false)
    if (!ev) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ev, onClose])

  if (!ev) return null

  const status = eventStatus(ev, Date.now())
  const url = safeUrl(ev.url)
  const dlMs = parseMs(ev.reg_deadline)
  const teamLabel = fmtTeam(ev)
  const whereText = ev.where || (ev.mode === 'online' ? 'Online' : 'Bengaluru')
  const sourceStyle = SOURCE_STYLE[ev.source] ?? SOURCE_STYLE.googlealerts
  const mapsUrl =
    ev.mode !== 'online' && whereText
      ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(whereText)}`
      : ''

  const rows: Array<{ label: string; value: string; link?: string }> = [
    { label: 'Schedule', value: fmtWhen(ev) },
    ...(dlMs !== null ? [{ label: 'Reg Closes', value: `${istDateTime.format(dlMs)} IST` }] : []),
    { label: 'Location', value: whereText, link: mapsUrl },
    ...(ev.prize_inr > 0 ? [{ label: 'Prize Pool', value: fmtInr(ev.prize_inr) }] : []),
    ...(ev.perks ? [{ label: 'Perks', value: ev.perks }] : []),
    ...(teamLabel ? [{ label: 'Team Size', value: teamLabel }] : []),
    ...(ev.rounds ? [{ label: 'Rounds', value: ev.rounds }] : []),
  ]

  const handleCopy = () => {
    if (!url) return
    navigator.clipboard?.writeText(url).catch(() => {})
    setCopied(true)
    onCopyLink?.(ev)
    window.setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="event-modal-title"
      onClick={e => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-white/10 dark:bg-[#111520]">
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
                status === 'ongoing'
                  ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                  : status === 'upcoming'
                    ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300'
                    : 'bg-slate-200 text-slate-600 dark:bg-white/[0.08] dark:text-slate-400'
              }`}
            >
              {status}
            </span>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-white/[0.06] dark:text-slate-300">
              {MODE_LABELS[ev.mode] || ev.mode}
            </span>
            <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ${sourceStyle.badge}`}>
              {SOURCE_LABELS[ev.source] || ev.source}
            </span>
            {ev.office && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800 dark:text-amber-300">
                <Building2 className="h-3 w-3" />
                Office Visit
              </span>
            )}
            {ev.ppi && (
              <span className="inline-flex items-center gap-1 rounded-full bg-violet-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-violet-800 dark:text-violet-300">
                <Sparkles className="h-3 w-3" />
                Internship / PPO
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-slate-200 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:border-white/10 dark:text-slate-400 dark:hover:bg-white/[0.08] dark:hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <h2 id="event-modal-title" className="mt-3 text-xl font-bold leading-snug text-slate-900 dark:text-slate-50">
          {ev.title}
        </h2>
        {ev.host && <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Hosted by {ev.host}</p>}
        {ev.summary && (
          <p className="mt-2.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300">{ev.summary}</p>
        )}

        <dl className="mt-4 grid grid-cols-[110px_1fr] gap-x-4 gap-y-2.5 rounded-xl border border-slate-200/80 bg-slate-50 p-4 text-sm dark:border-white/[0.06] dark:bg-white/[0.03]">
          {rows.map(row => (
            <div key={row.label} className="contents">
              <dt className="font-medium text-slate-500 dark:text-slate-400">{row.label}</dt>
              <dd className="text-slate-800 dark:text-slate-200">
                {row.link ? (
                  <a
                    href={row.link}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-teal-600 dark:hover:text-teal-300"
                  >
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-teal-500" />
                    <span>{row.value}</span>
                  </a>
                ) : (
                  row.value
                )}
              </dd>
            </div>
          ))}
        </dl>

        {ev.topics?.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-1.5">
            {ev.topics.map(t => (
              <button
                key={t}
                type="button"
                onClick={() => {
                  onSelectTopic?.(t)
                  onClose()
                }}
                className="cursor-pointer rounded-md border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 transition-colors hover:border-teal-500/40 hover:text-teal-700 dark:border-white/[0.08] dark:bg-white/[0.05] dark:text-slate-300 dark:hover:text-teal-200"
              >
                {t}
              </button>
            ))}
          </div>
        )}

        {ev.reasons?.length > 0 && (
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
            Radar signals: <span className="text-slate-700 dark:text-slate-300">{ev.reasons.join(' · ')}</span>
          </p>
        )}

        <div className="mt-6 flex flex-wrap items-center justify-end gap-2">
          {url && (
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
            >
              {copied ? <Check className="h-4 w-4 text-emerald-400" /> : <Share2 className="h-4 w-4" />}
              {copied ? 'Copied' : 'Share'}
            </button>
          )}

          <button
            type="button"
            onClick={() => onToggleSave(ev.id)}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-xl border px-3 py-2 text-sm font-medium transition-colors ${
              saved
                ? 'border-amber-400/50 bg-amber-500/15 text-amber-600 dark:text-amber-300'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]'
            }`}
          >
            <Bookmark className={`h-4 w-4 ${saved ? 'fill-current' : ''}`} />
            {saved ? 'Saved' : 'Save'}
          </button>

          <button
            type="button"
            onClick={() => {
              downloadIcs(ev)
              onDownloadIcs?.(ev)
            }}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
          >
            <CalendarPlus className="h-4 w-4" />
            .ics
          </button>

          {url && (
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-teal-500"
            >
              Register / Listing
              <ExternalLink className="h-4 w-4" />
            </a>
          )}
        </div>
      </div>
    </div>
  )
}
