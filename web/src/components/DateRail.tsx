import { useLayoutEffect, useRef, useState } from 'react'
import type { DiscoverGroup } from '../lib/format'

// The keys are already IST calendar dates. Read them without shifting to the browser's time zone.
const day = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', timeZone: 'UTC' })
const month = new Intl.DateTimeFormat('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' })

// Scroll only the rail, leaving the page's scroll position alone.
function reveal(nav: HTMLElement, button: HTMLElement) {
  const box = nav.getBoundingClientRect()
  const item = button.getBoundingClientRect()
  // The 48px margin keeps the active date clear of the faded edge.
  nav.scrollBy({
    left: Math.min(0, item.left - box.left - 48) || Math.max(0, item.right - box.right + 48),
    top: Math.min(0, item.top - box.top - 48) || Math.max(0, item.bottom - box.bottom + 48),
  })
}

export function DateRail({ blocks }: { blocks: DiscoverGroup[] }) {
  const rail = useRef<HTMLElement>(null)
  const [active, setActive] = useState(blocks[0].key)

  useLayoutEffect(() => {
    const nav = rail.current!
    const container = nav.parentElement!
    const header = document.querySelector('header')!
    const buttons = nav.querySelectorAll('button')
    const sections = blocks.map(block => document.getElementById(`discover-${block.key}`)!)
    let offset = 0
    let current = -1

    function update() {
      let index = 0
      for (let i = 1; i < sections.length; i++) {
        if (sections[i].getBoundingClientRect().top > offset + 1) break
        index = i
      }
      // Short final sections may never reach the top of the viewport.
      if (window.scrollY > 0 && window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 1) {
        index = blocks.length - 1
      }
      if (current === index) return
      current = index
      // Lights the matching dot on the thread beside the events.
      sections.forEach((section, i) => section.toggleAttribute('data-current', i === index))
      setActive(blocks[index].key)
      reveal(nav, buttons[index])
    }

    function measure() {
      const height = header.offsetHeight
      const horizontal = getComputedStyle(nav).flexDirection === 'row'
      offset = height + (horizontal ? nav.offsetHeight : 0) + 12
      container.style.setProperty('--header-height', `${height}px`)
      container.style.setProperty('--block-offset', `${offset}px`)
      current = -1
      update()
    }

    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(header)
    observer.observe(nav)
    observer.observe(container)
    window.addEventListener('scroll', update, { passive: true })
    return () => {
      observer.disconnect()
      window.removeEventListener('scroll', update)
    }
  }, [blocks])

  return (
    <nav
      ref={rail}
      aria-label="Event dates"
      className="sticky top-[var(--header-height)] z-20 -mx-4 flex shrink-0 items-center gap-1 overflow-x-auto border-b border-line bg-canvas/95 px-4 py-2 backdrop-blur [scrollbar-width:none] sm:-mx-6 sm:px-6 xl:mx-0 xl:max-h-[calc(100dvh-var(--header-height))] xl:w-28 xl:flex-col xl:items-stretch xl:gap-0 xl:self-start xl:overflow-y-auto xl:border-b-0 xl:bg-transparent xl:px-0 xl:pt-0 xl:pb-12 xl:backdrop-blur-none xl:[mask-image:linear-gradient(to_bottom,black_calc(100%-3rem),transparent)]"
    >
      {blocks.map(({ key, items }, i) => {
        const date = key === 'now' || key === 'tba' ? null : new Date(key)
        const showMonth = date && !blocks[i - 1]?.key.startsWith(key.slice(0, 7))
        return (
          <div key={key} className="flex shrink-0 items-center xl:flex-col xl:items-end">
            {showMonth && (
              <span className="whitespace-nowrap px-2 text-xs font-semibold uppercase tracking-wide text-muted xl:pt-4 xl:pb-1">
                {month.format(date)}
              </span>
            )}
            <button
              type="button"
              aria-controls={`discover-${key}`}
              aria-current={key === active ? 'location' : undefined}
              onClick={() => document.getElementById(`discover-${key}`)?.scrollIntoView({ behavior: 'smooth' })}
              className="flex items-baseline gap-2 whitespace-nowrap rounded-md px-2 py-1 text-sm text-muted hover:text-ink aria-[current]:font-semibold aria-[current]:text-accent"
            >
              {date ? day.format(date) : key === 'now' ? 'Now' : 'Date TBA'}
              <span className="text-xs tabular-nums opacity-60">{items.length}</span>
            </button>
          </div>
        )
      })}
    </nav>
  )
}
