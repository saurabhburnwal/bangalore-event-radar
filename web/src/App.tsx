import { useCallback, useEffect, useState } from 'react'
import { CommandPalette } from './components/CommandPalette'
import { DatabaseView } from './components/DatabaseView'
import { DiscoverView } from './components/DiscoverView'
import { EventModal } from './components/EventModal'
import { FeedStatusView } from './components/FeedStatusView'
import { Navbar } from './components/Navbar'
import { SavedView } from './components/SavedView'
import { ToastStack, type ToastMessage } from './components/Toast'
import type { CatalogData, DiscoverFilters, EventItem, StatusData, ViewTab } from './types'

const SAVED_KEY = 'radar.saved.v1'
const THEME_KEY = 'radar.theme'
const DEFAULT_REPO = 'saurabhburnwal/bangalore-event-radar'

const repository =
  typeof window !== 'undefined' && window.location.hostname.endsWith('.github.io')
    ? `${window.location.hostname.split('.')[0]}/${window.location.pathname.split('/')[1]}`
    : DEFAULT_REPO

function loadSaved(): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(SAVED_KEY) || '[]'))
  } catch {
    return new Set()
  }
}

function loadTheme(): boolean {
  try {
    const stored = localStorage.getItem(THEME_KEY)
    return stored ? stored === 'dark' : true
  } catch {
    return true
  }
}

const VALID_VIEWS = new Set<ViewTab>(['discover', 'database', 'saved', 'status'])

function readUrlState(): { view: ViewTab; filters: DiscoverFilters; eventId: string } {
  if (typeof window === 'undefined') {
    return {
      view: 'discover',
      filters: { q: '', mode: '', type: '', topic: '', source: '', team: '', area: '' },
      eventId: '',
    }
  }
  const params = new URLSearchParams(window.location.search)
  const rawView = params.get('view') as ViewTab | null
  return {
    view: rawView && VALID_VIEWS.has(rawView) ? rawView : 'discover',
    filters: {
      q: params.get('q') || '',
      mode: params.get('mode') || '',
      type: params.get('type') || '',
      topic: params.get('topic') || '',
      source: params.get('source') || '',
      team: params.get('team') || '',
      area: params.get('area') || '',
    },
    eventId: params.get('event') || '',
  }
}

async function fetchJson<T>(url: string, headers?: Record<string, string>): Promise<T> {
  const res = await fetch(url, { cache: 'no-store', headers })
  if (!res.ok) throw new Error(String(res.status))
  return res.json() as Promise<T>
}

export function App() {
  const [initialUrl] = useState(readUrlState)
  const [view, setView] = useState<ViewTab>(initialUrl.view)
  const [dark, setDark] = useState<boolean>(loadTheme)
  const [catalog, setCatalog] = useState<CatalogData>({ events: [], closing_soon_hours: 72 })
  const [status, setStatus] = useState<StatusData | null>(null)
  const [saved, setSaved] = useState<Set<string>>(loadSaved)
  const [selected, setSelected] = useState<EventItem | null>(null)
  const [pendingEventId, setPendingEventId] = useState<string>(initialUrl.eventId)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [toasts, setToasts] = useState<ToastMessage[]>([])
  const [loadError, setLoadError] = useState(false)
  const [filters, setFilters] = useState<DiscoverFilters>(initialUrl.filters)

  const notify = useCallback((text: string) => {
    const id = Date.now() + Math.random()
    setToasts(prev => [...prev.slice(-2), { id, text }])
    window.setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id))
    }, 2400)
  }, [])

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    try {
      localStorage.setItem(THEME_KEY, dark ? 'dark' : 'light')
    } catch {
      // ignore storage errors
    }
  }, [dark])

  useEffect(() => {
    try {
      localStorage.setItem(SAVED_KEY, JSON.stringify([...saved]))
    } catch {
      // ignore storage errors
    }
  }, [saved])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT')
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen(prev => !prev)
      } else if (!typing && e.key === '/' && !paletteOpen && !selected) {
        e.preventDefault()
        setPaletteOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [paletteOpen, selected])

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const [cat, st] = await Promise.all([
          fetchJson<CatalogData>('./data/catalog.json'),
          fetchJson<StatusData>('./data/status.json').catch(() => null),
        ])
        if (!cancelled) {
          setCatalog(cat)
          setStatus(st)
          setLoadError(false)
        }
      } catch {
        if (!cancelled) setLoadError(true)
      }

      if (window.location.protocol === 'https:' && window.location.hostname.endsWith('.github.io')) {
        try {
          const hdrs = { Accept: 'application/vnd.github.raw+json' }
          const [liveCat, liveSt] = await Promise.all([
            fetchJson<CatalogData>(
              `https://api.github.com/repos/${repository}/contents/state/catalog.json?ref=main`,
              hdrs,
            ).catch(() => null),
            fetchJson<StatusData>(
              `https://api.github.com/repos/${repository}/contents/state/status.json?ref=main`,
              hdrs,
            ).catch(() => null),
          ])
          if (!cancelled) {
            if (liveCat && Array.isArray(liveCat.events)) setCatalog(liveCat)
            if (liveSt && liveSt.sources) setStatus(liveSt)
          }
        } catch {
          // keep local bundle fallback
        }
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!pendingEventId || !catalog.events.length) return
    const match = catalog.events.find(ev => ev.id === pendingEventId)
    if (match) setSelected(match)
    setPendingEventId('')
  }, [pendingEventId, catalog.events])

  useEffect(() => {
    if (pendingEventId) return
    const params = new URLSearchParams()
    if (view !== 'discover') params.set('view', view)
    for (const [k, v] of Object.entries(filters)) {
      if (v) params.set(k, v)
    }
    if (selected) params.set('event', selected.id)
    const qs = params.toString()
    const nextUrl = `${window.location.pathname}${qs ? `?${qs}` : ''}${window.location.hash}`
    window.history.replaceState(null, '', nextUrl)
  }, [view, filters, selected, pendingEventId])

  const toggleSave = useCallback(
    (id: string) => {
      setSaved(prev => {
        const next = new Set(prev)
        const adding = !next.has(id)
        if (adding) next.add(id)
        else next.delete(id)
        notify(adding ? 'Saved to bookmarks' : 'Removed from bookmarks')
        return next
      })
    },
    [notify],
  )

  const handleSelectTopic = useCallback((topic: string) => {
    setView('discover')
    setFilters(prev => ({ ...prev, topic: prev.topic === topic ? '' : topic }))
  }, [])

  return (
    <div className="ambient-bg min-h-screen">
      <Navbar
        view={view}
        onSelectView={setView}
        savedCount={saved.size}
        status={status}
        dark={dark}
        onToggleTheme={() => setDark(d => !d)}
        onOpenPalette={() => setPaletteOpen(true)}
      />

      <main className="mx-auto max-w-7xl px-4 py-6 pb-16 sm:px-6">
        {loadError && (
          <div className="mb-6 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-300">
            Unable to load event catalog. Try running <code>python -m radar web</code> to generate{' '}
            <code>data/catalog.json</code>.
          </div>
        )}

        {view === 'discover' && (
          <DiscoverView
            events={catalog.events}
            closingHours={catalog.closing_soon_hours ?? 72}
            repository={repository}
            saved={saved}
            filters={filters}
            onChangeFilters={setFilters}
            onToggleSave={toggleSave}
            onOpen={setSelected}
            onOpenDatabase={() => setView('database')}
            onCopyLink={ev => notify(`Link copied for ${ev.title.slice(0, 36)}`)}
          />
        )}

        {view === 'database' && (
          <DatabaseView
            events={catalog.events}
            onOpen={setSelected}
            onExportCsv={count => notify(`Exported ${count} events to CSV`)}
          />
        )}

        {view === 'saved' && (
          <SavedView
            events={catalog.events}
            closingHours={catalog.closing_soon_hours ?? 72}
            saved={saved}
            onToggleSave={toggleSave}
            onClearSaved={() => {
              setSaved(new Set())
              notify('Cleared saved events')
            }}
            onOpen={setSelected}
            onCopyLink={ev => notify(`Link copied for ${ev.title.slice(0, 36)}`)}
          />
        )}

        {view === 'status' && <FeedStatusView status={status} repository={repository} />}
      </main>

      <EventModal
        ev={selected}
        saved={selected ? saved.has(selected.id) : false}
        onClose={() => setSelected(null)}
        onToggleSave={toggleSave}
        onDownloadIcs={() => notify('Calendar invite (.ics) downloaded')}
        onCopyLink={() => notify('Event link copied to clipboard')}
        onSelectTopic={handleSelectTopic}
      />

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        events={catalog.events}
        dark={dark}
        onToggleTheme={() => setDark(d => !d)}
        onSelectView={setView}
        onSelectEvent={setSelected}
      />

      <ToastStack toasts={toasts} />
    </div>
  )
}
