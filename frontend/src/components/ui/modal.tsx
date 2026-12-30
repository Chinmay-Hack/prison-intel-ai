import { X } from 'lucide-react'
import { Dialog } from 'radix-ui'
import type { ReactNode } from 'react'

/** Centred window. Render it only while it is needed, so each opening starts empty. */
export function Modal({
  title,
  description,
  onClose,
  children,
}: {
  title: string
  description: ReactNode
  onClose: () => void
  children: ReactNode
}) {
  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 grid animate-fade-in place-items-center overflow-y-auto bg-navy-950/45 p-4">
          <Dialog.Content className="relative w-full max-w-xl rounded-lg bg-card p-5 shadow-pop outline-none">
            <Dialog.Title className="pr-10 text-lg font-semibold tracking-tight">
              {title}
            </Dialog.Title>
            <Dialog.Description className="mt-1 pr-10 text-muted-foreground">
              {description}
            </Dialog.Description>
            {children}
            <Dialog.Close
              aria-label="Close"
              className="absolute top-3.5 right-3.5 grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground"
            >
              <X className="size-4.5" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
