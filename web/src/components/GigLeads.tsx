import { useState } from 'react'
import { fmtDayMonth, safeUrl } from '../lib/format'
import type { GigLead } from '../types'

const PREVIEW = 4

export function GigLeads({ gigs }: { gigs: GigLead[] }) {
  const [showAll, setShowAll] = useState(false)

  return (
    <section className="panel p-4">
      <h2 className="eyebrow">Unverified gig leads</h2>
      <p className="mt-1 text-sm text-muted">Found by Google Alerts. Check the page before you go.</p>
      <ul className="mt-2 divide-y divide-line">
        {(showAll ? gigs : gigs.slice(0, PREVIEW)).map(gig => (
          <li key={gig.url} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-2 text-sm">
            <a
              href={safeUrl(gig.url) || undefined}
              target="_blank"
              rel="noreferrer"
              className="min-w-0 basis-full font-medium wrap-anywhere hover:text-accent hover:underline sm:flex-1"
            >
              {gig.title}
            </a>
            <span className="tag wrap-anywhere">{gig.pay}</span>
            <time dateTime={gig.first_seen} className="text-xs text-muted">
              Seen {fmtDayMonth(Date.parse(gig.first_seen))}
            </time>
          </li>
        ))}
      </ul>
      {gigs.length > PREVIEW && (
        <button type="button" className="ctl mt-2" aria-expanded={showAll} onClick={() => setShowAll(v => !v)}>
          {showAll ? 'Show fewer' : `Show all ${gigs.length}`}
        </button>
      )}
    </section>
  )
}
