import { useMemo, useState } from 'react'
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Columns3,
  Download,
  Search,
  Table2,
  X,
} from 'lucide-react'
import {
  MODE_LABELS,
  SOURCE_LABELS,
  SOURCE_STYLE,
  downloadCsv,
  eventStatus,
  fmtInr,
  fmtTeam,
  fmtWhen,
  istDayKey,
  istShortDate,
  parseMs,
} from '../lib/format'
import type { ColumnConfig, DbViewMode, EventItem, SortField, Timeframe } from '../types'

interface DatabaseViewProps {
  events: EventItem[]
  onOpen: (ev: EventItem) => void
  onExportCsv?: (count: number) => void
}

const DEFAULT_COLUMNS: ColumnConfig[] = [
  { key: 'source', label: 'Source', on: true },
  { key: 'title', label: 'Title', on: true },
  { key: 'mode', label: 'Format', on: true },
  { key: 'start', label: 'Start Date', on: true },
  { key: 'deadline', label: 'Deadline', on: true },
  { key: 'prize', label: 'Prize Pool', on: true },
  { key: 'team', label: 'Team Size', on: true },
  { key: 'where', label: 'Location / Host', on: true },
  { key: 'topics', label: 'Topics', on: false },
]

const SORTABLE_COLUMN: Partial<Record<ColumnConfig['key'], SortField>> = {
  title: 'title',
  start: 'date',
  deadline: 'deadline',
  prize: 'prize',
}

export function DatabaseView({ events, onOpen, onExportCsv }: DatabaseViewProps) {
  const [timeframe, setTimeframe] = useState<Timeframe>('active')
  const [mode, setMode] = useState<DbViewMode>('table')
  const [search, setSearch] = useState('')
  const [sort, setSort] = useState<SortField>('date')
  const [asc, setAsc] = useState(true)
  const [columns, setColumns] = useState<ColumnConfig[]>(DEFAULT_COLUMNS)
  const [calMonth, setCalMonth] = useState(() => new Date())
  const [selectedDayKey, setSelectedDayKey] = useState<string | null>(null)

  const rows = useMemo(() => {
    const nowMs = Date.now()
    const weekMs = nowMs + 7 * 86400000
    const filtered = events.filter(ev => {
      const st = eventStatus(ev, nowMs)
      if (timeframe === 'active' && st === 'past') return false
      if (timeframe === 'ongoing' && st !== 'ongoing') return false
      if (timeframe === 'past' && st !== 'past') return false
      if (timeframe === 'week') {
        if (st === 'past') return false
        const ms = parseMs(ev.start || ev.reg_deadline || ev.end)
        if (ms !== null && ms > weekMs) return false
      }
      if (search) {
        const q = search.toLowerCase()
        const hay = [ev.title, ev.host, ev.where, ev.source, ...(ev.topics || [])].join(' ').toLowerCase()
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
  }, [events, timeframe, search, sort, asc])

  const visibleCols = columns.filter(c => c.on)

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

  const toggleColSort = (field: SortField) => {
    if (sort === field) setAsc(prev => !prev)
    else {
      setSort(field)
      setAsc(true)
    }
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white p-3.5 dark:border-white/[0.08] dark:bg-[#111520]">
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Timeframe"
            value={timeframe}
            onChange={e => setTimeframe(e.target.value as Timeframe)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 outline-none focus:border-teal-500 dark:border-white/[0.08] dark:bg-[#161b28] dark:text-slate-200"
          >
            <option value="active">Active &amp; Upcoming</option>
            <option value="week">Upcoming (Next 7 days)</option>
            <option value="ongoing">Ongoing Now</option>
            <option value="past">Past (Last 90 days)</option>
            <option value="all">All Tracked</option>
          </select>

          <div
            className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-0.5 dark:border-white/[0.08] dark:bg-white/[0.03]"
            role="group"
            aria-label="Browse view"
          >
            <button
              type="button"
              onClick={() => setMode('table')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                mode === 'table'
                  ? 'bg-teal-600 text-white dark:bg-teal-500/25 dark:text-teal-200'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <Table2 className="h-3.5 w-3.5" />
              Table View
            </button>
            <button
              type="button"
              onClick={() => setMode('calendar')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                mode === 'calendar'
                  ? 'bg-teal-600 text-white dark:bg-teal-500/25 dark:text-teal-200'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <CalendarDays className="h-3.5 w-3.5" />
              Calendar View
            </button>
          </div>

          <span className="text-xs font-medium tabular-nums text-slate-500 dark:text-slate-400">
            {rows.length} events
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Filter table…"
              aria-label="Filter table"
              className="w-44 rounded-xl border border-slate-200 bg-slate-50 py-1.5 pr-3 pl-8 text-sm text-slate-900 placeholder-slate-400 outline-none focus:border-teal-500 dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-slate-100"
            />
          </div>

          <select
            aria-label="Sort by"
            value={sort}
            onChange={e => setSort(e.target.value as SortField)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-sm text-slate-800 outline-none focus:border-teal-500 dark:border-white/[0.08] dark:bg-[#161b28] dark:text-slate-200"
          >
            <option value="date">Start Date</option>
            <option value="deadline">Reg Deadline</option>
            <option value="prize">Prize Pool</option>
            <option value="score">Radar Score</option>
            <option value="title">Title</option>
          </select>

          <button
            type="button"
            onClick={() => setAsc(prev => !prev)}
            title="Toggle sort direction"
            className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
          >
            {asc ? <ArrowUp className="h-3.5 w-3.5" /> : <ArrowDown className="h-3.5 w-3.5" />}
            {asc ? 'Asc' : 'Desc'}
          </button>

          <details className="relative">
            <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]">
              <Columns3 className="h-3.5 w-3.5" />
              Columns
            </summary>
            <div className="absolute right-0 z-20 mt-2 w-44 space-y-1.5 rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-xl dark:border-white/10 dark:bg-[#161b28]">
              {columns.map(col => (
                <label key={col.key} className="flex cursor-pointer items-center gap-2 text-slate-700 dark:text-slate-200">
                  <input
                    type="checkbox"
                    checked={col.on}
                    onChange={e =>
                      setColumns(prev => prev.map(c => (c.key === col.key ? { ...c, on: e.target.checked } : c)))
                    }
                    className="accent-teal-500"
                  />
                  {col.label}
                </label>
              ))}
            </div>
          </details>

          <button
            type="button"
            onClick={() => {
              downloadCsv(rows)
              onExportCsv?.(rows.length)
            }}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-teal-500"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
        </div>
      </div>

      {mode === 'table' ? (
        <div className="overflow-x-auto rounded-2xl border border-slate-200/80 bg-white dark:border-white/[0.08] dark:bg-[#111520]">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200/80 bg-slate-50/70 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-slate-400">
                {visibleCols.map(c => {
                  const sortField = SORTABLE_COLUMN[c.key]
                  const active = sortField === sort
                  return (
                    <th key={c.key} className="whitespace-nowrap px-4 py-3">
                      {sortField ? (
                        <button
                          type="button"
                          onClick={() => toggleColSort(sortField)}
                          className="inline-flex cursor-pointer items-center gap-1 text-left uppercase transition-colors hover:text-slate-900 dark:hover:text-slate-100"
                        >
                          <span>{c.label}</span>
                          {active ? (
                            asc ? (
                              <ArrowUp className="h-3 w-3 text-teal-500" />
                            ) : (
                              <ArrowDown className="h-3 w-3 text-teal-500" />
                            )
                          ) : (
                            <ArrowUpDown className="h-3 w-3 opacity-45" />
                          )}
                        </button>
                      ) : (
                        c.label
                      )}
                    </th>
                  )
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-white/[0.06]">
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={visibleCols.length} className="px-4 py-8 text-center text-slate-500 dark:text-slate-400">
                    No matching events.
                  </td>
                </tr>
              ) : (
                rows.map(ev => {
                  const sourceStyle = SOURCE_STYLE[ev.source] ?? SOURCE_STYLE.googlealerts
                  return (
                    <tr
                      key={ev.id}
                      onClick={() => onOpen(ev)}
                      className="cursor-pointer transition-colors hover:bg-slate-50/80 dark:hover:bg-white/[0.03]"
                    >
                      {visibleCols.map(col => {
                        if (col.key === 'source') {
                          return (
                            <td key={col.key} className="whitespace-nowrap px-4 py-3">
                              <span
                                className={`inline-flex rounded-md px-2 py-0.5 text-[11px] font-semibold ring-1 ${sourceStyle.badge}`}
                              >
                                {SOURCE_LABELS[ev.source] || ev.source}
                              </span>
                            </td>
                          )
                        }
                        if (col.key === 'title') {
                          return (
                            <td key={col.key} className="px-4 py-3 font-semibold text-slate-900 dark:text-slate-100">
                              <div className="flex items-center gap-2">
                                <span>{ev.title}</span>
                                {ev.office && (
                                  <span className="shrink-0 rounded-full bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                                    Office
                                  </span>
                                )}
                              </div>
                            </td>
                          )
                        }
                        if (col.key === 'mode') {
                          return (
                            <td key={col.key} className="whitespace-nowrap px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                              {MODE_LABELS[ev.mode] || ev.mode}
                            </td>
                          )
                        }
                        if (col.key === 'start') {
                          return (
                            <td key={col.key} className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-600 dark:text-slate-300">
                              {fmtWhen(ev)}
                            </td>
                          )
                        }
                        if (col.key === 'deadline') {
                          const dl = parseMs(ev.reg_deadline)
                          return (
                            <td key={col.key} className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-600 dark:text-slate-300">
                              {dl ? istShortDate.format(dl) : '—'}
                            </td>
                          )
                        }
                        if (col.key === 'prize') {
                          return (
                            <td key={col.key} className="whitespace-nowrap px-4 py-3 text-xs font-semibold tabular-nums text-emerald-600 dark:text-emerald-300">
                              {ev.prize_inr ? fmtInr(ev.prize_inr) : '—'}
                            </td>
                          )
                        }
                        if (col.key === 'team') {
                          return (
                            <td key={col.key} className="whitespace-nowrap px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                              {fmtTeam(ev) || '—'}
                            </td>
                          )
                        }
                        if (col.key === 'where') {
                          return (
                            <td key={col.key} className="px-4 py-3 text-xs text-slate-600 dark:text-slate-400">
                              {[ev.where, ev.host].filter(Boolean).join(' · ') || '—'}
                            </td>
                          )
                        }
                        return (
                          <td key={col.key} className="px-4 py-3 text-xs text-slate-600 dark:text-slate-400">
                            {(ev.topics || []).join(', ') || '—'}
                          </td>
                        )
                      })}
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-[#111520]">
            <div className="mb-4 flex items-center justify-between">
              <button
                type="button"
                onClick={() => {
                  setCalMonth(new Date(calMonth.getFullYear(), calMonth.getMonth() - 1, 1))
                  setSelectedDayKey(null)
                }}
                className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </button>
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-50">{calendarData.title}</h2>
              <button
                type="button"
                onClick={() => {
                  setCalMonth(new Date(calMonth.getFullYear(), calMonth.getMonth() + 1, 1))
                  setSelectedDayKey(null)
                }}
                className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-7">
              {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(day => (
                <div
                  key={day}
                  className="hidden py-1 text-center text-xs font-semibold text-slate-500 dark:text-slate-400 sm:block"
                >
                  {day}
                </div>
              ))}

              {calendarData.cells.map(cell => {
                const isSelected = selectedDayKey === cell.key
                return (
                  <div
                    key={cell.key}
                    className={`flex min-h-[112px] flex-col gap-1 rounded-xl border p-2 transition-colors ${
                      isSelected
                        ? 'border-indigo-500 bg-indigo-500/[0.07] ring-1 ring-indigo-500/30 dark:border-indigo-400 dark:bg-indigo-500/[0.10]'
                        : cell.isToday
                          ? 'border-teal-500/70 bg-teal-500/[0.05] dark:border-teal-400/60 dark:bg-teal-500/[0.08]'
                          : 'border-slate-200/80 bg-slate-50/40 dark:border-white/[0.07] dark:bg-white/[0.02]'
                    } ${cell.inMonth ? '' : 'opacity-45'}`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold tabular-nums text-slate-500 dark:text-slate-400">
                        {cell.day}
                      </span>
                      {cell.items.length > 0 && (
                        <button
                          type="button"
                          onClick={() => setSelectedDayKey(isSelected ? null : cell.key)}
                          className="cursor-pointer rounded px-1 text-[10px] font-semibold tabular-nums text-slate-400 hover:bg-slate-200/70 hover:text-slate-700 dark:hover:bg-white/10 dark:hover:text-slate-200"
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
                        className={`w-full cursor-pointer truncate rounded-md px-1.5 py-0.5 text-left text-[11px] font-medium transition-opacity hover:opacity-85 ${
                          ev.office
                            ? 'bg-amber-500/15 text-amber-800 dark:text-amber-200'
                            : ev.kind === 'hackathon'
                              ? 'bg-sky-500/15 text-sky-800 dark:text-sky-200'
                              : 'bg-teal-500/15 text-teal-800 dark:text-teal-200'
                        }`}
                      >
                        {ev.title}
                      </button>
                    ))}
                    {cell.items.length > 3 && (
                      <button
                        type="button"
                        onClick={() => setSelectedDayKey(cell.key)}
                        className="cursor-pointer px-1 text-left text-[11px] font-medium text-teal-600 hover:underline dark:text-teal-300"
                      >
                        +{cell.items.length - 3} more
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
          </div>

          {selectedDayKey && selectedDayEvents.length > 0 && (
            <div className="rounded-2xl border border-indigo-500/30 bg-white p-4 dark:border-indigo-400/25 dark:bg-[#111520]">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-50">
                  Events on {selectedDayKey} ({selectedDayEvents.length})
                </h3>
                <button
                  type="button"
                  onClick={() => setSelectedDayKey(null)}
                  className="cursor-pointer rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-white/[0.06]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {selectedDayEvents.map(ev => (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => onOpen(ev)}
                    className="cursor-pointer rounded-xl border border-slate-200/80 bg-slate-50 p-3 text-left transition-colors hover:border-teal-500/40 dark:border-white/[0.07] dark:bg-white/[0.03] dark:hover:border-teal-400/40"
                  >
                    <div className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">{ev.title}</div>
                    <div className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400">
                      {SOURCE_LABELS[ev.source] || ev.source} · {fmtWhen(ev)}
                    </div>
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
