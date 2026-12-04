import { CheckCircle2 } from 'lucide-react'

export interface ToastMessage {
  id: number
  text: string
}

export function ToastStack({ toasts }: { toasts: ToastMessage[] }) {
  if (!toasts.length) return null
  return (
    <div className="pointer-events-none fixed right-4 bottom-4 z-50 flex flex-col gap-2 sm:right-6 sm:bottom-6" aria-live="polite">
      {toasts.map(toast => (
        <div
          key={toast.id}
          className="animate-toast-in inline-flex items-center gap-2 rounded-xl border border-teal-500/30 bg-slate-900/95 px-3.5 py-2 text-xs font-medium text-slate-100 shadow-xl backdrop-blur-md dark:border-teal-400/30 dark:bg-[#161c2a]/95"
        >
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-teal-400" />
          <span>{toast.text}</span>
        </div>
      ))}
    </div>
  )
}
