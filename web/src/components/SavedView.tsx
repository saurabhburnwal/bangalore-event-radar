import { BookmarkX } from 'lucide-react'
import type { EventItem } from '../types'
import { EventCard } from './EventCard'

interface SavedViewProps {
  events: EventItem[]
  closingHours: number
  saved: Set<string>
  onToggleSave: (id: string) => void
  onClearSaved: () => void
  onOpen: (ev: EventItem) => void
  onCopyLink: (ev: EventItem) => void
}

export function SavedView({
  events,
  closingHours,
  saved,
  onToggleSave,
  onClearSaved,
  onOpen,
  onCopyLink,
}: SavedViewProps) {
  const nowMs = Date.now()
  const items = events.filter(ev => saved.has(ev.id))

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50">Saved Events</h2>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Bookmarked locally in your browser to track deadlines and revisit listings.
          </p>
        </div>
        {items.length > 0 && (
          <button
            type="button"
            onClick={onClearSaved}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300 dark:hover:bg-white/[0.08]"
          >
            <BookmarkX className="h-4 w-4" />
            Clear all saved
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white/60 p-12 text-center text-sm text-slate-500 dark:border-white/10 dark:bg-white/[0.02] dark:text-slate-400">
          No saved events yet. Click the bookmark button on any event card to save it here.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {items.map(ev => (
            <EventCard
              key={ev.id}
              ev={ev}
              nowMs={nowMs}
              closingHours={closingHours}
              saved={true}
              onToggleSave={onToggleSave}
              onOpen={onOpen}
              onCopyLink={onCopyLink}
            />
          ))}
        </div>
      )}
    </section>
  )
}
