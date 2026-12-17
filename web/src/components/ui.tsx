import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronDown, Search } from 'lucide-react'

interface PopoverProps {
  renderTrigger: (state: { open: boolean; toggle: () => void }) => ReactNode
  children: ReactNode | ((close: () => void) => ReactNode)
  align?: 'left' | 'right'
  /** Tailwind width class for the panel. */
  width?: string
  /** Accessible name for the panel. */
  label?: string
}

/** Button + floating panel. Closes on outside click and Escape. */
export function Popover({ renderTrigger, children, align = 'right', width = 'w-80', label }: PopoverProps) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const close = () => setOpen(false)
  return (
    <div ref={ref} className="relative max-sm:static">
      {renderTrigger({ open, toggle: () => setOpen(o => !o) })}
      {open && (
        <div
          role="dialog"
          aria-label={label}
          className={`panel animate-panel-in absolute z-40 mt-2 p-4 max-sm:right-4 max-sm:left-4 max-sm:w-auto ${
            align === 'right' ? 'right-0' : 'left-0'
          } ${width}`}
        >
          {typeof children === 'function' ? children(close) : children}
        </div>
      )}
    </div>
  )
}

interface FilterSelectProps {
  label: string
  value: string
  options: Array<{ value: string; label: string }>
  onChange: (value: string) => void
  /** Option text for the empty value. Defaults to the label. */
  emptyLabel?: string
  className?: string
}

/** Native select drawn as a thin-bordered dropdown button, so keyboard and screen-reader behaviour stay native. */
export function FilterSelect({ label, value, options, onChange, emptyLabel, className = '' }: FilterSelectProps) {
  return (
    <label className={`relative inline-flex ${className}`}>
      <span className="sr-only">{label}</span>
      <select
        aria-label={label}
        value={value}
        onChange={e => onChange(e.target.value)}
        className={`ctl appearance-none pr-8 ${value ? 'border-ink/45' : ''}`}
      >
        <option value="">{emptyLabel ?? label}</option>
        {options.map(o => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute top-1/2 right-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted" aria-hidden />
    </label>
  )
}

interface SearchFieldProps {
  value: string
  onChange: (value: string) => void
  placeholder: string
  ariaLabel: string
  /** Shows a ⌘K hint that opens the command palette. */
  onOpenPalette?: () => void
  className?: string
}

export function SearchField({ value, onChange, placeholder, ariaLabel, onOpenPalette, className = '' }: SearchFieldProps) {
  return (
    <div className={`relative ${className}`}>
      <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
      <input
        type="search"
        value={value}
        onChange={e => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className={`field ${onOpenPalette ? 'pr-16' : ''} [&::-webkit-search-cancel-button]:hidden`}
      />
      {onOpenPalette && (
        <button
          type="button"
          onClick={onOpenPalette}
          aria-label="Open quick search (Ctrl+K)"
          title="Quick search & commands (⌘K or /)"
          className="absolute top-1/2 right-2 -translate-y-1/2 rounded-md"
        >
          <span className="kbd">{/Mac|iP(hone|ad)/.test(navigator.platform) ? '⌘ K' : 'Ctrl K'}</span>
        </button>
      )}
    </div>
  )
}
