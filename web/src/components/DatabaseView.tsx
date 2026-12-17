import { useMemo, useRef, useState } from 'react'
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  ArrowUpDown,
  Bookmark,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Columns3,
  Download,
  MapPin,
  Table2,
  X,
} from 'lucide-react'
import {
  MODE_LABELS,
  SOURCE_LABELS,
  TYPE_LABELS,
  deadlineInfo,
  downloadCsv,
  eventStatus,
  eventType,
  feeLabel,
  fmtDateShort,
  fmtInr,
  fmtTeam,
  fmtWhen,
  foodDrinkLabel,
  istDayKey,
  parseMs,
  safeUrl,
  sourceColor,
  sourceText,
  whereText,
} from '../lib/format'
import type { ColumnConfig, DbViewMode, EventItem, SortField, Timeframe } from '../types'
import { FilterSelect, Popover, SearchField } from './ui'

interface DatabaseViewProps {
  events: EventItem[]
  closingHours: number
  saved: Set<string>
  onToggleSave: (id: string) => void
  onOpen: (ev: EventItem) => void
  onOpenPalette: () => void
  onExportCsv?: (count: number) => void
}

const PAGE_SIZE = 50
const DEFAULT_COLUMNS: ColumnConfig[] = [
  { key: 'title', label: 'Event', on: true },
  { key: 'source', label: 'Type / Source', on: true },
  { key: 'start', label: 'Event date', on: true },
  { key: 'deadline', label: 'Registration deadline', on: true },
  { key: 'mode', label: 'Mode', on: true },
  { key: 'where', label: 'Location', on: true },
  { key: 'team', label: 'Team size', on: true },
  { key: 'prize', label: 'Prize / Opportunity', on: true },
  { key: 'topics', label: 'Topics', on: false },
]

const SORTABLE_COLUMN: Partial<Record<ColumnConfig['key'], SortField>> = {
  title: 'title',
  start: 'date',
  deadline: 'deadline',
  prize: 'prize',
}

const TIMEFRAMES = [
  { value: 'all', label: 'All' },
  { value: 'active', label: 'Upcoming' },
  { value: 'past', label: 'Past' },
] as const

const VIEWS = [
  { value: 'table', label: 'Table', icon: Table2 },
  { value: 'calendar', label: 'Calendar', icon: CalendarDays },
] as const

const typeOptions = Object.entries(TYPE_LABELS).map(([value, label]) => ({ value, label }))
const modeOptions = Object.entries(MODE_LABELS).map(([value, label]) => ({ value, label }))
const segment = 'inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium hover:bg-ink/5 aria-pressed:bg-accent aria-pressed:text-on-accent'

interface Query {
  timeframe: Timeframe
  search: string
  type: string
  source: string
  format: string
  sort: SortField
  asc: boolean
}

export function DatabaseView({
  events,
  closingHours,
  saved,
  onToggleSave,
  onOpen,
  onOpenPalette,
  onExportCsv,
}: DatabaseViewProps) {
  const [query, setQuery] = useState<Query>({
    timeframe: 'active', search: '', type: '', source: '', format: '', sort: 'date', asc: true,
  })
  const { timeframe, search, type, source, format, sort, asc } = query
  const [mode, setMode] = useState<DbViewMode>('table')
  const [page, setPage] = useState(1)
  const tableScroll = useRef<HTMLDivElement>(null)
  const [columns, setColumns] = useState<ColumnConfig[]>(DEFAULT_COLUMNS)
  const [calMonth, setCalMonth] = useState(() => new Date())
  const [selectedDayKey, setSelectedDayKey] = useState<string | null>(null)

  const update = (patch: Partial<Query>) => {
    setQuery(prev => ({ ...prev, ...patch }))
    setPage(1)
  }

  const sourceOptions = useMemo(() => {
    const sources = new Set(events.flatMap(ev => [ev.source, ...(ev.sources || [])]).filter(Boolean))
    return [...sources].sort().map(value => ({ value, label: SOURCE_LABELS[value] || value }))
  }, [events])

  const rows = useMemo(() => {
    const nowMs = Date.now()
    const weekMs = nowMs + 7 * 86400000
    const q = search.trim().toLowerCase()
    const filtered = events.filter(ev => {
      if (type && eventType(ev) !== type) return false
      if (source && ev.source !== source && !ev.sources?.includes(source)) return false
      if (format && ev.mode !== format) return false
      const st = eventStatus(ev, nowMs)
      if (timeframe === 'active' && st === 'past') return false
      if (timeframe === 'ongoing' && st !== 'ongoing') return false
      if (timeframe === 'past' && st !== 'past') return false
      if (timeframe === 'week') {
        if (st === 'past') return false
        const ms = parseMs(ev.start || ev.reg_deadline || ev.end)
        if (ms !== null && ms > weekMs) return false
      }
      if (q) {
        const hay = [ev.title, ev.host, ev.org, ev.where, ev.source, ...(ev.topics || [])].join(' ').toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })

    const dir = asc ? 1 : -1
    return filtered.sort((a, b) => {
      if (sort === 'prize') return dir * ((a.prize_inr || 0) - (b.prize_inr || 0))
      if (sort === 'score') return dir * ((a.score || 0) - (b.score || 0))
      if (sort === 'title') return dir * a.title.localeCompare(b.title)
      if (sort === 'deadline') {
        return dir * ((parseMs(a.reg_deadline) ?? Infinity) - (parseMs(b.reg_deadline) ?? Infinity))
      }
      return (
        dir *
        ((parseMs(a.start || a.reg_deadline || a.end) ?? Infinity) -
          (parseMs(b.start || b.reg_deadline || b.end) ?? Infinity))
      )
    })
  }, [events, timeframe, search, type, source, format, sort, asc])

  // Mode and location share a cell but can still be hidden independently.
  const combineLocation = columns.every(c => (c.key !== 'mode' && c.key !== 'where') || c.on)
  const visibleCols = columns
    .filter(c => c.on && !(combineLocation && c.key === 'where'))
    .map(c => combineLocation && c.key === 'mode' ? { ...c, label: 'Mode / Location' } : c)

  const nowMs = Date.now()
  const pages = Math.ceil(rows.length / PAGE_SIZE)
  const current = Math.min(page, pages || 1)
  const offset = (current - 1) * PAGE_SIZE

  // Bring the table top back into view when paging, since the page itself scrolls.
  const goToPage = (next: number) => {
    setPage(next)
    tableScroll.current?.scrollIntoView({ block: 'start' })
  }

  const calendarData = useMemo(() => {
    const year = calMonth.getFullYear()
    const month = calMonth.getMonth()
    const byDay = new Map<string, EventItem[]>()
    for (const ev of rows) {
      const ms = parseMs(ev.start || ev.reg_deadline)
      if (ms === null) continue
      const key = istDayKey.format(ms)
      if (!byDay.has(key)) byDay.set(key, [])
      byDay.get(key)!.push(ev)
    }
    const first = new Date(year, month, 1)
    const gridStart = new Date(year, month, 1 - first.getDay())
    const todayKey = istDayKey.format(Date.now())
    const cells = []
    for (let i = 0; i < 42; i++) {
      const d = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i)
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
      cells.push({
        key,
        day: d.getDate(),
        inMonth: d.getMonth() === month,
        isToday: key === todayKey,
        items: byDay.get(key) || [],
      })
    }
    return {
      title: new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' }).format(first),
      cells,
      byDay,
    }
  }, [calMonth, rows])

  const selectedDayEvents = selectedDayKey ? calendarData.byDay.get(selectedDayKey) || [] : []
  const moveMonth = (step: number) => {
    setCalMonth(new Date(calMonth.getFullYear(), calMonth.getMonth() + step, 1))
    setSelectedDayKey(null)
  }

  function cellContent(key: ColumnConfig['key'], ev: EventItem) {
    switch (key) {
      case 'title': {
        const description = ev.summary || ev.host || ev.org
        return (
          <div className="min-w-52 max-w-72">
            <button
              type="button"
              className="block max-w-full truncate text-left text-[15px] font-semibold hover:text-accent"
              title={ev.title}
              onClick={e => {
                e.stopPropagation()
                onOpen(ev)
              }}
            >
              {ev.title}
            </button>
            {ev.fee && <p className="text-xs font-medium text-amber-800 dark:text-amber-300">{feeLabel(ev)}</p>}
            {description && (
              <p className="truncate text-xs text-muted" title={description}>
                {description}
              </p>
            )}
          </div>
        )
      }
      case 'source':
        return (
          <>
            <span className="inline-block rounded-full border border-accent/50 px-2 text-xs font-medium">
              {TYPE_LABELS[eventType(ev)]}
            </span>
            <p className={`mt-0.5 text-xs ${sourceColor(ev) || 'text-muted'}`}>{sourceText(ev)}</p>
          </>
        )
      case 'start':
        return (
          <span className="whitespace-nowrap">{fmtDateShort(ev)}</span>
        )
      case 'deadline': {
        const deadline = deadlineInfo(ev, nowMs, closingHours)
        return deadline.text ? (
          <span className={`whitespace-nowrap ${deadline.urgent ? 'font-semibold text-urgent' : ''}`}>
            {deadline.text}
          </span>
        ) : '—'
      }
      case 'where':
      case 'mode': {
        const label = MODE_LABELS[ev.mode] || ev.mode
        if (key === 'mode' && !combineLocation) return label || '—'
        const place = whereText(ev)
        const location = combineLocation && label && label !== place ? `${place} (${label})` : place
        return (
          <span className="flex max-w-40 items-center gap-1.5" title={location}>
            <MapPin className="h-4 w-4 shrink-0 text-muted" aria-hidden />
            <span className="truncate">{location}</span>
          </span>
        )
      }
      case 'team':
        return fmtTeam(ev) || '—'
      case 'prize': {
        const reward = fmtInr(ev.prize_inr) || (ev.ppi ? 'Internship / PPO' : ev.perks?.split(' / ')[0].trim())
        const perk = [reward, foodDrinkLabel(ev)].filter(Boolean).join(' + ')
        return <p className="max-w-36 truncate" title={perk}>{perk || '—'}</p>
      }
      case 'topics':
        return <p className="min-w-40 max-w-56 text-muted">{ev.topics?.join(', ') || '—'}</p>
    }
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[2rem] font-bold leading-tight tracking-tight">Event database</h1>
          <p className="mt-1 text-base text-muted">
            Browse dates, registration deadlines and opportunities across all sources.
          </p>
        </div>
        <button
          type="button"
          className="ctl"
          onClick={() => {
            downloadCsv(rows)
            onExportCsv?.(rows.length)
          }}
        >
          <Download className="h-4 w-4" aria-hidden />
          Export CSV
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2 [&_select]:[field-sizing:content]">
        <SearchField
          value={search}
          onChange={search => update({ search })}
          placeholder="Search events, companies, topics…"
          ariaLabel="Search events, companies, topics"
          onOpenPalette={onOpenPalette}
          className="w-full grow sm:basis-80"
        />
        <div className="inline-flex rounded-lg bg-surface inset-ring inset-ring-line" role="group" aria-label="Timeframe">
          {TIMEFRAMES.map(({ value, label }) => (
            <button
              key={value}
              type="button"
              aria-pressed={timeframe === value}
              onClick={() => update({ timeframe: value })}
              className={segment}
            >
              {label}
            </button>
          ))}
        </div>
        <FilterSelect
          label="When"
          value={timeframe === 'ongoing' || timeframe === 'week' ? timeframe : ''}
          onChange={value => update({ timeframe: (value || 'active') as Timeframe })}
          options={[
            { value: 'ongoing', label: 'Happening now' },
            { value: 'week', label: 'Next 7 days' },
          ]}
        />
        <FilterSelect label="Type" value={type} options={typeOptions} onChange={type => update({ type })} />
        <FilterSelect label="Source" value={source} options={sourceOptions} onChange={source => update({ source })} />
        <FilterSelect label="Mode" value={format} options={modeOptions} onChange={format => update({ format })} />
        <div className="flex items-center gap-1.5">
          <FilterSelect
            label="Sort by"
            emptyLabel="Sort: Date"
            value={sort === 'date' ? '' : sort}
            onChange={value => update({ sort: (value || 'date') as SortField })}
            options={[
              { value: 'deadline', label: 'Sort: Deadline' },
              { value: 'prize', label: 'Sort: Prize pool' },
              { value: 'score', label: 'Sort: Radar score' },
              { value: 'title', label: 'Sort: Title' },
            ]}
          />
          <button
            type="button"
            className="ctl px-2"
            aria-label={asc ? 'Sort descending' : 'Sort ascending'}
            title="Toggle sort direction"
            onClick={() => update({ asc: !asc })}
          >
            {asc ? <ArrowUp className="h-4 w-4" aria-hidden /> : <ArrowDown className="h-4 w-4" aria-hidden />}
            {asc ? 'Asc' : 'Desc'}
          </button>
        </div>
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          <div className="inline-flex rounded-lg bg-surface inset-ring inset-ring-line" role="group" aria-label="Browse view">
            {VIEWS.map(({ value, label, icon: Icon }) => (
              <button key={value} type="button" aria-pressed={mode === value} onClick={() => setMode(value)} className={segment}>
                <Icon className="h-4 w-4" aria-hidden />
                {label}
              </button>
            ))}
          </div>
          <Popover
            label="Columns"
            width="w-56"
            renderTrigger={({ open, toggle }) => (
              <button type="button" className="ctl" aria-expanded={open} onClick={toggle}>
                <Columns3 className="h-4 w-4" aria-hidden />
                Columns
              </button>
            )}
          >
            {columns.map(col => (
              <label key={col.key} className="flex cursor-pointer items-center gap-2 py-1 text-sm">
                <input
                  type="checkbox"
                  className="accent-accent"
                  checked={col.on}
                  onChange={() => setColumns(prev => prev.map(c => c.key === col.key ? { ...c, on: !c.on } : c))}
                />
                {col.label}
              </label>
            ))}
          </Popover>
        </div>
      </div>

      {rows.length === 0 && (
        <p className="rounded-xl border border-dashed border-line p-10 text-center text-sm text-muted">
          No matching events.
        </p>
      )}

      {mode === 'table' && rows.length > 0 && (
        <div>
          <div ref={tableScroll} className="relative overflow-x-auto border-y border-line">
            <table className="w-full min-w-[64rem] border-collapse text-left text-[13px]">
              <thead className="bg-canvas">
                <tr className="border-b border-line whitespace-nowrap [&>th]:px-2 [&>th]:py-3 [&>th]:font-medium">
                  {visibleCols.map(col => {
                    const field = SORTABLE_COLUMN[col.key]
                    const active = sort === field
                    const Icon = active ? (asc ? ArrowUp : ArrowDown) : ArrowUpDown
                    return (
                      <th
                        key={col.key}
                        scope="col"
                        aria-sort={active ? (asc ? 'ascending' : 'descending') : undefined}
                      >
                        {field ? (
                          <button
                            type="button"
                            className="flex items-center gap-1 hover:text-accent"
                            onClick={() => update({ sort: field, asc: active ? !asc : true })}
                          >
                            {col.label}
                            <Icon className={`h-3.5 w-3.5 ${active ? 'text-accent' : 'text-muted'}`} aria-hidden />
                          </button>
                        ) : col.label}
                      </th>
                    )
                  })}
                  <th scope="col"><span className="sr-only">Bookmark</span></th>
                  <th scope="col"><span className="sr-only">Listing</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(offset, offset + PAGE_SIZE).map(ev => {
                  const bookmarked = saved.has(ev.id)
                  const url = safeUrl(ev.url)
                  return (
                    <tr
                      key={ev.id}
                      className="cursor-pointer border-b border-line transition-colors hover:bg-ink/[0.04] [&>td]:px-2 [&>td]:py-2.5"
                      onClick={() => onOpen(ev)}
                    >
                      {visibleCols.map(col => <td key={col.key}>{cellContent(col.key, ev)}</td>)}
                      <td className="w-10">
                        <button
                          type="button"
                          aria-label={bookmarked ? `Remove ${ev.title} from Saved` : `Save ${ev.title}`}
                          aria-pressed={bookmarked}
                          className={`flex rounded-lg p-1.5 ${bookmarked ? 'text-accent' : 'text-muted hover:text-ink'}`}
                          onClick={e => {
                            e.stopPropagation()
                            onToggleSave(ev.id)
                          }}
                        >
                          <Bookmark className={`h-[18px] w-[18px] ${bookmarked ? 'fill-current' : ''}`} aria-hidden />
                        </button>
                      </td>
                      <td className="w-20 text-right">
                        {url && (
                          <a
                            href={url}
                            target="_blank"
                            rel="noopener noreferrer"
                            aria-label={`Apply for ${ev.title} (opens in a new tab)`}
                            className="ctl h-8 border-accent/50 bg-transparent px-2.5 text-accent hover:bg-accent/10"
                            onClick={e => e.stopPropagation()}
                          >
                            Apply
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                          </a>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <footer className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
            <span aria-live="polite" className="text-muted">
              Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, rows.length)} of {rows.length} events
            </span>
            {pages > 1 && (
              <nav aria-label="Event pages" className="flex items-center gap-2">
                <button
                  type="button"
                  className="ctl disabled:opacity-50"
                  disabled={current === 1}
                  onClick={() => goToPage(current - 1)}
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden />
                  Prev
                </button>
                <button type="button" className="ctl ctl-primary" aria-current="page" disabled>{current}</button>
                <button
                  type="button"
                  className="ctl disabled:opacity-50"
                  disabled={current === pages}
                  onClick={() => goToPage(current + 1)}
                >
                  Next
                  <ChevronRight className="h-4 w-4" aria-hidden />
                </button>
              </nav>
            )}
          </footer>
        </div>
      )}

      {mode === 'calendar' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <button type="button" className="ctl" onClick={() => moveMonth(-1)}>
              <ChevronLeft className="h-4 w-4" aria-hidden />
              Prev
            </button>
            <div className="text-center">
              <h2 className="text-base font-semibold">{calendarData.title}</h2>
              <p className="text-xs text-muted">{rows.length} events</p>
            </div>
            <button type="button" className="ctl" onClick={() => moveMonth(1)}>
              Next
              <ChevronRight className="h-4 w-4" aria-hidden />
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-7">
            {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(day => (
              <div key={day} className="hidden py-1 text-center text-xs font-semibold text-muted sm:block">
                {day}
              </div>
            ))}
            {calendarData.cells.map(cell => {
              const isSelected = selectedDayKey === cell.key
              return (
                <div
                  key={cell.key}
                  className={`flex min-h-28 min-w-0 flex-col gap-1 rounded-lg border p-2 transition-colors ${
                    cell.isToday ? 'border-accent' : 'border-line'
                  } ${isSelected ? 'bg-accent/10' : 'bg-surface'} ${cell.inMonth ? 'text-ink' : 'text-muted'}`}
                >
                  <div className="flex items-center justify-between text-xs">
                    <span aria-current={cell.isToday ? 'date' : undefined} className="font-semibold">
                      {cell.day}
                    </span>
                    {cell.items.length > 0 && (
                      <button
                        type="button"
                        aria-label={`${cell.items.length} events on ${cell.key}`}
                        aria-expanded={isSelected}
                        onClick={() => setSelectedDayKey(isSelected ? null : cell.key)}
                        className="rounded px-1.5 py-0.5 font-medium text-accent hover:bg-ink/5"
                      >
                        {cell.items.length}
                      </button>
                    )}
                  </div>
                  {cell.items.slice(0, 3).map(ev => (
                    <button
                      key={ev.id}
                      type="button"
                      title={ev.title}
                      onClick={() => onOpen(ev)}
                      className="w-full truncate rounded-md bg-accent/10 px-1.5 py-1 text-left text-xs text-ink hover:bg-accent/15"
                    >
                      {ev.title}
                    </button>
                  ))}
                  {cell.items.length > 3 && (
                    <button
                      type="button"
                      onClick={() => setSelectedDayKey(cell.key)}
                      className="px-1 text-left text-xs font-medium text-accent hover:underline"
                    >
                      +{cell.items.length - 3} more
                    </button>
                  )}
                </div>
              )
            })}
          </div>

          {selectedDayKey && selectedDayEvents.length > 0 && (
            <div className="panel p-4">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold">
                  Events on {selectedDayKey} ({selectedDayEvents.length})
                </h3>
                <button
                  type="button"
                  aria-label="Close selected day"
                  onClick={() => setSelectedDayKey(null)}
                  className="rounded-lg p-2 text-muted hover:bg-ink/5 hover:text-ink"
                >
                  <X className="h-4 w-4" aria-hidden />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {selectedDayEvents.map(ev => (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => onOpen(ev)}
                    className="min-w-0 rounded-lg border border-line p-3 text-left hover:bg-ink/5"
                  >
                    <span className="block truncate text-sm font-semibold" title={ev.title}>{ev.title}</span>
                    <span className="mt-1 block text-xs text-muted">{sourceText(ev)} · {fmtWhen(ev)}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
