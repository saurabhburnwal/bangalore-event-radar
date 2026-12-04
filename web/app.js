import { metrics, stale } from './metrics.mjs'

const SOURCE_LABELS = {
  luma: 'Luma',
  unstop: 'Unstop',
  devfolio: 'Devfolio',
  devpost: 'Devpost',
  hackerearth: 'HackerEarth',
  meetup: 'Meetup',
  gdg: 'GDG',
  hasgeek: 'Hasgeek',
  hackbriven: 'Hackbriven',
  fossunited: 'FOSS United',
  reliefweb: 'ReliefWeb',
  googlealerts: 'Google Alerts',
}

const MODE_LABELS = { offline: 'In Person', hybrid: 'Hybrid', online: 'Online' }
const SAVED_KEY = 'radar.saved.v1'
const DEFAULT_REPO = 'saurabhburnwal/bangalore-event-radar'
const repository = location.hostname.endsWith('.github.io')
  ? `${location.hostname.split('.')[0]}/${location.pathname.split('/')[1]}`
  : DEFAULT_REPO

const el = id => document.getElementById(id)

const istDateTime = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  hour12: false, timeZone: 'Asia/Kolkata',
})
const istDayHeading = new Intl.DateTimeFormat('en-US', {
  weekday: 'long', month: 'long', day: 'numeric', year: 'numeric', timeZone: 'Asia/Kolkata',
})
const istDayKey = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'Asia/Kolkata',
})
const istShortDate = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata',
})

const state = {
  catalog: { events: [], stats: {}, usd_inr: 88, closing_soon_hours: 72 },
  status: null,
  view: 'discover',
  filters: { q: '', mode: '', type: '', topic: '', source: '', team: '' },
  showAllPast: false,
  db: { timeframe: 'active', mode: 'table', search: '', sort: 'date', asc: true },
  calMonth: new Date(),
  saved: loadSaved(),
  columns: [
    { key: 'source', label: 'Source', on: true },
    { key: 'title', label: 'Title', on: true },
    { key: 'mode', label: 'Format', on: true },
    { key: 'start', label: 'Start Date', on: true },
    { key: 'deadline', label: 'Deadline', on: true },
    { key: 'prize', label: 'Prize Pool', on: true },
    { key: 'team', label: 'Team Size', on: true },
    { key: 'where', label: 'Location / Host', on: true },
    { key: 'topics', label: 'Topics', on: false },
  ],
  activeModalId: null,
}

function loadSaved() {
  try {
    return new Set(JSON.parse(localStorage.getItem(SAVED_KEY) || '[]'))
  } catch {
    return new Set()
  }
}

function saveBookmarks() {
  try {
    localStorage.setItem(SAVED_KEY, JSON.stringify([...state.saved]))
  } catch {
    // ignore storage errors
  }
  el('saved-count').textContent = String(state.saved.size)
}

function toggleSaved(id) {
  if (state.saved.has(id)) state.saved.delete(id)
  else state.saved.add(id)
  saveBookmarks()
  renderAll()
  if (state.activeModalId === id) {
    el('modal-save').textContent = state.saved.has(id) ? '★ Saved' : '☆ Save'
  }
}

function safeUrl(url) {
  if (typeof url !== 'string') return ''
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'https:' ? parsed.href : ''
  } catch {
    return ''
  }
}

function fmtInr(n) {
  const num = Math.round(Number(n) || 0)
  if (!num) return ''
  const s = String(num)
  if (s.length <= 3) return `₹${s}`
  const head = s.slice(0, -3).replace(/(\d)(?=(\d\d)+$)/g, '$1,')
  return `₹${head},${s.slice(-3)}`
}

function fmtCompactInr(n) {
  const num = Number(n) || 0
  if (num >= 10000000) return `₹${(num / 10000000).toFixed(1)}Cr`
  if (num >= 100000) return `₹${(num / 100000).toFixed(1)}L`
  if (num >= 1000) return `₹${Math.round(num / 1000)}K`
  return fmtInr(num)
}

function fmtTeam(ev) {
  if (!ev.team_min && !ev.team_max) return ''
  if (ev.team_max === 1) return 'Solo only'
  if (!ev.team_max) return ev.team_min > 1 ? `Team ${ev.team_min}+` : 'Solo allowed'
  if (ev.team_min === ev.team_max) return `Team of ${ev.team_min}`
  return `Team ${ev.team_min}–${ev.team_max}`
}

function parseMs(iso) {
  if (!iso) return null
  const ms = Date.parse(iso)
  return Number.isFinite(ms) ? ms : null
}

function eventStatus(ev, nowMs) {
  if (ev.archived) return 'past'
  const start = parseMs(ev.start)
  const end = parseMs(ev.end)
  const deadline = parseMs(ev.reg_deadline)
  const endOrStart = end ?? start
  if (endOrStart !== null && endOrStart < nowMs) return 'past'
  if (start !== null && start <= nowMs && (end === null || end >= nowMs)) return 'ongoing'
  if (start === null && deadline !== null && deadline < nowMs) return 'past'
  return 'upcoming'
}

function isClosingSoon(ev, nowMs) {
  const dl = parseMs(ev.reg_deadline)
  const windowMs = (state.catalog.closing_soon_hours || 72) * 3600000
  return dl !== null && dl > nowMs && dl <= nowMs + windowMs
}

function fmtWhen(ev) {
  const s = parseMs(ev.start)
  const e = parseMs(ev.end)
  const dl = parseMs(ev.reg_deadline)
  if (s !== null && e !== null && istDayKey.format(s) !== istDayKey.format(e)) {
    return `${istShortDate.format(s)} – ${istShortDate.format(e)}`
  }
  if (s !== null) return `${istDateTime.format(s)} IST`
  if (dl !== null) return `Apply by ${istDateTime.format(dl)} IST`
  if (e !== null) return `Ends ${istShortDate.format(e)}`
  return 'Date TBA'
}

function node(tag, attrs = {}, ...children) {
  const elNode = document.createElement(tag)
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue
    if (k === 'className') elNode.className = v
    else if (k === 'onclick') elNode.addEventListener('click', v)
    else if (k.startsWith('data-')) elNode.setAttribute(k, String(v))
    else elNode.setAttribute(k, String(v))
  }
  for (const child of children) {
    if (child !== null && child !== undefined && child !== false) {
      elNode.append(typeof child === 'string' ? document.createTextNode(child) : child)
    }
  }
  return elNode
}

function matchesFilter(ev, f) {
  if (f.mode && ev.mode !== f.mode) return false
  if (f.source && !(ev.sources || [ev.source]).includes(f.source)) return false
  if (f.topic && !(ev.topics || []).includes(f.topic)) return false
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
      ev.title, ev.host, ev.org, ev.where, ev.city, ev.venue,
      ev.source, ...(ev.topics || []), ...(ev.reasons || []),
    ].join(' ').toLowerCase()
    if (!hay.includes(q)) return false
  }
  return true
}

function buildCard(ev, nowMs) {
  const status = eventStatus(ev, nowMs)
  const badges = [
    node('span', { className: `badge badge-${status}` },
      status === 'ongoing' ? 'Ongoing' : status === 'upcoming' ? 'Upcoming' : 'Past'),
    node('span', { className: 'badge badge-mode' }, MODE_LABELS[ev.mode] || ev.mode || 'Event'),
  ]
  if (ev.office) badges.push(node('span', { className: 'badge badge-office' }, '🏢 Office Visit'))
  if (ev.ppi) badges.push(node('span', { className: 'badge badge-ppi' }, 'Internship / PPO'))
  if (ev.filling) badges.push(node('span', { className: 'badge badge-filling' }, '⚡ Filling Fast'))
  if (ev.sold_out) badges.push(node('span', { className: 'badge' }, 'Waitlist'))
  if (status !== 'past' && isClosingSoon(ev, nowMs)) {
    badges.push(node('span', { className: 'badge badge-filling' }, '⏳ Closing Soon'))
  }

  const isSaved = state.saved.has(ev.id)
  const saveBtn = node('button', {
    className: `icon-btn ${isSaved ? 'saved' : ''}`,
    type: 'button',
    title: isSaved ? 'Remove from Saved' : 'Save event',
    onclick: e => { e.stopPropagation(); toggleSaved(ev.id) },
  }, isSaved ? '★' : '☆')

  const top = node('div', { className: 'card-top' },
    node('div', { className: 'badges' }, ...badges),
    saveBtn)

  const titleBtn = node('button', { type: 'button', onclick: () => openModal(ev) }, ev.title)
  const titleEl = node('h3', { className: 'card-title' }, titleBtn)

  const whereText = ev.where || (ev.mode === 'online' ? 'Online' : 'Bengaluru')
  const metaChildren = [
    node('div', { className: 'meta-row' },
      node('span', {}, `🗓 ${fmtWhen(ev)}`),
      ev.prize_inr > 0 ? node('span', { className: 'prize-tag' }, fmtInr(ev.prize_inr)) : null),
    node('div', { className: 'meta-row' },
      node('span', {}, `📍 ${whereText}`),
      ev.host ? node('span', {}, `· ${ev.host}`) : null),
  ]
  const teamLabel = fmtTeam(ev)
  if (teamLabel || ev.reg_deadline) {
    const dlMs = parseMs(ev.reg_deadline)
    metaChildren.push(node('div', { className: 'meta-row' },
      teamLabel ? node('span', {}, `👥 ${teamLabel}`) : null,
      dlMs !== null && status !== 'past' ? node('span', {}, `⏳ Closes ${istShortDate.format(dlMs)}`) : null))
  }

  const topics = (ev.topics || []).length
    ? node('div', { className: 'topics' }, ...ev.topics.map(t => node('span', { className: 'topic-pill' }, t)))
    : null

  const url = safeUrl(ev.url)
  const sourceLabel = (ev.sources || [ev.source]).map(s => SOURCE_LABELS[s] || s).join(' · ')
  const foot = node('div', { className: 'card-foot' },
    node('span', { className: 'source-tag' }, sourceLabel),
    url ? node('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, 'Listing ↗') : null)

  return node('article', { className: 'event-card' }, top, titleEl, node('div', { className: 'card-meta' }, ...metaChildren), topics, foot)
}

function renderHeroAndStats(nowMs) {
  const events = state.catalog.events || []
  const active = events.filter(ev => eventStatus(ev, nowMs) !== 'past')
  const hacks = active.filter(ev => ev.kind === 'hackathon')
  const offices = active.filter(ev => ev.office)
  const prizes = active.map(ev => ev.prize_inr || 0).filter(p => p > 0)
  const totalPrize = prizes.reduce((a, b) => a + b, 0)
  const avgPrize = prizes.length ? Math.round(totalPrize / prizes.length) : 0
  const orgs = new Set(active.map(ev => ev.host || ev.org).filter(Boolean))

  const topicCounts = new Map()
  for (const ev of active) {
    for (const t of ev.topics || []) topicCounts.set(t, (topicCounts.get(t) || 0) + 1)
  }
  const topTopics = [...topicCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3).map(x => x[0])

  el('hero-summary').textContent =
    `Tracking ${active.length} active & upcoming Bangalore and online tech events (${hacks.length} hackathons, ` +
    `${offices.length} big-tech office visits)` +
    (totalPrize ? ` with ${fmtCompactInr(totalPrize)} in combined prizes` : '') +
    (topTopics.length ? ` across ${topTopics.join(', ')}.` : '.')

  el('stat-active').textContent = String(active.length)
  el('stat-hackathons').textContent = `${hacks.length} hackathons · ${events.length - active.length} past`
  el('stat-prize').textContent = totalPrize ? fmtCompactInr(totalPrize) : '—'
  el('stat-avg-prize').textContent = avgPrize ? `Avg ${fmtCompactInr(avgPrize)} across ${prizes.length} events` : 'Prize pools listed'
  el('stat-offices').textContent = String(offices.length)
  el('stat-orgs').textContent = orgs.size ? String(orgs.size) : '—'

  el('repo-link').href = `https://github.com/${repository}`
  el('workflow-link').href = `https://github.com/${repository}/actions/workflows/poll.yml`
}

function populateFilterOptions(nowMs) {
  const events = state.catalog.events || []
  const sources = new Set()
  const topicCounts = new Map()
  for (const ev of events) {
    for (const s of ev.sources || [ev.source]) if (s) sources.add(s)
    if (eventStatus(ev, nowMs) !== 'past') {
      for (const t of ev.topics || []) topicCounts.set(t, (topicCounts.get(t) || 0) + 1)
    }
  }
  const srcSelect = el('source-filter')
  const prevSrc = state.filters.source
  srcSelect.replaceChildren(node('option', { value: '' }, 'All sources'),
    ...[...sources].sort().map(s => node('option', { value: s }, SOURCE_LABELS[s] || s)))
  srcSelect.value = prevSrc

  const sortedTopics = [...topicCounts.entries()].sort((a, b) => b[1] - a[1]).map(x => x[0])
  const topicWrap = el('topic-chips')
  topicWrap.replaceChildren(
    node('button', {
      className: `chip ${state.filters.topic === '' ? 'active' : ''}`,
      type: 'button',
      onclick: () => { state.filters.topic = ''; renderDiscover() },
    }, 'All topics'),
    ...sortedTopics.map(t => node('button', {
      className: `chip ${state.filters.topic === t ? 'active' : ''}`,
      type: 'button',
      onclick: () => { state.filters.topic = state.filters.topic === t ? '' : t; renderDiscover() },
    }, t))
  )
}

function groupByDay(items, desc = false) {
  const groups = new Map()
  for (const ev of items) {
    const ms = parseMs(ev.start || ev.reg_deadline || ev.end)
    const key = ms !== null ? istDayKey.format(ms) : 'tba'
    const label = ms !== null ? istDayHeading.format(ms) : 'Date TBA'
    if (!groups.has(key)) groups.set(key, { label, items: [] })
    groups.get(key).items.push(ev)
  }
  const entries = [...groups.entries()].sort((a, b) => {
    if (a[0] === 'tba') return 1
    if (b[0] === 'tba') return -1
    return desc ? b[0].localeCompare(a[0]) : a[0].localeCompare(b[0])
  })
  return entries.map(([, group]) => group)
}

function renderDiscover() {
  const nowMs = Date.now()
  populateFilterOptions(nowMs)
  const filtered = (state.catalog.events || []).filter(ev => matchesFilter(ev, state.filters))
  const ongoing = []
  const upcoming = []
  const past = []
  for (const ev of filtered) {
    const st = eventStatus(ev, nowMs)
    if (st === 'ongoing') ongoing.push(ev)
    else if (st === 'upcoming') upcoming.push(ev)
    else past.push(ev)
  }

  const container = el('discover-results')
  const sections = []

  if (!filtered.length) {
    container.replaceChildren(node('div', { className: 'empty-state' }, 'No events match these filters. Try clearing one or more filters.'))
    return
  }

  if (ongoing.length) {
    sections.push(node('section', { className: 'timeline-section' },
      node('div', { className: 'timeline-heading' },
        node('h2', {}, `🟢 Ongoing (${ongoing.length})`),
        node('span', { className: 'muted' }, 'Happening or open for submissions now')),
      node('div', { className: 'cards-grid' }, ...ongoing.map(ev => buildCard(ev, nowMs)))))
  }

  if (upcoming.length) {
    const upSec = node('section', { className: 'timeline-section' },
      node('div', { className: 'timeline-heading' },
        node('h2', {}, `📅 Upcoming (${upcoming.length})`),
        node('span', { className: 'muted' }, 'Grouped by start / deadline date in IST')))
    for (const group of groupByDay(upcoming, false)) {
      upSec.append(node('h3', { className: 'day-heading' }, group.label))
      upSec.append(node('div', { className: 'cards-grid' }, ...group.items.map(ev => buildCard(ev, nowMs))))
    }
    sections.push(upSec)
  }

  if (past.length) {
    const limit = state.showAllPast ? past.length : 12
    const visiblePast = past.slice().sort((a, b) => (parseMs(b.end || b.start) || 0) - (parseMs(a.end || a.start) || 0)).slice(0, limit)
    const pastSec = node('section', { className: 'timeline-section' },
      node('div', { className: 'timeline-heading' },
        node('h2', {}, `🕰️ Past events in Bangalore (${past.length})`),
        node('span', { className: 'muted' }, 'Recently ended — many run again')))
    for (const group of groupByDay(visiblePast, true)) {
      pastSec.append(node('h3', { className: 'day-heading' }, group.label))
      pastSec.append(node('div', { className: 'cards-grid' }, ...group.items.map(ev => buildCard(ev, nowMs))))
    }
    if (past.length > 12) {
      pastSec.append(node('div', { style: 'margin-top:1rem' },
        node('button', {
          className: 'btn btn-ghost btn-sm',
          type: 'button',
          onclick: () => { state.showAllPast = !state.showAllPast; renderDiscover() },
        }, state.showAllPast ? 'Show fewer past events' : `Show all ${past.length} past events`)))
    }
    sections.push(pastSec)
  }

  container.replaceChildren(...sections)
}

function dbFilteredRows() {
  const nowMs = Date.now()
  const weekMs = nowMs + 7 * 86400000
  const { timeframe, search, sort, asc } = state.db
  const rows = (state.catalog.events || []).filter(ev => {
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
  rows.sort((a, b) => {
    if (sort === 'prize') return dir * ((a.prize_inr || 0) - (b.prize_inr || 0))
    if (sort === 'score') return dir * ((a.score || 0) - (b.score || 0))
    if (sort === 'title') return dir * a.title.localeCompare(b.title)
    if (sort === 'deadline') {
      return dir * ((parseMs(a.reg_deadline) ?? Infinity) - (parseMs(b.reg_deadline) ?? Infinity))
    }
    return dir * ((parseMs(a.start || a.reg_deadline || a.end) ?? Infinity) - (parseMs(b.start || b.reg_deadline || b.end) ?? Infinity))
  })
  return rows
}

function renderDatabase() {
  const rows = dbFilteredRows()
  el('db-table-wrap').classList.toggle('hidden', state.db.mode !== 'table')
  el('db-calendar-wrap').classList.toggle('hidden', state.db.mode !== 'calendar')

  el('cols-list').replaceChildren(...state.columns.map(col => {
    const cb = node('input', { type: 'checkbox', checked: col.on })
    cb.addEventListener('change', () => { col.on = cb.checked; renderDatabase() })
    return node('label', {}, cb, col.label)
  }))

  if (state.db.mode === 'table') {
    const visibleCols = state.columns.filter(c => c.on)
    el('db-thead').replaceChildren(node('tr', {}, ...visibleCols.map(c => node('th', {}, c.label))))
    const trs = rows.map(ev => {
      const cells = visibleCols.map(col => {
        if (col.key === 'source') return node('td', {}, SOURCE_LABELS[ev.source] || ev.source)
        if (col.key === 'title') return node('td', {}, node('strong', {}, ev.title))
        if (col.key === 'mode') return node('td', {}, MODE_LABELS[ev.mode] || ev.mode)
        if (col.key === 'start') return node('td', {}, fmtWhen(ev))
        if (col.key === 'deadline') {
          const dl = parseMs(ev.reg_deadline)
          return node('td', {}, dl ? istShortDate.format(dl) : '—')
        }
        if (col.key === 'prize') return node('td', {}, ev.prize_inr ? fmtInr(ev.prize_inr) : '—')
        if (col.key === 'team') return node('td', {}, fmtTeam(ev) || '—')
        if (col.key === 'where') return node('td', {}, [ev.where, ev.host].filter(Boolean).join(' · ') || '—')
        if (col.key === 'topics') return node('td', {}, (ev.topics || []).join(', ') || '—')
        return node('td', {})
      })
      return node('tr', { onclick: () => openModal(ev) }, ...cells)
    })
    el('db-tbody').replaceChildren(...(trs.length ? trs : [
      node('tr', {}, node('td', { colspan: visibleCols.length, className: 'muted' }, 'No matching events.')),
    ]))
  } else {
    renderCalendar(rows)
  }
}

function renderCalendar(rows) {
  const year = state.calMonth.getFullYear()
  const month = state.calMonth.getMonth()
  el('cal-title').textContent = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' }).format(new Date(year, month, 1))
  const byDay = new Map()
  for (const ev of rows) {
    const ms = parseMs(ev.start || ev.reg_deadline)
    if (ms === null) continue
    const key = istDayKey.format(ms)
    if (!byDay.has(key)) byDay.set(key, [])
    byDay.get(key).push(ev)
  }

  const first = new Date(year, month, 1)
  const startDow = first.getDay()
  const gridStart = new Date(year, month, 1 - startDow)
  const todayKey = istDayKey.format(Date.now())
  const cells = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(d => node('div', { className: 'cal-dow' }, d))

  for (let i = 0; i < 42; i++) {
    const d = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i)
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
    const dayEvents = byDay.get(key) || []
    const cls = `cal-day${d.getMonth() !== month ? ' other-month' : ''}${key === todayKey ? ' today' : ''}`
    const chips = dayEvents.slice(0, 3).map(ev => node('button', {
      className: `cal-chip${ev.office ? ' office' : ev.kind === 'hackathon' ? ' hack' : ''}`,
      type: 'button',
      title: ev.title,
      onclick: () => openModal(ev),
    }, ev.title))
    if (dayEvents.length > 3) {
      chips.push(node('span', { className: 'muted', style: 'font-size:0.72rem' }, `+${dayEvents.length - 3} more`))
    }
    cells.push(node('div', { className: cls }, node('div', { className: 'cal-num' }, String(d.getDate())), ...chips))
  }
  el('cal-grid').replaceChildren(...cells)
}

function exportCsv() {
  const rows = dbFilteredRows()
  const headers = ['Title', 'Source', 'Type', 'Format', 'Start (IST)', 'Deadline (IST)', 'Prize INR', 'Team Size', 'Location', 'Host', 'Topics', 'URL']
  const esc = val => `"${String(val ?? '').replaceAll('"', '""')}"`
  const lines = [headers.map(esc).join(',')]
  for (const ev of rows) {
    lines.push([
      ev.title, SOURCE_LABELS[ev.source] || ev.source, ev.kind, MODE_LABELS[ev.mode] || ev.mode,
      fmtWhen(ev), ev.reg_deadline ? istDateTime.format(Date.parse(ev.reg_deadline)) : '',
      ev.prize_inr || '', fmtTeam(ev), ev.where || '', ev.host || '', (ev.topics || []).join('; '),
      safeUrl(ev.url),
    ].map(esc).join(','))
  }
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `bangalore-events-${istDayKey.format(Date.now())}.csv`
  a.click()
  URL.revokeObjectURL(a.href)
}

function renderSaved() {
  const nowMs = Date.now()
  const items = (state.catalog.events || []).filter(ev => state.saved.has(ev.id))
  const wrap = el('saved-results')
  if (!items.length) {
    wrap.replaceChildren(node('div', { className: 'empty-state' }, 'No saved events yet. Click ☆ on any event card to bookmark it.'))
    return
  }
  wrap.replaceChildren(node('div', { className: 'cards-grid' }, ...items.map(ev => buildCard(ev, nowMs))))
}

function renderStatus() {
  const data = state.status
  const now = Date.now()
  const last = data?.last_usable
  const pill = el('freshness-pill')
  if (last) {
    const label = stale(last, now)
    pill.textContent = `${label} · ${istShortDate.format(Date.parse(last))}`
    pill.className = `freshness-pill ${label.toLowerCase()}`
    el('status-last').textContent = `${label} · Last usable check ${istDateTime.format(Date.parse(last))} IST`
  } else {
    pill.textContent = 'Status unknown'
    pill.className = 'freshness-pill'
    el('status-last').textContent = 'Feed telemetry unavailable.'
  }

  const measured = data && data.started_at && Array.isArray(data.polls) ? metrics(data, now) : null
  el('status-coverage').textContent = measured?.hours ? `${Math.round((100 * measured.covered) / measured.hours)}%` : '—'
  el('status-windows').textContent = measured ? `${measured.covered} of ${measured.hours} completed hours in last 7 days` : 'Completed hours over last 7 days'
  const minutes = measured ? Math.floor(measured.gap / 60000) : 0
  el('status-gap').textContent = measured ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : '—'

  const rows = []
  for (const [key, row] of Object.entries(data?.sources ?? {})) {
    const fresh = stale(row.last_usable, now)
    rows.push(node('tr', {},
      node('td', {}, SOURCE_LABELS[key] || key),
      node('td', { 'data-status': row.outcome || '' }, row.outcome || 'Unknown'),
      node('td', {}, String(row.events ?? '—')),
      node('td', {}, row.last_usable ? `${istDateTime.format(Date.parse(row.last_usable))} IST` : '—'),
      node('td', { 'data-status': fresh }, fresh)))
  }
  el('status-feeds').replaceChildren(...rows)
}

function downloadIcs(ev) {
  const start = parseMs(ev.start || ev.reg_deadline) || Date.now()
  const end = parseMs(ev.end) || start + 2 * 3600000
  const fmt = ms => new Date(ms).toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z')
  const esc = s => String(s || '').replace(/([,;\\])/g, '\\$1').replace(/\n/g, '\\n')
  const ics = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Bangalore Event Radar//EN', 'BEGIN:VEVENT',
    `UID:${esc(ev.id)}@bangalore-event-radar`, `DTSTAMP:${fmt(Date.now())}`,
    `DTSTART:${fmt(start)}`, `DTEND:${fmt(end)}`, `SUMMARY:${esc(ev.title)}`,
    `LOCATION:${esc(ev.where || (ev.mode === 'online' ? 'Online' : 'Bengaluru'))}`,
    `URL:${safeUrl(ev.url)}`, 'END:VEVENT', 'END:VCALENDAR',
  ].join('\r\n')
  const blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${ev.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 40)}.ics`
  a.click()
  URL.revokeObjectURL(a.href)
}

function openModal(ev) {
  state.activeModalId = ev.id
  const nowMs = Date.now()
  const st = eventStatus(ev, nowMs)
  const modalBadges = [
    node('span', { className: `badge badge-${st}` }, st.toUpperCase()),
    node('span', { className: 'badge badge-mode' }, MODE_LABELS[ev.mode] || ev.mode),
    ev.office ? node('span', { className: 'badge badge-office' }, '🏢 Office Visit') : null,
    ev.ppi ? node('span', { className: 'badge badge-ppi' }, 'Internship / PPO') : null,
  ].filter(Boolean)
  el('modal-badges').replaceChildren(...modalBadges)
  el('modal-title').textContent = ev.title
  el('modal-subtitle').textContent = `${SOURCE_LABELS[ev.source] || ev.source}${ev.host ? ` · ${ev.host}` : ''}`

  const meta = []
  const addMeta = (k, v) => { if (v) meta.push(node('dt', {}, k), node('dd', {}, v)) }
  addMeta('When', fmtWhen(ev))
  addMeta('Reg Closes', ev.reg_deadline ? `${istDateTime.format(Date.parse(ev.reg_deadline))} IST` : '')
  addMeta('Location', ev.where || (ev.mode === 'online' ? 'Online' : 'Bengaluru'))
  addMeta('Prize Pool', ev.prize_inr ? fmtInr(ev.prize_inr) : '')
  addMeta('Perks', ev.perks)
  addMeta('Team Size', fmtTeam(ev))
  addMeta('Rounds', ev.rounds)
  el('modal-meta').replaceChildren(...meta)

  el('modal-topics').replaceChildren(...(ev.topics || []).map(t => node('span', { className: 'topic-pill' }, t)))
  el('modal-reasons').textContent = (ev.reasons || []).length ? `Radar signals: ${ev.reasons.join(' · ')}` : ''
  el('modal-save').textContent = state.saved.has(ev.id) ? '★ Saved' : '☆ Save'
  el('modal-save').onclick = () => toggleSaved(ev.id)
  el('modal-ics').onclick = () => downloadIcs(ev)

  const reg = el('modal-register')
  const url = safeUrl(ev.url)
  if (url) { reg.href = url; reg.classList.remove('hidden') } else { reg.classList.add('hidden') }
  el('event-modal').showModal()
}

function setView(view) {
  state.view = view
  document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.toggle('active', btn.dataset.view === view))
  for (const name of ['discover', 'database', 'saved', 'status']) {
    el(`view-${name}`).classList.toggle('hidden', name !== view)
  }
  renderAll()
}

function renderAll() {
  const nowMs = Date.now()
  renderHeroAndStats(nowMs)
  renderStatus()
  if (state.view === 'discover') renderDiscover()
  else if (state.view === 'database') renderDatabase()
  else if (state.view === 'saved') renderSaved()
}

async function fetchJson(url) {
  const res = await fetch(url, { cache: 'no-store' })
  if (!res.ok) throw new Error(String(res.status))
  return res.json()
}

async function loadData() {
  try {
    const [catalog, status] = await Promise.all([
      fetchJson('./data/catalog.json'),
      fetchJson('./data/status.json').catch(() => null),
    ])
    state.catalog = catalog
    state.status = status
    renderAll()
  } catch {
    el('hero-summary').textContent = 'Unable to load event catalog.'
  }

  if (location.protocol === 'https:' && location.hostname.endsWith('.github.io')) {
    try {
      const hdrs = { Accept: 'application/vnd.github.raw+json' }
      const [liveCat, liveStatus] = await Promise.all([
        fetch(`https://api.github.com/repos/${repository}/contents/state/catalog.json?ref=main`, { cache: 'no-store', headers: hdrs }).then(r => r.ok ? r.json() : null),
        fetch(`https://api.github.com/repos/${repository}/contents/state/status.json?ref=main`, { cache: 'no-store', headers: hdrs }).then(r => r.ok ? r.json() : null),
      ])
      if (liveCat && Array.isArray(liveCat.events)) state.catalog = liveCat
      if (liveStatus && liveStatus.sources) state.status = liveStatus
      renderAll()
    } catch {
      // keep bundled snapshot on network error
    }
  }
}

function bindEvents() {
  saveBookmarks()
  document.querySelectorAll('[data-view]').forEach(btn => btn.addEventListener('click', () => setView(btn.dataset.view)))
  el('open-database-btn').addEventListener('click', () => setView('database'))
  el('search-input').addEventListener('input', e => { state.filters.q = e.target.value; renderDiscover() })
  el('source-filter').addEventListener('change', e => { state.filters.source = e.target.value; renderDiscover() })
  el('team-filter').addEventListener('change', e => { state.filters.team = e.target.value; renderDiscover() })
  el('clear-filters').addEventListener('click', () => {
    state.filters = { q: '', mode: '', type: '', topic: '', source: '', team: '' }
    el('search-input').value = ''
    el('source-filter').value = ''
    el('team-filter').value = ''
    document.querySelectorAll('#mode-chips .chip').forEach((c, i) => c.classList.toggle('active', i === 0))
    document.querySelectorAll('#type-chips .chip').forEach((c, i) => c.classList.toggle('active', i === 0))
    renderDiscover()
  })
  document.querySelectorAll('#mode-chips .chip').forEach(chip => chip.addEventListener('click', () => {
    state.filters.mode = chip.dataset.mode || ''
    document.querySelectorAll('#mode-chips .chip').forEach(c => c.classList.toggle('active', c === chip))
    renderDiscover()
  }))
  document.querySelectorAll('#type-chips .chip').forEach(chip => chip.addEventListener('click', () => {
    state.filters.type = chip.dataset.type || ''
    document.querySelectorAll('#type-chips .chip').forEach(c => c.classList.toggle('active', c === chip))
    renderDiscover()
  }))

  el('db-timeframe').addEventListener('change', e => { state.db.timeframe = e.target.value; renderDatabase() })
  el('db-search').addEventListener('input', e => { state.db.search = e.target.value; renderDatabase() })
  el('db-sort').addEventListener('change', e => { state.db.sort = e.target.value; renderDatabase() })
  el('db-sort-dir').addEventListener('click', () => {
    state.db.asc = !state.db.asc
    el('db-sort-dir').textContent = state.db.asc ? 'Asc ↑' : 'Desc ↓'
    renderDatabase()
  })
  document.querySelectorAll('[data-dbmode]').forEach(btn => btn.addEventListener('click', () => {
    state.db.mode = btn.dataset.dbmode
    document.querySelectorAll('[data-dbmode]').forEach(b => b.classList.toggle('active', b === btn))
    renderDatabase()
  }))
  el('cal-prev').addEventListener('click', () => {
    state.calMonth = new Date(state.calMonth.getFullYear(), state.calMonth.getMonth() - 1, 1)
    renderDatabase()
  })
  el('cal-next').addEventListener('click', () => {
    state.calMonth = new Date(state.calMonth.getFullYear(), state.calMonth.getMonth() + 1, 1)
    renderDatabase()
  })
  el('export-csv').addEventListener('click', exportCsv)
  el('clear-saved').addEventListener('click', () => { state.saved.clear(); saveBookmarks(); renderSaved() })
  el('modal-close').addEventListener('click', () => el('event-modal').close())
  el('event-modal').addEventListener('click', e => { if (e.target === el('event-modal')) el('event-modal').close() })
}

bindEvents()
loadData()
