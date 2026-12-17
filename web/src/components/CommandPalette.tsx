import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Bookmark, CalendarDays, Compass, Database, Moon, Radio, Search, Sun, X } from 'lucide-react'
import { MODE_LABELS, TYPE_LABELS, eventType, fmtWhen, sourceText } from '../lib/format'
import type { EventItem, ViewTab } from '../types'

interface CommandPaletteProps {
  open: boolean
  onClose: () => void
  events: EventItem[]
  'dark': boolean
  onToggleTheme: () => void
  onSelectView: (view: ViewTab) => void
  onSelectEvent: (ev: EventItem) => void
}

export function CommandPalette({
  open,
  onClose,
  events,
  dark,
  onToggleTheme,
  onSelectView,
  onSelectEvent,
}: CommandPaletteProps) {
  const [query, setQuery] = useState('')
  const [cursor, setCursor] = useState(0)

  const input = useRef<HTMLInputElement>(null)
  const activeItem = useRef<HTMLButtonElement>(null)

  useLayoutEffect(() => {
    if (!open) return
    const previous = document.activeElement
    setQuery('')
    setCursor(0)
    input.current?.focus()
    return () => {
      if (previous instanceof HTMLElement) previous.focus({ preventScroll: true })
    }
  }, [open])

  const actions = useMemo(
    () => [
      { id: 'view:discover', label: 'Go to Discover', icon: Compass, run: () => onSelectView('discover') },
      { id: 'view:database', label: 'Go to Database', icon: Database, run: () => onSelectView('database') },
      { id: 'view:saved', label: 'Go to Saved events', icon: Bookmark, run: () => onSelectView('saved') },
      { id: 'view:status', label: 'Go to Feed status', icon: Radio, run: () => onSelectView('status') },
      {
        id: 'theme',
        label: dark ? 'Switch to Paperback (light) theme' : 'Switch to Dark Noir theme',
        icon: dark ? Sun : Moon,
        run: onToggleTheme,
      },
    ],
    [dark, onSelectView, onToggleTheme],
  )

  const matchedActions = useMemo(() => {
    const q = query.trim().toLowerCase()
    return q ? actions.filter(a => a.label.toLowerCase().includes(q)) : actions
  }, [actions, query])

  const matchedEvents = useMemo(() => {
    const q = query.trim().toLowerCase()
    const pool = q
      ? events.filter(ev =>
          [ev.title, ev.host, ev.where, ev.source, ...(ev.topics || [])].join(' ').toLowerCase().includes(q),
        )
      : events.filter(ev => !ev.archived)
    return pool.slice(0, 8)
  }, [events, query])

  const totalItems = matchedActions.length + matchedEvents.length

  useEffect(() => {
    if (open) activeItem.current?.scrollIntoView({ block: 'nearest' })
  }, [open, cursor, query])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
      } else if (e.key === 'ArrowDown') {
        e.preventDefault()
        setCursor(c => (totalItems ? (c + 1) % totalItems : 0))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        setCursor(c => (totalItems ? (c - 1 + totalItems) % totalItems : 0))
      } else if (e.key === 'Enter' && totalItems > 0) {
        e.preventDefault()
        if (cursor < matchedActions.length) {
          matchedActions[cursor].run()
          onClose()
        } else {
          const ev = matchedEvents[cursor - matchedActions.length]
          if (ev) {
            onSelectEvent(ev)
            onClose()
          }
        }
      }
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [open, cursor, totalItems, matchedActions, matchedEvents, onClose, onSelectEvent])

  if (!open) return null

  const rowClass = 'flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-ink/5 aria-[current=true]:bg-ink/10 aria-[current=true]:[&>svg]:text-accent'
  const iconClass = 'h-4 w-4 shrink-0 text-muted'

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-scrim px-4 pt-[12dvh] backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Quick command palette"
      onClick={e => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="panel animate-panel-in flex max-h-[84dvh] w-full max-w-xl flex-col overflow-hidden">
        <div className="flex items-center gap-2 border-b border-line p-3">
          <div className="relative min-w-0 flex-1">
            <Search className="absolute inset-y-0 left-3 my-auto h-4 w-4 text-muted" aria-hidden />
            <input
              ref={input}
              type="text"
              value={query}
              onChange={e => {
                setQuery(e.target.value)
                setCursor(0)
              }}
              aria-label="Search events and commands"
              placeholder="Search events, topics, hosts, or jump to a view…"
              className="field"
            />
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close palette"
            className="rounded-lg p-2 text-muted hover:bg-ink/5 hover:text-ink"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>

        <div className="max-h-[60dvh] overflow-y-auto overscroll-contain p-2">
          {matchedActions.length > 0 && (
            <div className="mb-2">
              <div className="eyebrow px-3 py-1">Navigation &amp; preferences</div>
              {matchedActions.map((act, idx) => {
                const Icon = act.icon
                const active = cursor === idx
                return (
                  <button
                    key={act.id}
                    ref={active ? activeItem : null}
                    type="button"
                    aria-current={active || undefined}
                    onMouseEnter={() => setCursor(idx)}
                    onClick={() => {
                      act.run()
                      onClose()
                    }}
                    className={rowClass}
                  >
                    <Icon className={iconClass} aria-hidden />
                    {act.label}
                  </button>
                )
              })}
            </div>
          )}

          {matchedEvents.length > 0 && (
            <div>
              <div className="eyebrow px-3 py-1">Events ({matchedEvents.length})</div>
              {matchedEvents.map((ev, idx) => {
                const index = matchedActions.length + idx
                const active = cursor === index
                return (
                  <button
                    key={ev.id}
                    ref={active ? activeItem : null}
                    type="button"
                    aria-current={active || undefined}
                    onMouseEnter={() => setCursor(index)}
                    onClick={() => {
                      onSelectEvent(ev)
                      onClose()
                    }}
                    className={rowClass}
                  >
                    <CalendarDays className={iconClass} aria-hidden />
                    <span className="min-w-0">
                      <span className="block truncate font-medium" title={ev.title}>{ev.title}</span>
                      <span className="block text-xs text-muted">
                        {TYPE_LABELS[eventType(ev)]} · {sourceText(ev)} · {MODE_LABELS[ev.mode] || ev.mode} · {fmtWhen(ev)}
                      </span>
                    </span>
                  </button>
                )
              })}
            </div>
          )}

          {totalItems === 0 && <p className="p-8 text-center text-sm text-muted">No matches found.</p>}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-3 text-xs text-muted">
          <span>
            <kbd className="kbd">↑↓</kbd> Navigate · <kbd className="kbd">↵</kbd> Select · <kbd className="kbd">Esc</kbd> Close
          </span>
          <span className="kbd">⌘K / Ctrl+K</span>
        </div>
      </div>
    </div>
  )
}
