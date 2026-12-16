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
          className="animate-toast-in panel inline-flex items-center gap-2 px-3.5 py-2 text-sm font-medium"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0 text-accent" aria-hidden />
          <span>{toast.text}</span>
        </div>
      ))}
    </div>
  )
}
