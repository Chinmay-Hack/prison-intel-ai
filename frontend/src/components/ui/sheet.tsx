import { X } from 'lucide-react'
import { Dialog } from 'radix-ui'
import type { CSSProperties, ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Slide-over panel. Focus trapping, Escape and outside clicks come from Radix Dialog. */
export function Sheet({
  open,
  onOpenChange,
  title,
  side = 'right',
  className,
  closeClassName,
  children,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Announced by screen readers when the panel opens. */
  title: string
  side?: 'left' | 'right'
  className?: string
  closeClassName?: string
  children: ReactNode
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 animate-fade-in bg-navy-950/45" />
        <Dialog.Content
          aria-describedby={undefined}
          style={{ '--sheet-from': side === 'right' ? '32px' : '-32px' } as CSSProperties}
          className={cn(
            'fixed inset-y-0 z-50 flex w-full animate-sheet-in flex-col bg-card shadow-pop outline-none',
            side === 'right' ? 'right-0 max-w-xl' : 'left-0 max-w-64',
            className,
          )}
        >
          <Dialog.Title className="sr-only">{title}</Dialog.Title>
          {children}
          <Dialog.Close
            aria-label="Close panel"
            className={cn(
              'absolute top-3.5 right-4 grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground',
              closeClassName,
            )}
          >
            <X className="size-4.5" />
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
