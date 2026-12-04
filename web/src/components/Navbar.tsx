import { Bookmark, Compass, Database, Moon, Radio, Search, Sun } from 'lucide-react'
import { istShortDate } from '../lib/format'
import { stale } from '../lib/status'
import type { StatusData, ViewTab } from '../types'

interface NavbarProps {
  view: ViewTab
  onSelectView: (view: ViewTab) => void
  savedCount: number
  status: StatusData | null
  dark: boolean
  onToggleTheme: () => void
  onOpenPalette: () => void
}

export function Navbar({
  view,
  onSelectView,
  savedCount,
  status,
  dark,
  onToggleTheme,
  onOpenPalette,
}: NavbarProps) {
  const now = Date.now()
  const last = status?.last_usable
  const freshLabel = last ? stale(last, now) : 'Unknown'
  const freshText = last ? `${freshLabel} · ${istShortDate.format(Date.parse(last))}` : 'Status unknown'

  const tabs: Array<{ id: ViewTab; label: string; icon: typeof Compass; count?: number }> = [
    { id: 'discover', label: 'Discover', icon: Compass },
    { id: 'database', label: 'Browse Database', icon: Database },
    { id: 'saved', label: 'Saved', icon: Bookmark, count: savedCount },
    { id: 'status', label: 'Feed Status', icon: Radio },
  ]

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-[#f4f6f9]/85 backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#090b10]/85">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <button
          type="button"
          onClick={() => onSelectView('discover')}
          className="flex cursor-pointer items-center gap-2.5 text-left transition-opacity hover:opacity-85"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-500/15 text-base ring-1 ring-teal-500/30">
            🇮🇳
          </span>
          <div>
            <span className="block text-sm font-bold tracking-tight text-slate-900 dark:text-slate-100">
              Bangalore Event Radar
            </span>
            <span className="hidden text-[11px] font-medium text-slate-500 dark:text-slate-400 sm:block">
              Hackathons · Office Visits · Tech Meetups
            </span>
          </div>
        </button>

        <nav
          className="flex flex-wrap items-center gap-1 rounded-xl border border-slate-200/70 bg-white/70 p-1 dark:border-white/[0.07] dark:bg-white/[0.03]"
          aria-label="Primary"
        >
          {tabs.map(({ id, label, icon: Icon, count }) => {
            const active = view === id
            return (
              <button
                key={id}
                type="button"
                onClick={() => onSelectView(id)}
                className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all sm:text-sm ${
                  active
                    ? 'bg-teal-600 text-white shadow-sm dark:bg-teal-500/20 dark:text-teal-300 dark:ring-1 dark:ring-teal-400/30'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/[0.06] dark:hover:text-slate-100'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{label}</span>
                {count !== undefined && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[11px] font-semibold tabular-nums leading-none ${
                      active
                        ? 'bg-white/20 text-white dark:bg-teal-400/20 dark:text-teal-200'
                        : 'bg-slate-200/80 text-slate-700 dark:bg-white/[0.08] dark:text-slate-300'
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenPalette}
            title="Quick search & commands (⌘K or /)"
            className="hidden cursor-pointer items-center gap-2 rounded-lg border border-slate-200/90 bg-white px-2.5 py-1 text-xs font-medium text-slate-500 transition-colors hover:border-teal-500/40 hover:text-slate-900 dark:border-white/[0.09] dark:bg-white/[0.04] dark:text-slate-400 dark:hover:border-teal-400/40 dark:hover:text-slate-200 md:inline-flex"
          >
            <Search className="h-3.5 w-3.5" />
            <span>Quick Jump</span>
            <kbd className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-500 dark:bg-white/[0.08] dark:text-slate-400">
              ⌘K
            </kbd>
          </button>

          <button
            type="button"
            onClick={() => onSelectView('status')}
            title="View feed health & coverage"
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold transition-colors ${
              freshLabel === 'Fresh'
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                : freshLabel === 'Stale'
                  ? 'border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300'
                  : 'border-slate-300 bg-slate-100 text-slate-600 dark:border-white/10 dark:bg-white/[0.05] dark:text-slate-400'
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                freshLabel === 'Fresh'
                  ? 'animate-pulse bg-emerald-500'
                  : freshLabel === 'Stale'
                    ? 'bg-amber-500'
                    : 'bg-slate-400'
              }`}
            />
            {freshText}
          </button>

          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
            title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
            className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border border-slate-200/90 bg-white text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:border-white/[0.09] dark:bg-white/[0.04] dark:text-slate-300 dark:hover:bg-white/[0.08] dark:hover:text-white"
          >
            {dark ? <Sun className="h-4 w-4 text-amber-300" /> : <Moon className="h-4 w-4 text-slate-700" />}
          </button>
        </div>
      </div>
    </header>
  )
}
