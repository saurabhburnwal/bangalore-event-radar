import { useEffect, useMemo, useState } from 'react'
import { Bookmark, Compass, Database, Moon, Radio, Search, Sun, X } from 'lucide-react'
import { MODE_LABELS, SOURCE_LABELS, fmtWhen } from '../lib/format'
import type { EventItem, ViewTab } from '../types'

interface CommandPaletteProps {
  open: boolean
  onClose: () => void
  events: EventItem[]
  dark: boolean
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

  useEffect(() => {
    if (!open) return
    setQuery('')
    setCursor(0)
  }, [open])

  const actions = useMemo(
    () => [
      { id: 'view:discover', label: 'Go to Discover Bangalore', icon: Compass, run: () => onSelectView('discover') },
      { id: 'view:database', label: 'Go to Browse Database', icon: Database, run: () => onSelectView('database') },
      { id: 'view:saved', label: 'Go to Saved Events', icon: Bookmark, run: () => onSelectView('saved') },
      { id: 'view:status', label: 'Go to Feed Status', icon: Radio, run: () => onSelectView('status') },
      {
        id: 'theme',
        label: dark ? 'Switch to Light Mode' : 'Switch to Dark Mode',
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
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, cursor, totalItems, matchedActions, matchedEvents, onClose, onSelectEvent])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-slate-950/70 px-4 pt-[12vh] backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Quick command palette"
      onClick={e => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="w-full max-w-xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-white/10 dark:bg-[#111520]">
        <div className="flex items-center gap-2.5 border-b border-slate-200 px-4 py-3 dark:border-white/[0.08]">
          <Search className="h-4 w-4 shrink-0 text-slate-400" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={e => {
              setQuery(e.target.value)
              setCursor(0)
            }}
            placeholder="Search events, topics, hosts, or jump to a view…"
            className="w-full bg-transparent text-sm text-slate-900 placeholder-slate-400 outline-none dark:text-slate-100"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close palette"
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/[0.06] dark:hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[60vh] overflow-y-auto p-2">
          {matchedActions.length > 0 && (
            <div className="mb-2">
              <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Navigation &amp; Preferences
              </div>
              {matchedActions.map((act, idx) => {
                const Icon = act.icon
                const active = cursor === idx
                return (
                  <button
                    key={act.id}
                    type="button"
                    onMouseEnter={() => setCursor(idx)}
                    onClick={() => {
                      act.run()
                      onClose()
                    }}
                    className={`flex w-full cursor-pointer items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm transition-colors ${
                      active
                        ? 'bg-teal-500/15 text-teal-700 dark:text-teal-200'
                        : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/[0.05]'
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{act.label}</span>
                  </button>
                )
              })}
            </div>
          )}

          {matchedEvents.length > 0 && (
            <div>
              <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Events ({matchedEvents.length})
              </div>
              {matchedEvents.map((ev, idx) => {
                const index = matchedActions.length + idx
                const active = cursor === index
                return (
                  <button
                    key={ev.id}
                    type="button"
                    onMouseEnter={() => setCursor(index)}
                    onClick={() => {
                      onSelectEvent(ev)
                      onClose()
                    }}
                    className={`flex w-full cursor-pointer items-center justify-between gap-3 rounded-xl px-3 py-2 text-left transition-colors ${
                      active
                        ? 'bg-teal-500/15 text-teal-800 dark:text-teal-200'
                        : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/[0.05]'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium">{ev.title}</div>
                      <div className="truncate text-xs text-slate-500 dark:text-slate-400">
                        {SOURCE_LABELS[ev.source] || ev.source} · {MODE_LABELS[ev.mode] || ev.mode} · {fmtWhen(ev)}
                      </div>
                    </div>
                    {ev.office && (
                      <span className="shrink-0 rounded-full bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                        Office
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          )}

          {totalItems === 0 && (
            <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">No matches found.</div>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 px-3.5 py-2 text-[11px] text-slate-400 dark:border-white/[0.06]">
          <span>↑↓ to navigate · ↵ to select · Esc to close</span>
          <span>⌘K / Ctrl+K</span>
        </div>
      </div>
    </div>
  )
}
