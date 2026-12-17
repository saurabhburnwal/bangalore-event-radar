import { useEffect, useRef, useState } from 'react'
import { Bookmark, CalendarPlus, Check, Copy, ExternalLink, MapPin, X } from 'lucide-react'
import {
  MODE_LABELS,
  TYPE_LABELS,
  deadlineInfo,
  downloadIcs,
  eventStatus,
  eventType,
  fmtInr,
  fmtTeam,
  fmtWhen,
  foodDrinkLabel,
  istDateTime,
  parseMs,
  safeUrl,
  sourceText,
  whereText,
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
  const closeButton = useRef<HTMLButtonElement>(null)
  const copyTimer = useRef<number | undefined>(undefined)

  useEffect(() => {
    if (!ev) return
    const previous = document.activeElement
    closeButton.current?.focus()
    setCopied(false)
    return () => {
      window.clearTimeout(copyTimer.current)
      if (previous instanceof HTMLElement) previous.focus({ preventScroll: true })
    }
  }, [ev])

  useEffect(() => {
    if (!ev) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ev, onClose])

  if (!ev) return null

  const nowMs = Date.now()
  const type = eventType(ev)
  const action = type === 'office' || type === 'volunteer' ? 'Apply' : 'Register'
  const url = safeUrl(ev.url)
  const deadline = deadlineInfo(ev, nowMs, 72)
  const dlMs = parseMs(ev.reg_deadline)
  const team = fmtTeam(ev)
  const location = whereText(ev)
  const mapsUrl = ev.mode !== 'online' && location
    ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(location)}`
    : ''

  const handleCopy = () => {
    if (!url) return
    navigator.clipboard?.writeText(url).catch(() => {})
    setCopied(true)
    onCopyLink?.(ev)
    window.clearTimeout(copyTimer.current)
    copyTimer.current = window.setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-scrim p-4 backdrop-blur-sm"
      onClick={e => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="event-modal-title"
        className="panel animate-panel-in max-h-[calc(100dvh-2rem)] w-full max-w-2xl overflow-y-auto overscroll-contain p-5 [overflow-wrap:anywhere] sm:p-6"
        onKeyDown={e => {
          if (e.key !== 'Tab') return
          const controls = e.currentTarget.querySelectorAll<HTMLElement>('button, a[href]')
          const first = controls[0]
          const last = controls[controls.length - 1]
          if (e.target === (e.shiftKey ? first : last)) {
            e.preventDefault()
            const next = e.shiftKey ? last : first
            next.focus()
          }
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="eyebrow">{TYPE_LABELS[type]} · {sourceText(ev)}</p>
            <h2 id="event-modal-title" className="mt-2 text-2xl font-semibold leading-tight tracking-tight">
              {ev.title}
            </h2>
            {ev.host && <p className="mt-1 text-sm text-muted">Hosted by {ev.host}</p>}
          </div>
          <button
            ref={closeButton}
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="ctl h-8 w-8 shrink-0 justify-center px-0 text-muted hover:text-ink"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>

        {ev.summary && <p className="mt-4 text-sm leading-relaxed text-muted">{ev.summary}</p>}

        <dl className="my-5 grid grid-cols-2 gap-x-4 gap-y-4 border-y border-line py-4 text-sm [&_dt]:mb-1 [&_dt]:text-xs [&_dt]:text-muted">
          <div>
            <dt>Schedule</dt>
            <dd>{fmtWhen(ev)}</dd>
          </div>
          {deadline.text && (
            <div>
              <dt>Registration deadline</dt>
              <dd className={deadline.urgent ? 'font-semibold text-urgent' : ''}>{deadline.text}</dd>
              {dlMs !== null && <dd className="text-xs text-muted">{istDateTime.format(dlMs)} IST</dd>}
            </div>
          )}
          <div>
            <dt>Location</dt>
            <dd>
              {location}
              {mapsUrl && (
                <a
                  href={mapsUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="ml-2 inline-flex items-center gap-1 align-middle text-accent hover:underline"
                >
                  <MapPin className="h-3.5 w-3.5" aria-hidden />
                  Maps
                </a>
              )}
            </dd>
          </div>
          <div>
            <dt>Format</dt>
            <dd>{MODE_LABELS[ev.mode] || ev.mode || '—'}</dd>
          </div>
          {ev.fee && (
            <div>
              <dt>Registration fee</dt>
              <dd>{ev.fee === 'paid' ? 'Paid entry' : ev.fee}</dd>
            </div>
          )}
          {team && (
            <div>
              <dt>Team size</dt>
              <dd>{team}</dd>
            </div>
          )}
          {ev.prize_inr > 0 && (
            <div>
              <dt>Prize pool</dt>
              <dd>{fmtInr(ev.prize_inr)}</dd>
            </div>
          )}
          {foodDrinkLabel(ev) && (
            <div>
              <dt>Provided</dt>
              <dd>{foodDrinkLabel(ev)}</dd>
            </div>
          )}
          <div>
            <dt>Status</dt>
            <dd className="capitalize">{eventStatus(ev, nowMs)}</dd>
          </div>
          {ev.ppi && (
            <div>
              <dt>Opportunity</dt>
              <dd>Internship / PPO</dd>
            </div>
          )}
        </dl>

        <div className="space-y-3 text-sm leading-relaxed text-muted">
          {ev.perks && <p><span className="font-medium text-ink">Perks</span> · {ev.perks}</p>}
          {ev.rounds && <p><span className="font-medium text-ink">Rounds</span> · {ev.rounds}</p>}
          {ev.topics?.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {ev.topics.map(topic => (
                <button
                  key={topic}
                  type="button"
                  onClick={() => {
                    onSelectTopic?.(topic)
                    onClose()
                  }}
                  className="chip h-auto min-h-8 border-line whitespace-normal hover:bg-ink/5"
                >
                  {topic}
                </button>
              ))}
            </div>
          )}
          {ev.reasons?.length > 0 && <p className="text-xs">Radar signals · {ev.reasons.join(' · ')}</p>}
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-2">
          {url && (
            <a href={url} target="_blank" rel="noopener noreferrer" className="ctl ctl-primary">
              {action}
              <ExternalLink className="h-4 w-4" aria-hidden />
            </a>
          )}
          <button
            type="button"
            aria-pressed={saved}
            onClick={() => onToggleSave(ev.id)}
            className={`ctl ${saved ? 'text-accent' : ''}`}
          >
            <Bookmark className={`h-4 w-4 ${saved ? 'fill-current' : ''}`} aria-hidden />
            {saved ? 'Saved' : 'Save'}
          </button>
          {url && (
            <button type="button" onClick={handleCopy} className="ctl">
              {copied ? <Check className="h-4 w-4 text-accent" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />}
              {copied ? 'Copied' : 'Copy link'}
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              downloadIcs(ev)
              onDownloadIcs?.(ev)
            }}
            className="ctl"
          >
            <CalendarPlus className="h-4 w-4" aria-hidden />
            .ics
          </button>
        </div>
      </div>
    </div>
  )
}
