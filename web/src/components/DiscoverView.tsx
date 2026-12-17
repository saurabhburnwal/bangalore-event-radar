import { useMemo, useState } from 'react'
import { ArrowRight, Circle, CircleCheck, LayoutGrid, List, MoreHorizontal, RotateCcw } from 'lucide-react'
import { SOURCE_LABELS, compareDiscover, eventStatus, groupDiscoverByDay, isClosingSoon, parseMs } from '../lib/format'
import type { DiscoverFilters, EventItem, GigLead } from '../types'
import { EventCard } from './EventCard'
import { GigLeads } from './GigLeads'
import { InsightsPanel } from './InsightsPanel'
import { FilterSelect, Popover, SearchField } from './ui'

interface DiscoverViewProps {
  events: EventItem[]
  gigs?: GigLead[]
  closingHours: number
  saved: Set<string>
  filters: DiscoverFilters
  onChangeFilters: (next: DiscoverFilters | ((prev: DiscoverFilters) => DiscoverFilters)) => void
  onToggleSave: (id: string) => void
  onOpen: (ev: EventItem) => void
  onOpenPalette: () => void
}

const INITIAL_FILTERS: DiscoverFilters = {
  q: '',
  mode: '',
  type: '',
  topic: '',
  source: '',
  team: '',
  area: '',
  deadline: '',
  when: '',
}

const DAY_MS = 86400000
const PAST_PREVIEW = 12

const CATEGORIES: { id: string; label: string; matches: (ev: EventItem) => boolean }[] = [
  { id: '', label: 'All', matches: () => true },
  { id: 'hackathon', label: 'Hackathons', matches: ev => ev.kind === 'hackathon' },
  { id: 'meetup', label: 'Meetups', matches: ev => ev.kind !== 'hackathon' && ev.kind !== 'volunteer' && !ev.office },
  { id: 'office', label: 'Office visits', matches: ev => ev.office },
  { id: 'volunteer', label: 'Paid gigs', matches: ev => ev.kind === 'volunteer' },
]

const MODES = [
  { id: 'offline', label: 'Offline', other: 'online' },
  { id: 'online', label: 'Online', other: 'offline' },
]

function matchesFilter(ev: EventItem, f: DiscoverFilters, nowMs: number, closingHours: number): boolean {
  if (f.mode === 'offline' && ev.mode === 'online') return false
  if (f.mode === 'online' && ev.mode !== 'online' && ev.mode !== 'hybrid') return false
  if (f.source && !(ev.sources || [ev.source]).includes(f.source)) return false
  if (f.topic && !(ev.topics || []).includes(f.topic)) return false
  if (f.area && ev.area !== f.area) return false
  if (f.team) {
    const maxTeam = Number(f.team)
    if (ev.team_min && ev.team_min > maxTeam) return false
  }
  if (f.deadline) {
    const dl = parseMs(ev.reg_deadline)
    if (dl === null || dl <= nowMs) return false
    if (f.deadline === 'soon' && !isClosingSoon(ev, nowMs, closingHours)) return false
    if (f.deadline === 'week' && dl > nowMs + 7 * DAY_MS) return false
  }
  if (f.when) {
    const horizon = nowMs + (f.when === 'week' ? 7 : 30) * DAY_MS
    const first = parseMs(ev.start || ev.reg_deadline || ev.end)
    const last = parseMs(ev.end) ?? first
    // Undated listings never match; running events count until they end.
    if (first === null || last === null || first > horizon || last < nowMs) return false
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

const TOOLBAR_SELECT =
  'min-w-0 [&>select]:w-full max-sm:[&>select]:pl-1.5 max-sm:[&>select]:pr-5 max-sm:[&>select]:text-xs max-sm:[&>svg]:right-1'

const GRID = 'grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3'

export function DiscoverView({
  events,
  gigs = [],
  closingHours,
  saved,
  filters,
  onChangeFilters,
  onToggleSave,
  onOpen,
  onOpenPalette,
}: DiscoverViewProps) {
  const [showPast, setShowPast] = useState(false)
  const [showAllPast, setShowAllPast] = useState(false)
  const [showInsights, setShowInsights] = useState(false)
  const [compact, setCompact] = useState(false)
  const nowMs = Date.now()

  const set = (patch: Partial<DiscoverFilters>) => onChangeFilters(prev => ({ ...prev, ...patch }))

  const insights = useMemo(() => {
    const act = events.filter(ev => eventStatus(ev, nowMs) !== 'past')
    const prizes = act.map(ev => ev.prize_inr || 0).filter(p => p > 0)
    const total = prizes.reduce((a, b) => a + b, 0)
    const orgs = new Set(act.map(ev => ev.host || ev.org).filter(Boolean))
    const tCounts = new Map<string, number>()
    const sCounts = new Map<string, number>()
    const areas = new Set<string>()
    const sources = new Set<string>()
    for (const ev of events) {
      if (ev.area) areas.add(ev.area)
      for (const s of ev.sources || [ev.source]) if (s) sources.add(s)
    }
    for (const ev of act) {
      sCounts.set(ev.source, (sCounts.get(ev.source) || 0) + 1)
      for (const t of ev.topics || []) tCounts.set(t, (tCounts.get(t) || 0) + 1)
    }
    const byCount = (m: Map<string, number>) => [...m.entries()].sort((a, b) => b[1] - a[1])
    const topics = byCount(tCounts)
    return {
      stats: {
        active: act.length,
        hackathons: act.filter(ev => ev.kind === 'hackathon').length,
        offices: act.filter(ev => ev.office).length,
        totalPrize: total,
        avgPrize: prizes.length ? Math.round(total / prizes.length) : 0,
        organizers: orgs.size,
      },
      hasVolunteers: act.some(ev => ev.kind === 'volunteer'),
      topicCounts: topics,
      topicList: topics.map(x => x[0]),
      sourceCounts: byCount(sCounts),
      sourceList: [...sources].sort(),
      areaList: [...areas].sort(),
    }
  }, [events, nowMs])

  const category = CATEGORIES.find(c => c.id === filters.type) ?? CATEGORIES[0]
  const mode = MODES.find(m => m.id === filters.mode)
  const { counts, ongoing, upcomingGroups, upcomingTotal, pastGroups, pastTotal, liveCount } = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const c of CATEGORIES) counts[c.id] = 0
    const ong: EventItem[] = []
    const up: EventItem[] = []
    const pst: EventItem[] = []
    for (const ev of events) {
      if (!matchesFilter(ev, filters, nowMs, closingHours)) continue
      const st = eventStatus(ev, nowMs)
      // Count live matches before applying the selected category.
      if (st !== 'past') {
        for (const c of CATEGORIES) if (c.matches(ev)) counts[c.id]++
      }
      if (!category.matches(ev)) continue
      if (st === 'ongoing') ong.push(ev)
      else if (st === 'upcoming') up.push(ev)
      else pst.push(ev)
    }
    ong.sort(compareDiscover)
    const sortedPast = pst
      .slice()
      .sort((a, b) => (parseMs(b.end || b.start) || 0) - (parseMs(a.end || a.start) || 0))
    return {
      counts,
      ongoing: ong,
      upcomingGroups: groupDiscoverByDay(up, false),
      upcomingTotal: up.length,
      pastGroups: groupDiscoverByDay(showAllPast ? sortedPast : sortedPast.slice(0, PAST_PREVIEW), true),
      pastTotal: pst.length,
      liveCount: ong.length + up.length,
    }
  }, [events, filters, category, nowMs, closingHours, showAllPast])

  const hasActiveFilter = Object.values(filters).some(Boolean)
  const query = filters.q.trim().toLowerCase()
  // In-person leads have only a title, so they cannot match the other metadata filters.
  const moreActive = [filters.source, filters.area, filters.team, filters.topic].filter(Boolean).length
  const hideLeads = filters.mode === 'online' || moreActive > 0 || filters.deadline || filters.when
  const matchingGigs = hideLeads ? [] : gigs.filter(gig => gig.title.toLowerCase().includes(query))
  const showPaidGigs = gigs.length > 0 || insights.hasVolunteers

  const renderCards = (items: EventItem[]) => (
    <div className={compact ? 'space-y-2.5' : GRID}>
      {items.map(ev => (
        <EventCard
          key={ev.id}
          ev={ev}
          nowMs={nowMs}
          closingHours={closingHours}
          saved={saved.has(ev.id)}
          compact={compact}
          onToggleSave={onToggleSave}
          onOpen={onOpen}
        />
      ))}
    </div>
  )

  const heading = (text: string, count: number) => (
    <h2 className="mb-3 flex items-baseline gap-2 border-b border-line pb-2 text-sm font-semibold">
      {text}
      <span className="font-normal text-muted">{count}</span>
    </h2>
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <h1 className="text-[2rem] font-bold leading-tight tracking-tight">Upcoming events</h1>
          <p className="mt-1 text-base text-muted">
            Hackathons, office visits, meetups, paid gigs and more in Bengaluru.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowInsights(v => !v)}
          aria-expanded={showInsights}
          className="inline-flex items-center gap-2 rounded-md px-2 py-1 text-[15px] font-medium hover:text-accent"
        >
          Insights
          <ArrowRight className={`h-4 w-4 transition-transform ${showInsights ? 'rotate-90' : ''}`} aria-hidden />
        </button>
      </div>

      {showInsights && (
        <InsightsPanel
          stats={insights.stats}
          topicCounts={insights.topicCounts}
          sourceCounts={insights.sourceCounts}
          activeTopic={filters.topic}
          activeSource={filters.source}
          onToggleTopic={t => set({ topic: filters.topic === t ? '' : t })}
          onToggleSource={s => set({ source: filters.source === s ? '' : s })}
          onClose={() => setShowInsights(false)}
        />
      )}

      <section aria-label="Filter events" className="space-y-4 rounded-xl border border-line bg-surface p-3 sm:p-4">
        <SearchField
          value={filters.q}
          onChange={q => set({ q })}
          placeholder="Search events, topics…"
          ariaLabel="Search events"
          onOpenPalette={onOpenPalette}
          className="w-full [&>input]:h-11"
        />
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Event type">
          {CATEGORIES.map(c => {
            if (c.id === 'volunteer' && !showPaidGigs) return null
            const selected = category.id === c.id
            const count = counts[c.id] + (c.id === 'volunteer' ? matchingGigs.length : 0)
            return (
              <button
                key={c.id}
                type="button"
                className="chip aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-canvas max-sm:gap-1 max-sm:px-1.5 max-sm:text-xs"
                aria-pressed={selected}
                onClick={() => set({ type: selected ? '' : c.id })}
              >
                {c.label}
                <span className="count min-w-[3ch]">{count}</span>
              </button>
            )
          })}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex gap-2" role="group" aria-label="Participation modes">
            {MODES.map(m => {
              const pressed = !mode || mode.id === m.id
              const locked = mode?.id === m.id
              const Icon = pressed ? CircleCheck : Circle
              return (
                <button
                  key={m.id}
                  type="button"
                  aria-pressed={pressed}
                  aria-disabled={locked}
                  title={locked ? 'At least one participation mode must stay on' : undefined}
                  onClick={() => {
                    if (!locked) set({ mode: pressed ? m.other : '' })
                  }}
                  className="ctl h-11 rounded-lg text-sm aria-disabled:cursor-not-allowed aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-accent"
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden />
                  {m.label}
                </button>
              )
            })}
          </div>
          <div className="ml-auto grid w-80 max-w-full grid-cols-[1.25fr_1fr_auto] items-center gap-1 sm:w-[24.5rem] sm:gap-2">
            <FilterSelect
              label="Deadline"
              className={TOOLBAR_SELECT}
              value={filters.deadline}
              onChange={deadline => set({ deadline })}
              options={[
                { value: 'soon', label: `Closing in ${closingHours}h` },
                { value: 'week', label: 'Closing this week' },
              ]}
            />
            <FilterSelect
              label="Date"
              className={TOOLBAR_SELECT}
              value={filters.when}
              onChange={when => set({ when })}
              options={[
                { value: 'week', label: 'Next 7 days' },
                { value: 'month', label: 'Next 30 days' },
              ]}
            />
            <Popover
              label="More filters"
              renderTrigger={({ open, toggle }) => (
                <button type="button" onClick={toggle} aria-expanded={open} className="ctl max-sm:gap-1 max-sm:px-1.5 max-sm:text-xs">
                  More
                  {moreActive > 0 ? (
                    <span className="grid size-4 place-items-center rounded-full bg-accent text-[10px] font-semibold leading-none text-on-accent">
                      {moreActive}
                    </span>
                  ) : (
                    <MoreHorizontal className="h-4 w-4" aria-hidden />
                  )}
                </button>
              )}
              width="w-[22rem]"
            >
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <FilterSelect
                    label="Source"
                    emptyLabel="All sources"
                    value={filters.source}
                    onChange={source => set({ source })}
                    options={insights.sourceList.map(s => ({ value: s, label: SOURCE_LABELS[s] || s }))}
                    className="[&>select]:w-full"
                  />
                  {insights.areaList.length > 0 && (
                    <FilterSelect
                      label="Area"
                      emptyLabel="All areas"
                      value={filters.area}
                      onChange={area => set({ area })}
                      options={insights.areaList.map(a => ({ value: a, label: a }))}
                      className="[&>select]:w-full"
                    />
                  )}
                  <FilterSelect
                    label="Team size"
                    emptyLabel="Any team size"
                    value={filters.team}
                    onChange={team => set({ team })}
                    options={[
                      { value: '1', label: 'Solo allowed (1)' },
                      { value: '2', label: 'Team up to 2' },
                      { value: '4', label: 'Team up to 4' },
                    ]}
                    className="[&>select]:w-full"
                  />
                </div>
                {insights.topicList.length > 0 && (
                  <div>
                    <p className="eyebrow mb-2">Topics</p>
                    <div className="flex max-h-44 flex-wrap gap-1.5 overflow-y-auto" role="group" aria-label="Topics">
                      {insights.topicList.map(topic => (
                        <button
                          key={topic}
                          type="button"
                          aria-pressed={filters.topic === topic}
                          onClick={() => set({ topic: filters.topic === topic ? '' : topic })}
                          className="chip h-7 border-line text-xs"
                        >
                          {topic}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </Popover>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4 text-sm text-muted">
          <span className="tabular-nums">
            {category.label} · {mode ? `${mode.label} only` : 'All participation modes'} ·{' '}
            {liveCount} {liveCount === 1 ? 'event' : 'events'}
            {pastTotal > 0 && !showPast && (
              <>
                {' · '}
                <button type="button" onClick={() => setShowPast(true)} className="underline underline-offset-2 hover:text-ink">
                  {pastTotal} past
                </button>
              </>
            )}
          </span>
          <div className="ml-auto flex items-center gap-2">
            {hasActiveFilter && (
              <button type="button" onClick={() => onChangeFilters(INITIAL_FILTERS)} className="ctl border-transparent bg-transparent">
                <RotateCcw className="h-3.5 w-3.5" aria-hidden />
                Reset
              </button>
            )}
            <div className="inline-flex rounded-lg border border-line p-0.5" role="group" aria-label="Layout">
              <button
                type="button"
                onClick={() => setCompact(false)}
                aria-pressed={!compact}
                aria-label="Grid layout"
                title="Grid"
                className="rounded-md p-1.5 aria-pressed:bg-ink/10 aria-pressed:text-ink"
              >
                <LayoutGrid className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCompact(true)}
                aria-pressed={compact}
                aria-label="List layout"
                title="List"
                className="rounded-md p-1.5 aria-pressed:bg-ink/10 aria-pressed:text-ink"
              >
                <List className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </section>

      {(!filters.type || filters.type === 'volunteer') && matchingGigs.length > 0 && (
        <GigLeads gigs={matchingGigs} />
      )}

      {liveCount === 0 && !(showPast && pastTotal > 0) && !(filters.type === 'volunteer' && matchingGigs.length > 0) ? (
        <div className="rounded-xl border border-dashed border-line p-12 text-center text-sm text-muted">
          No events match these filters.{' '}
          {hasActiveFilter && (
            <button type="button" onClick={() => onChangeFilters(INITIAL_FILTERS)} className="font-medium text-ink underline underline-offset-2">
              Clear filters
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-10">
          {ongoing.length > 0 && (
            <section aria-label="Happening now">
              {heading('Happening now', ongoing.length)}
              {renderCards(ongoing)}
            </section>
          )}

          {upcomingTotal > 0 && (
            <section aria-label="Upcoming" className="space-y-8">
              {upcomingGroups.map(group => (
                <div key={group.key}>
                  {heading(group.label, group.items.length)}
                  {renderCards(group.items)}
                </div>
              ))}
            </section>
          )}

          {showPast && pastTotal > 0 && (
            <section aria-label="Past events" className="space-y-8">
              <div className="flex items-baseline justify-between border-b border-line pb-2">
                <h2 className="text-base font-semibold">
                  Past events <span className="font-normal text-muted">{pastTotal}</span>
                </h2>
                <button type="button" onClick={() => setShowPast(false)} className="text-sm text-muted hover:text-ink">
                  Hide
                </button>
              </div>
              {pastGroups.map(group => (
                <div key={group.key}>
                  {heading(group.label, group.items.length)}
                  {renderCards(group.items)}
                </div>
              ))}
              {pastTotal > PAST_PREVIEW && (
                <button type="button" className="ctl" onClick={() => setShowAllPast(v => !v)}>
                  {showAllPast ? 'Show fewer past events' : `Show all ${pastTotal} past events`}
                </button>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  )
}
