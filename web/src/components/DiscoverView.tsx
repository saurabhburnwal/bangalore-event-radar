import { useMemo, useState } from 'react'
import {
  BarChart3,
  Building2,
  Calendar,
  ExternalLink,
  LayoutGrid,
  List,
  RotateCcw,
  Rss,
  Search,
  Send,
  Sparkles,
  Trophy,
  Users,
} from 'lucide-react'
import {
  SOURCE_LABELS,
  SOURCE_STYLE,
  eventStatus,
  fmtCompactInr,
  istDayHeading,
  istDayKey,
  parseMs,
} from '../lib/format'
import type { DiscoverFilters, EventItem } from '../types'
import { EventCard } from './EventCard'
import { RadarPulse } from './RadarPulse'

interface DiscoverViewProps {
  events: EventItem[]
  closingHours: number
  repository: string
  saved: Set<string>
  filters: DiscoverFilters
  onChangeFilters: (next: DiscoverFilters | ((prev: DiscoverFilters) => DiscoverFilters)) => void
  onToggleSave: (id: string) => void
  onOpen: (ev: EventItem) => void
  onOpenDatabase: () => void
  onCopyLink: (ev: EventItem) => void
}

const INITIAL_FILTERS: DiscoverFilters = { q: '', mode: '', type: '', topic: '', source: '', team: '', area: '' }

function matchesFilter(ev: EventItem, f: DiscoverFilters): boolean {
  if (f.mode && ev.mode !== f.mode) return false
  if (f.source && !(ev.sources || [ev.source]).includes(f.source)) return false
  if (f.topic && !(ev.topics || []).includes(f.topic)) return false
  if (f.area && ev.area !== f.area) return false
  if (f.type === 'hackathon' && ev.kind !== 'hackathon') return false
  if (f.type === 'office' && !ev.office) return false
  if (f.type === 'meetup' && (ev.kind === 'hackathon' || ev.kind === 'volunteer' || ev.office)) return false
  if (f.type === 'volunteer' && ev.kind !== 'volunteer') return false
  if (f.team) {
    const maxTeam = Number(f.team)
    if (ev.team_min && ev.team_min > maxTeam) return false
  }
  if (f.q) {
    const q = f.q.toLowerCase()
    const hay = [
      ev.title,
      ev.host,
      ev.org,
      ev.where,
      ev.area,
      ev.city,
      ev.venue,
      ev.source,
      ...(ev.topics || []),
      ...(ev.reasons || []),
    ]
      .join(' ')
      .toLowerCase()
    if (!hay.includes(q)) return false
  }
  return true
}

function groupByDay(items: EventItem[], desc = false): Array<{ key: string; label: string; items: EventItem[] }> {
  const groups = new Map<string, { key: string; label: string; items: EventItem[] }>()
  for (const ev of items) {
    const ms = parseMs(ev.start || ev.reg_deadline || ev.end)
    const key = ms !== null ? istDayKey.format(ms) : 'tba'
    const label = ms !== null ? istDayHeading.format(ms) : 'Date TBA'
    if (!groups.has(key)) groups.set(key, { key, label, items: [] })
    groups.get(key)!.items.push(ev)
  }
  return [...groups.values()].sort((a, b) => {
    if (a.key === 'tba') return 1
    if (b.key === 'tba') return -1
    return desc ? b.key.localeCompare(a.key) : a.key.localeCompare(b.key)
  })
}

export function DiscoverView({
  events,
  closingHours,
  repository,
  saved,
  filters,
  onChangeFilters,
  onToggleSave,
  onOpen,
  onOpenDatabase,
  onCopyLink,
}: DiscoverViewProps) {
  const [showAllPast, setShowAllPast] = useState(false)
  const [showInsights, setShowInsights] = useState(true)
  const [compact, setCompact] = useState(false)
  const nowMs = Date.now()

  const {
    active,
    hacks,
    offices,
    totalPrize,
    avgPrize,
    orgCount,
    areaList,
    sourceList,
    sourceCounts,
    topicCounts,
    topicList,
    topTopics,
  } = useMemo(() => {
    const act = events.filter(ev => eventStatus(ev, nowMs) !== 'past')
    const hks = act.filter(ev => ev.kind === 'hackathon')
    const ofs = act.filter(ev => ev.office)
    const prizes = act.map(ev => ev.prize_inr || 0).filter(p => p > 0)
    const tot = prizes.reduce((a, b) => a + b, 0)
    const avg = prizes.length ? Math.round(tot / prizes.length) : 0
    const orgs = new Set(act.map(ev => ev.host || ev.org).filter(Boolean))
    const areas = new Set<string>()
    const srcs = new Set<string>()
    const sCounts = new Map<string, number>()
    const tCounts = new Map<string, number>()

    for (const ev of events) {
      if (ev.area) areas.add(ev.area)
      for (const s of ev.sources || [ev.source]) if (s) srcs.add(s)
    }
    for (const ev of act) {
      sCounts.set(ev.source, (sCounts.get(ev.source) || 0) + 1)
      for (const t of ev.topics || []) tCounts.set(t, (tCounts.get(t) || 0) + 1)
    }
    const sortedTopics = [...tCounts.entries()].sort((a, b) => b[1] - a[1])
    const sortedSources = [...sCounts.entries()].sort((a, b) => b[1] - a[1])

    return {
      active: act,
      hacks: hks,
      offices: ofs,
      totalPrize: tot,
      avgPrize: avg,
      orgCount: orgs.size,
      areaList: [...areas].sort(),
      sourceList: [...srcs].sort(),
      sourceCounts: sortedSources,
      topicCounts: sortedTopics,
      topicList: sortedTopics.map(x => x[0]),
      topTopics: sortedTopics.slice(0, 3).map(x => x[0]),
    }
  }, [events, nowMs])

  const { ongoing, upcomingGroups, upcomingTotal, pastGroups, pastTotal, filteredCount } = useMemo(() => {
    const filtered = events.filter(ev => matchesFilter(ev, filters))
    const ong: EventItem[] = []
    const up: EventItem[] = []
    const pst: EventItem[] = []
    for (const ev of filtered) {
      const st = eventStatus(ev, nowMs)
      if (st === 'ongoing') ong.push(ev)
      else if (st === 'upcoming') up.push(ev)
      else pst.push(ev)
    }
    const sortedPast = pst
      .slice()
      .sort((a, b) => (parseMs(b.end || b.start) || 0) - (parseMs(a.end || a.start) || 0))
    const visiblePast = showAllPast ? sortedPast : sortedPast.slice(0, 12)

    return {
      ongoing: ong,
      upcomingGroups: groupByDay(up, false),
      upcomingTotal: up.length,
      pastGroups: groupByDay(visiblePast, true),
      pastTotal: pst.length,
      filteredCount: filtered.length,
    }
  }, [events, filters, nowMs, showAllPast])

  const hasActiveFilter = Object.values(filters).some(Boolean)
  const maxTopicCount = topicCounts[0]?.[1] || 1
  const maxSourceCount = sourceCounts[0]?.[1] || 1

  const scrollToSection = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  return (
    <div className="space-y-6">
      {/* Hero */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-[1.55fr_1fr]">
        <div className="relative flex flex-col justify-between gap-4 overflow-hidden rounded-2xl border border-slate-200/90 bg-gradient-to-br from-white via-teal-50/45 to-indigo-50/45 p-6 sm:flex-row sm:items-center sm:p-8 dark:border-white/[0.08] dark:from-[#121826] dark:via-[#101826] dark:to-[#0f1320]">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-teal-500/25 bg-teal-500/10 px-3 py-1 text-xs font-semibold text-teal-700 dark:text-teal-300">
              <Sparkles className="h-3.5 w-3.5" />
              Bengaluru Tech &amp; Hackathon Radar
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl dark:text-slate-50">
              Hackathons &amp; Tech Events in Bangalore
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed text-slate-600 sm:text-base dark:text-slate-300/90">
              Tracking <span className="font-semibold text-slate-900 dark:text-white">{active.length}</span> active
              &amp; upcoming Bangalore and online tech events (
              <span className="font-semibold text-slate-900 dark:text-white">{hacks.length}</span> hackathons,{' '}
              <span className="font-semibold text-amber-700 dark:text-amber-300">{offices.length}</span> big-tech office
              visits)
              {totalPrize > 0 && (
                <>
                  {' '}
                  with{' '}
                  <span className="font-semibold text-emerald-700 dark:text-emerald-300">
                    {fmtCompactInr(totalPrize)}
                  </span>{' '}
                  in combined prizes
                </>
              )}
              {topTopics.length > 0 ? ` across ${topTopics.join(', ')}.` : '.'}
            </p>
          </div>
          <RadarPulse activeCount={active.length} officeCount={offices.length} hackathonCount={hacks.length} />
        </div>

        <aside className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200/90 bg-white p-6 dark:border-white/[0.08] dark:bg-[#111520]">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/12 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
              <Send className="h-3 w-3" />
              Free · Real-time Telegram Alerts
            </span>
            <h2 className="mt-3 text-lg font-bold text-slate-900 dark:text-slate-50">Never miss a Bangalore drop</h2>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
              Instant Telegram alerts for big-tech office visits, ₹1L+ hackathons, internship offers, and filling-fast
              events — plus a 09:00 IST daily digest.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <a
              href={`https://github.com/${repository}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-teal-500 sm:text-sm"
            >
              Setup Telegram Bot
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
            <button
              type="button"
              onClick={onOpenDatabase}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-100 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08] sm:text-sm"
            >
              Open Database
            </button>
            <a
              href="./feed.xml"
              target="_blank"
              rel="noopener noreferrer"
              title="Subscribe via RSS 2.0"
              className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-700 transition-colors hover:bg-amber-500/20 dark:text-amber-300 sm:text-sm"
            >
              <Rss className="h-3.5 w-3.5" />
              RSS
            </a>
          </div>
        </aside>
      </section>

      {/* Interactive Metric Quick-Filter Tiles */}
      <section className="grid grid-cols-2 gap-3.5 lg:grid-cols-4" aria-label="Bangalore event metrics">
        <button
          type="button"
          onClick={() => onChangeFilters(INITIAL_FILTERS)}
          className={`cursor-pointer rounded-2xl border p-4 text-left transition-all ${
            !hasActiveFilter
              ? 'border-teal-500/45 bg-white ring-1 ring-teal-500/20 dark:border-teal-400/35 dark:bg-[#111520]'
              : 'border-slate-200/80 bg-white hover:border-teal-500/35 dark:border-white/[0.08] dark:bg-[#111520] dark:hover:border-teal-400/30'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>Active &amp; Upcoming</span>
            <Calendar className="h-4 w-4 text-teal-500" />
          </div>
          <strong className="mt-2 block text-2xl font-bold tabular-nums text-slate-900 dark:text-slate-50">
            {active.length}
          </strong>
          <small className="text-xs text-slate-500 dark:text-slate-400">
            {hacks.length} hackathons · {Math.max(0, events.length - active.length)} past
          </small>
        </button>

        <button
          type="button"
          onClick={() =>
            onChangeFilters(prev => ({ ...prev, type: prev.type === 'hackathon' ? '' : 'hackathon' }))
          }
          className={`cursor-pointer rounded-2xl border p-4 text-left transition-all ${
            filters.type === 'hackathon'
              ? 'border-emerald-500/50 bg-emerald-500/[0.05] ring-1 ring-emerald-500/25 dark:border-emerald-400/45 dark:bg-emerald-500/[0.07]'
              : 'border-slate-200/80 bg-white hover:border-emerald-500/35 dark:border-white/[0.08] dark:bg-[#111520] dark:hover:border-emerald-400/30'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>Hackathon Prizes</span>
            <Trophy className="h-4 w-4 text-emerald-500" />
          </div>
          <strong className="mt-2 block text-2xl font-bold tabular-nums text-slate-900 dark:text-slate-50">
            {totalPrize ? fmtCompactInr(totalPrize) : `${hacks.length} hacks`}
          </strong>
          <small className="text-xs text-slate-500 dark:text-slate-400">
            {avgPrize ? `Avg ${fmtCompactInr(avgPrize)} · Click to filter` : 'Click to filter hackathons'}
          </small>
        </button>

        <button
          type="button"
          onClick={() => onChangeFilters(prev => ({ ...prev, type: prev.type === 'office' ? '' : 'office' }))}
          className={`cursor-pointer rounded-2xl border border-t-2 p-4 text-left transition-all ${
            filters.type === 'office'
              ? 'border-amber-500/60 border-t-amber-500 bg-amber-500/[0.08] ring-1 ring-amber-500/30 dark:border-amber-400/50 dark:border-t-amber-400 dark:bg-amber-500/[0.08]'
              : 'border-amber-500/30 border-t-amber-500 bg-white hover:border-amber-500/55 dark:border-amber-400/25 dark:border-t-amber-400 dark:bg-[#111520]'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>Office Visits</span>
            <Building2 className="h-4 w-4 text-amber-500" />
          </div>
          <strong className="mt-2 block text-2xl font-bold tabular-nums text-slate-900 dark:text-slate-50">
            {offices.length}
          </strong>
          <small className="text-xs text-slate-500 dark:text-slate-400">Big-tech venues · Click to filter</small>
        </button>

        <button
          type="button"
          onClick={() => setShowInsights(prev => !prev)}
          className={`cursor-pointer rounded-2xl border p-4 text-left transition-all ${
            showInsights
              ? 'border-indigo-500/40 bg-white ring-1 ring-indigo-500/15 dark:border-indigo-400/30 dark:bg-[#111520]'
              : 'border-slate-200/80 bg-white hover:border-indigo-500/35 dark:border-white/[0.08] dark:bg-[#111520]'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>{orgCount > 0 ? 'Organizers Tracked' : 'Platforms & Pulse'}</span>
            {orgCount > 0 ? (
              <Users className="h-4 w-4 text-indigo-400" />
            ) : (
              <BarChart3 className="h-4 w-4 text-indigo-400" />
            )}
          </div>
          <strong className="mt-2 block text-2xl font-bold tabular-nums text-slate-900 dark:text-slate-50">
            {orgCount > 0 ? orgCount : sourceCounts.length}
          </strong>
          <small className="text-xs text-slate-500 dark:text-slate-400">
            {showInsights ? 'Hide visual breakdown' : 'Show visual breakdown'}
          </small>
        </button>
      </section>

      {/* Interactive Ecosystem Breakdown Charts */}
      {showInsights && (topicCounts.length > 0 || sourceCounts.length > 0) && (
        <section
          className="grid grid-cols-1 gap-4 rounded-2xl border border-slate-200/80 bg-white p-4 lg:grid-cols-2 dark:border-white/[0.08] dark:bg-[#111520]"
          aria-label="Ecosystem breakdown"
        >
          <div className="space-y-2.5">
            <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              <span>Trending Topics (click to filter)</span>
              {filters.topic && (
                <button
                  type="button"
                  onClick={() => onChangeFilters(prev => ({ ...prev, topic: '' }))}
                  className="cursor-pointer text-[11px] font-medium text-teal-600 hover:underline dark:text-teal-300"
                >
                  Clear topic
                </button>
              )}
            </div>
            <div className="space-y-2">
              {topicCounts.slice(0, 5).map(([topic, count]) => {
                const activeBar = filters.topic === topic
                const pct = Math.max(8, Math.round((count / maxTopicCount) * 100))
                return (
                  <button
                    key={topic}
                    type="button"
                    onClick={() =>
                      onChangeFilters(prev => ({ ...prev, topic: prev.topic === topic ? '' : topic }))
                    }
                    className={`group flex w-full cursor-pointer items-center gap-3 rounded-lg px-2 py-1 text-left transition-colors ${
                      activeBar ? 'bg-teal-500/12' : 'hover:bg-slate-50 dark:hover:bg-white/[0.03]'
                    }`}
                  >
                    <span className="w-36 shrink-0 truncate text-xs font-medium text-slate-700 dark:text-slate-300">
                      {topic}
                    </span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100 dark:bg-white/[0.06]">
                      <div
                        className={`h-full rounded-full transition-all duration-300 ${
                          activeBar ? 'bg-teal-400' : 'bg-teal-500/75 group-hover:bg-teal-400'
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <span className="w-8 text-right text-xs font-semibold tabular-nums text-slate-500 dark:text-slate-400">
                      {count}
                    </span>
                  </button>
                )
              })}
            </div>
          </div>

          <div className="space-y-2.5">
            <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              <span>Active Listings by Source</span>
              {filters.source && (
                <button
                  type="button"
                  onClick={() => onChangeFilters(prev => ({ ...prev, source: '' }))}
                  className="cursor-pointer text-[11px] font-medium text-teal-600 hover:underline dark:text-teal-300"
                >
                  Clear source
                </button>
              )}
            </div>
            <div className="space-y-2">
              {sourceCounts.slice(0, 5).map(([source, count]) => {
                const activeBar = filters.source === source
                const pct = Math.max(8, Math.round((count / maxSourceCount) * 100))
                const style = SOURCE_STYLE[source] ?? SOURCE_STYLE.googlealerts
                return (
                  <button
                    key={source}
                    type="button"
                    onClick={() =>
                      onChangeFilters(prev => ({ ...prev, source: prev.source === source ? '' : source }))
                    }
                    className={`group flex w-full cursor-pointer items-center gap-3 rounded-lg px-2 py-1 text-left transition-colors ${
                      activeBar ? 'bg-indigo-500/12' : 'hover:bg-slate-50 dark:hover:bg-white/[0.03]'
                    }`}
                  >
                    <span className="w-28 shrink-0 truncate text-xs font-medium text-slate-700 dark:text-slate-300">
                      {SOURCE_LABELS[source] || source}
                    </span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100 dark:bg-white/[0.06]">
                      <div
                        className={`h-full rounded-full transition-all duration-300 ${style.bar} opacity-80 group-hover:opacity-100`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <span className="w-8 text-right text-xs font-semibold tabular-nums text-slate-500 dark:text-slate-400">
                      {count}
                    </span>
                  </button>
                )
              })}
            </div>
          </div>
        </section>
      )}

      {/* Filters */}
      <section
        className="space-y-3.5 rounded-2xl border border-slate-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-[#111520]"
        aria-label="Filter events"
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[240px] flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={filters.q}
              onChange={e => onChangeFilters(prev => ({ ...prev, q: e.target.value }))}
              placeholder="Search title, organizer, venue, topic, source…"
              aria-label="Search events"
              className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pr-3 pl-9 text-sm text-slate-900 placeholder-slate-400 outline-none transition-colors focus:border-teal-500 focus:bg-white dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-slate-100 dark:placeholder-slate-500 dark:focus:border-teal-400/60 dark:focus:bg-[#161b28]"
            />
          </div>

          <select
            aria-label="Filter by source"
            value={filters.source}
            onChange={e => onChangeFilters(prev => ({ ...prev, source: e.target.value }))}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 outline-none focus:border-teal-500 dark:border-white/[0.08] dark:bg-[#161b28] dark:text-slate-200"
          >
            <option value="">All sources</option>
            {sourceList.map(s => (
              <option key={s} value={s}>
                {SOURCE_LABELS[s] || s}
              </option>
            ))}
          </select>

          {areaList.length > 0 && (
            <select
              aria-label="Filter by Bangalore area"
              value={filters.area}
              onChange={e => onChangeFilters(prev => ({ ...prev, area: e.target.value }))}
              className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 outline-none focus:border-teal-500 dark:border-white/[0.08] dark:bg-[#161b28] dark:text-slate-200"
            >
              <option value="">All Bangalore areas</option>
              {areaList.map(a => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          )}

          <select
            aria-label="Filter by team size"
            value={filters.team}
            onChange={e => onChangeFilters(prev => ({ ...prev, team: e.target.value }))}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 outline-none focus:border-teal-500 dark:border-white/[0.08] dark:bg-[#161b28] dark:text-slate-200"
          >
            <option value="">Any team size</option>
            <option value="1">Solo allowed (1)</option>
            <option value="2">Team ≤ 2</option>
            <option value="4">Team ≤ 4</option>
          </select>

          {hasActiveFilter && (
            <button
              type="button"
              onClick={() => onChangeFilters(INITIAL_FILTERS)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300 dark:hover:bg-white/[0.08]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2.5">
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Event format">
              {[
                { id: '', label: 'All formats' },
                { id: 'offline', label: 'In Person' },
                { id: 'hybrid', label: 'Hybrid' },
                { id: 'online', label: 'Online' },
              ].map(item => (
                <button
                  key={item.id || 'all'}
                  type="button"
                  onClick={() => onChangeFilters(prev => ({ ...prev, mode: item.id }))}
                  className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                    filters.mode === item.id
                      ? 'bg-teal-600 text-white dark:bg-teal-500/25 dark:text-teal-200 dark:ring-1 dark:ring-teal-400/40'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200/80 dark:bg-white/[0.05] dark:text-slate-400 dark:hover:bg-white/[0.09] dark:hover:text-slate-200'
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Event type">
              {[
                { id: '', label: 'All types' },
                { id: 'hackathon', label: '🏆 Hackathons' },
                { id: 'office', label: '🏢 Office Visits' },
                { id: 'meetup', label: '🤝 Meetups & Talks' },
                { id: 'volunteer', label: '💼 Paid Volunteering' },
              ].map(item => (
                <button
                  key={item.id || 'all-type'}
                  type="button"
                  onClick={() => onChangeFilters(prev => ({ ...prev, type: item.id }))}
                  className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                    filters.type === item.id
                      ? 'bg-teal-600 text-white dark:bg-teal-500/25 dark:text-teal-200 dark:ring-1 dark:ring-teal-400/40'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200/80 dark:bg-white/[0.05] dark:text-slate-400 dark:hover:bg-white/[0.09] dark:hover:text-slate-200'
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-0.5 dark:border-white/[0.08] dark:bg-white/[0.03]" role="group" aria-label="Layout density">
            <button
              type="button"
              onClick={() => setCompact(false)}
              title="Cards Grid"
              className={`inline-flex cursor-pointer items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                !compact
                  ? 'bg-teal-600 text-white dark:bg-teal-500/25 dark:text-teal-200'
                  : 'text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              Grid
            </button>
            <button
              type="button"
              onClick={() => setCompact(true)}
              title="Compact List"
              className={`inline-flex cursor-pointer items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                compact
                  ? 'bg-teal-600 text-white dark:bg-teal-500/25 dark:text-teal-200'
                  : 'text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <List className="h-3.5 w-3.5" />
              List
            </button>
          </div>
        </div>

        {topicList.length > 0 && (
          <div className="flex flex-wrap gap-1.5 border-t border-slate-100 pt-3 dark:border-white/[0.06]" role="group" aria-label="Topics">
            <button
              type="button"
              onClick={() => onChangeFilters(prev => ({ ...prev, topic: '' }))}
              className={`cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                filters.topic === ''
                  ? 'bg-slate-900 text-white dark:bg-white/15 dark:text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70 dark:bg-white/[0.04] dark:text-slate-400 dark:hover:bg-white/[0.08]'
              }`}
            >
              All topics
            </button>
            {topicList.map(topic => (
              <button
                key={topic}
                type="button"
                onClick={() =>
                  onChangeFilters(prev => ({ ...prev, topic: prev.topic === topic ? '' : topic }))
                }
                className={`cursor-pointer rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                  filters.topic === topic
                    ? 'bg-slate-900 text-white dark:bg-teal-500/25 dark:text-teal-200 dark:ring-1 dark:ring-teal-400/35'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70 dark:bg-white/[0.04] dark:text-slate-400 dark:hover:bg-white/[0.08] dark:hover:text-slate-200'
                }`}
              >
                {topic}
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Quick Timeline Jump Bar */}
      {filteredCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-500 dark:text-slate-400">Jump to:</span>
            {ongoing.length > 0 && (
              <button
                type="button"
                onClick={() => scrollToSection('sec-ongoing')}
                className="cursor-pointer rounded-full border border-emerald-500/25 bg-emerald-500/10 px-3 py-1 font-semibold text-emerald-700 transition-colors hover:bg-emerald-500/20 dark:text-emerald-300"
              >
                Ongoing ({ongoing.length})
              </button>
            )}
            {upcomingTotal > 0 && (
              <button
                type="button"
                onClick={() => scrollToSection('sec-upcoming')}
                className="cursor-pointer rounded-full border border-sky-500/25 bg-sky-500/10 px-3 py-1 font-semibold text-sky-700 transition-colors hover:bg-sky-500/20 dark:text-sky-300"
              >
                Upcoming ({upcomingTotal})
              </button>
            )}
            {pastTotal > 0 && (
              <button
                type="button"
                onClick={() => scrollToSection('sec-past')}
                className="cursor-pointer rounded-full border border-slate-300/70 bg-slate-100 px-3 py-1 font-semibold text-slate-600 transition-colors hover:bg-slate-200 dark:border-white/10 dark:bg-white/[0.05] dark:text-slate-300"
              >
                Past ({pastTotal})
              </button>
            )}
          </div>
          <span className="tabular-nums text-slate-500 dark:text-slate-400">
            Showing {filteredCount} of {events.length} events
          </span>
        </div>
      )}

      {/* Timeline Results */}
      {filteredCount === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white/60 p-12 text-center text-sm text-slate-500 dark:border-white/10 dark:bg-white/[0.02] dark:text-slate-400">
          No events match these filters. Try clearing one or more filters.
        </div>
      ) : (
        <div className="space-y-10">
          {ongoing.length > 0 && (
            <section id="sec-ongoing" className="scroll-mt-20 space-y-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-200 pb-2.5 dark:border-white/[0.08]">
                <h2 className="flex items-center gap-2 text-xl font-bold text-slate-900 dark:text-slate-50">
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-emerald-400" />
                  Ongoing ({ongoing.length})
                </h2>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Happening or open for submissions now
                </span>
              </div>
              <div className={compact ? 'space-y-2.5' : 'grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3'}>
                {ongoing.map(ev => (
                  <EventCard
                    key={ev.id}
                    ev={ev}
                    nowMs={nowMs}
                    closingHours={closingHours}
                    saved={saved.has(ev.id)}
                    compact={compact}
                    activeTopic={filters.topic}
                    onToggleSave={onToggleSave}
                    onOpen={onOpen}
                    onSelectTopic={t => onChangeFilters(prev => ({ ...prev, topic: prev.topic === t ? '' : t }))}
                    onCopyLink={onCopyLink}
                  />
                ))}
              </div>
            </section>
          )}

          {upcomingGroups.length > 0 && (
            <section id="sec-upcoming" className="scroll-mt-20 space-y-6">
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-200 pb-2.5 dark:border-white/[0.08]">
                <h2 className="text-xl font-bold text-slate-900 dark:text-slate-50">
                  📅 Upcoming ({upcomingTotal})
                </h2>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Grouped by start / deadline date in IST
                </span>
              </div>
              <div className="space-y-6">
                {upcomingGroups.map(group => (
                  <div key={group.key} className="space-y-3">
                    <h3 className="text-sm font-semibold tracking-wide text-slate-500 dark:text-slate-400">
                      {group.label}
                    </h3>
                    <div className={compact ? 'space-y-2.5' : 'grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3'}>
                      {group.items.map(ev => (
                        <EventCard
                          key={ev.id}
                          ev={ev}
                          nowMs={nowMs}
                          closingHours={closingHours}
                          saved={saved.has(ev.id)}
                          compact={compact}
                          activeTopic={filters.topic}
                          onToggleSave={onToggleSave}
                          onOpen={onOpen}
                          onSelectTopic={t => onChangeFilters(prev => ({ ...prev, topic: prev.topic === t ? '' : t }))}
                          onCopyLink={onCopyLink}
                        />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {pastTotal > 0 && (
            <section id="sec-past" className="scroll-mt-20 space-y-6">
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-200 pb-2.5 dark:border-white/[0.08]">
                <h2 className="text-xl font-bold text-slate-900 dark:text-slate-50">
                  🕰️ Past events in Bangalore ({pastTotal})
                </h2>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Recently ended — many run again
                </span>
              </div>
              <div className="space-y-6">
                {pastGroups.map(group => (
                  <div key={group.key} className="space-y-3">
                    <h3 className="text-sm font-semibold tracking-wide text-slate-500 dark:text-slate-400">
                      {group.label}
                    </h3>
                    <div className={compact ? 'space-y-2.5' : 'grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3'}>
                      {group.items.map(ev => (
                        <EventCard
                          key={ev.id}
                          ev={ev}
                          nowMs={nowMs}
                          closingHours={closingHours}
                          saved={saved.has(ev.id)}
                          compact={compact}
                          activeTopic={filters.topic}
                          onToggleSave={onToggleSave}
                          onOpen={onOpen}
                          onSelectTopic={t => onChangeFilters(prev => ({ ...prev, topic: prev.topic === t ? '' : t }))}
                          onCopyLink={onCopyLink}
                        />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
              {pastTotal > 12 && (
                <div>
                  <button
                    type="button"
                    onClick={() => setShowAllPast(prev => !prev)}
                    className="cursor-pointer rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300 dark:hover:bg-white/[0.08]"
                  >
                    {showAllPast ? 'Show fewer past events' : `Show all ${pastTotal} past events`}
                  </button>
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  )
}
