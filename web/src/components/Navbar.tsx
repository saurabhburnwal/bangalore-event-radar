import { ChevronDown, ExternalLink, Moon, Rss, Search, Send, Sun } from 'lucide-react'
import { fmtDayMonthYear, istDateTime } from '../lib/format'
import { stale } from '../lib/status'
import type { StatusData, ViewTab } from '../types'
import { Popover } from './ui'

interface NavbarProps {
  view: ViewTab
  onSelectView: (view: ViewTab) => void
  savedCount: number
  status: StatusData | null
  repository: string
  dark: boolean
  onToggleTheme: () => void
  onOpenPalette: () => void
}

const TABS: Array<{ id: ViewTab; label: string }> = [
  { id: 'discover', label: 'Discover' },
  { id: 'database', label: 'Database' },
  { id: 'saved', label: 'Saved' },
]

export function Navbar({
  view,
  onSelectView,
  savedCount,
  status,
  repository,
  dark,
  onToggleTheme,
  onOpenPalette,
}: NavbarProps) {
  const now = Date.now()
  const last = status?.last_usable
  const freshness = last ? stale(last, now) : 'Unknown'
  const sources = Object.entries(status?.sources ?? {})
  const healthy = sources.filter(([, row]) => row.outcome === 'complete').length
  const unhealthy = sources.filter(([, row]) => row.outcome !== 'complete').map(([name]) => name)
  const dotClass = freshness === 'Fresh' ? 'bg-accent' : freshness === 'Stale' ? 'bg-urgent' : 'bg-muted'
  const repoUrl = `https://github.com/${repository}`

  const iconBtn = 'ctl h-9 w-9 justify-center px-0 border-transparent bg-transparent hover:bg-transparent'

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-canvas/90 backdrop-blur">
      <div className="mx-auto grid max-w-[88rem] grid-cols-[1fr_auto] items-center gap-x-4 px-4 sm:px-6 lg:grid-cols-[1fr_auto_1fr]">
        <button
          type="button"
          onClick={() => onSelectView('discover')}
          className="flex h-14 items-center gap-4 justify-self-start text-left"
          aria-label="Bangalore Event Radar, go to Discover"
        >
          <span className="text-xl font-bold tracking-tight">
            BLR <span className="font-normal text-muted">/</span> <span className="text-accent">Radar</span>
          </span>
          <span className="hidden border-l border-line pl-4 text-sm text-muted xl:inline">Bangalore Event Radar</span>
        </button>

        <nav
          aria-label="Primary"
          className="order-3 col-span-2 -mb-px flex justify-center gap-8 border-t border-line/60 lg:order-none lg:col-span-1 lg:border-t-0"
        >
          {TABS.map(({ id, label }) => {
            const active = view === id
            return (
              <button
                key={id}
                type="button"
                onClick={() => onSelectView(id)}
                aria-current={active ? 'page' : undefined}
                className={`relative h-11 text-[15px] transition-colors lg:h-14 ${
                  active ? 'font-semibold text-ink' : 'font-medium text-ink/80 hover:text-ink'
                } after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 ${active ? 'after:bg-accent' : 'after:bg-transparent'}`}
              >
                {label}
                {id === 'saved' && savedCount > 0 && (
                  <span className="ml-1.5 text-xs font-normal tabular-nums text-muted">{savedCount}</span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="flex items-center justify-self-end">
          <Popover
            label="Feed status"
            renderTrigger={({ open, toggle }) => (
              <button
                type="button"
                onClick={toggle}
                aria-expanded={open}
                aria-label={`Feed status: ${freshness}`}
                className="inline-flex h-9 items-center gap-2 rounded-md px-2.5 text-sm font-medium"
              >
                <span className={`h-2 w-2 rounded-full ${dotClass}`} aria-hidden />
                <span className="hidden sm:inline">{freshness === 'Unknown' ? 'Feed Status' : freshness}</span>
                <ChevronDown className="h-3.5 w-3.5 text-muted" aria-hidden />
              </button>
            )}
          >
            {close => (
              <div className="space-y-3 text-sm">
                <div className="flex items-center gap-2 font-semibold">
                  <span className={`h-2 w-2 rounded-full ${dotClass}`} aria-hidden />
                  Feed {freshness.toLowerCase()}
                </div>
                <dl className="space-y-1.5 text-muted">
                  <div className="flex justify-between gap-4">
                    <dt>Last usable check</dt>
                    <dd className="text-ink">{last ? `${istDateTime.format(Date.parse(last))} IST` : 'Unknown'}</dd>
                  </div>
                  {status?.started_at && (
                    <div className="flex justify-between gap-4">
                      <dt>Tracking since</dt>
                      <dd className="text-ink">{fmtDayMonthYear(Date.parse(status.started_at))}</dd>
                    </div>
                  )}
                  {sources.length > 0 && (
                    <div className="flex justify-between gap-4">
                      <dt>Sources complete</dt>
                      <dd className={unhealthy.length ? 'font-semibold text-urgent' : 'text-ink'}>
                        {healthy}/{sources.length}
                      </dd>
                    </div>
                  )}
                </dl>
                {unhealthy.length > 0 && <p className="text-urgent">Needs attention: {unhealthy.join(', ')}</p>}
                <div className="flex gap-2 pt-1">
                  <button
                    type="button"
                    className="ctl ctl-primary"
                    onClick={() => {
                      onSelectView('status')
                      close()
                    }}
                  >
                    Full status
                  </button>
                  <a
                    className="ctl"
                    href={`${repoUrl}/actions/workflows/poll.yml`}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Poll workflow
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                  </a>
                </div>
              </div>
            )}
          </Popover>

          <span className="mx-1 hidden h-6 w-px bg-line sm:block" aria-hidden />

          <Popover
            label="Telegram alerts"
            renderTrigger={({ open, toggle }) => (
              <button
                type="button"
                onClick={toggle}
                aria-expanded={open}
                aria-label="Telegram alerts"
                className="inline-flex h-9 items-center gap-2 rounded-md px-2.5 text-sm font-medium"
              >
                <Send className="h-[18px] w-[18px]" aria-hidden />
                <span className="hidden md:inline">Telegram</span>
              </button>
            )}
          >
            <div className="space-y-3 text-sm">
              <p className="font-semibold">Telegram alerts</p>
              <p className="text-muted">
                Instant alerts for big-tech office visits, ₹1L+ hackathons, internship offers and filling-fast events,
                plus a 09:00 IST daily digest. Alerts come from a bot you set up yourself from the repository.
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                <a className="ctl ctl-primary" href={repoUrl} target="_blank" rel="noopener noreferrer">
                  Setup instructions
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                </a>
                <a className="ctl" href="./feed.xml" target="_blank" rel="noopener noreferrer" title="Subscribe via RSS 2.0">
                  <Rss className="h-3.5 w-3.5" aria-hidden />
                  RSS feed
                </a>
              </div>
            </div>
          </Popover>

          <span className="mx-1 hidden h-6 w-px bg-line sm:block" aria-hidden />

          <button type="button" onClick={onOpenPalette} className={`${iconBtn} hidden sm:inline-flex`} aria-label="Quick search and commands" title="Quick search & commands (⌘K or /)">
            <Search className="h-[18px] w-[18px]" aria-hidden />
          </button>
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={dark ? 'Switch to Paperback light theme' : 'Switch to Dark Noir theme'}
            title={dark ? 'Switch to light theme' : 'Switch to dark theme'}
            className={iconBtn}
          >
            {dark ? <Moon className="h-[18px] w-[18px]" aria-hidden /> : <Sun className="h-[18px] w-[18px]" aria-hidden />}
          </button>
        </div>
      </div>
    </header>
  )
}
