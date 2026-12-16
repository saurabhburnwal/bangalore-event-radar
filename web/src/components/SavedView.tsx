import { useMemo, useState } from 'react'
import { Bookmark, Download, Trash2 } from 'lucide-react'
import { downloadCsv, eventType, parseMs, type EventType } from '../lib/format'
import type { EventItem } from '../types'
import { EventCard } from './EventCard'
import { FilterSelect, SearchField } from './ui'

interface SavedViewProps {
  events: EventItem[]
  closingHours: number
  saved: Set<string>
  onToggleSave: (id: string) => void
  onClearSaved: () => void
  onOpen: (ev: EventItem) => void
  onOpenPalette: () => void
  onExportCsv: (count: number) => void
}

type SavedSort = 'recent' | 'date' | 'deadline'

const GROUPS: Array<{ id: EventType | 'other'; label: string; types: EventType[] }> = [
  { id: 'hackathon', label: 'Hackathons', types: ['hackathon'] },
  { id: 'office', label: 'Office visits', types: ['office'] },
  { id: 'meetup', label: 'Meetups', types: ['meetup'] },
  { id: 'other', label: 'Others', types: ['volunteer'] },
]

export function SavedView({
  events,
  closingHours,
  saved,
  onToggleSave,
  onClearSaved,
  onOpen,
  onOpenPalette,
  onExportCsv,
}: SavedViewProps) {
  const [query, setQuery] = useState('')
  const [group, setGroup] = useState<string>('')
  const [sort, setSort] = useState<SavedSort>('recent')
  const nowMs = Date.now()

  // Bookmarks are stored in the order they were added, so the reverse is "last saved first".
  const all = useMemo(() => {
    const order = [...saved]
    const byId = new Map(events.map(ev => [ev.id, ev]))
    return order
      .reverse()
      .map(id => byId.get(id))
      .filter((ev): ev is EventItem => Boolean(ev))
  }, [events, saved])

  const counts = useMemo(
    () =>
      Object.fromEntries(
        GROUPS.map(g => [g.id, all.filter(ev => g.types.includes(eventType(ev))).length]),
      ) as Record<string, number>,
    [all],
  )

  const items = useMemo(() => {
    const q = query.trim().toLowerCase()
    const target = GROUPS.find(g => g.id === group)
    const filtered = all.filter(ev => {
      if (target && !target.types.includes(eventType(ev))) return false
      if (!q) return true
      return [ev.title, ev.host, ev.org, ev.where, ev.source, ...(ev.topics || [])].join(' ').toLowerCase().includes(q)
    })
    const when = (ev: EventItem) => parseMs(ev.start || ev.reg_deadline || ev.end) ?? Infinity
    if (sort === 'date') return filtered.slice().sort((a, b) => when(a) - when(b))
    if (sort === 'deadline') {
      return filtered.slice().sort((a, b) => (parseMs(a.reg_deadline) ?? Infinity) - (parseMs(b.reg_deadline) ?? Infinity))
    }
    return filtered
  }, [all, query, group, sort])

  const exportCsv = () => {
    downloadCsv(items)
    onExportCsv(items.length)
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-[2rem] font-bold leading-tight tracking-tight">Saved events</h1>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-accent/12 px-3 py-1 text-sm font-medium">
              <Bookmark className="h-4 w-4" aria-hidden />
              {all.length} {all.length === 1 ? 'event' : 'events'}
            </span>
          </div>
          <p className="mt-1 text-base text-muted">
            Bookmarked in this browser, so you can track deadlines and come back to listings.
          </p>
        </div>
        {all.length > 0 && (
          <div className="flex flex-wrap gap-2">
            <button type="button" className="ctl" onClick={exportCsv}>
              <Download className="h-4 w-4" aria-hidden />
              Export CSV
            </button>
            <button type="button" className="ctl" onClick={onClearSaved}>
              <Trash2 className="h-4 w-4" aria-hidden />
              Clear saved
            </button>
          </div>
        )}
      </div>

      {all.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line p-12 text-center text-sm text-muted">
          No saved events yet. Use the bookmark on any event to keep it here.
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-3">
            <SearchField
              value={query}
              onChange={setQuery}
              placeholder="Search saved events…"
              ariaLabel="Search saved events"
              onOpenPalette={onOpenPalette}
              className="w-full sm:w-80"
            />
            <span className="hidden h-6 w-px bg-line lg:block" aria-hidden />
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Event type">
              <button type="button" className="chip" aria-pressed={!group} onClick={() => setGroup('')}>
                All <span className="count">{all.length}</span>
              </button>
              {GROUPS.filter(g => counts[g.id] > 0 || group === g.id).map(g => (
                <button
                  key={g.id}
                  type="button"
                  className="chip"
                  aria-pressed={group === g.id}
                  onClick={() => setGroup(group === g.id ? '' : g.id)}
                >
                  {g.label} <span className="count">{counts[g.id]}</span>
                </button>
              ))}
            </div>
            <FilterSelect
              label="Sort"
              emptyLabel="Sort: Last saved"
              value={sort === 'recent' ? '' : sort}
              onChange={v => setSort((v || 'recent') as SavedSort)}
              options={[
                { value: 'date', label: 'Sort: Date (soonest)' },
                { value: 'deadline', label: 'Sort: Deadline' },
              ]}
              className="lg:ml-auto"
            />
          </div>

          {items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-line p-12 text-center text-sm text-muted">
              No saved events match this search.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {items.map(ev => (
                <EventCard
                  key={ev.id}
                  ev={ev}
                  nowMs={nowMs}
                  closingHours={closingHours}
                  saved
                  onToggleSave={onToggleSave}
                  onOpen={onOpen}
                />
              ))}
            </div>
          )}
        </>
      )}
    </section>
  )
}
