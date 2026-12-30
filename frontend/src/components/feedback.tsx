import { RotateCw, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/api'
import { cn } from '@/lib/utils'

export function ErrorState({
  error,
  onRetry,
  className,
}: {
  error: unknown
  onRetry: () => void
  className?: string
}) {
  return (
    <div role="alert" className={cn('grid place-items-center gap-3 px-6 py-10 text-center', className)}>
      <TriangleAlert aria-hidden className="size-5 text-high" />
      <p className="max-w-sm">{errorMessage(error)}</p>
      <Button variant="outline" size="sm" onClick={onRetry}>
        <RotateCw /> Try again
      </Button>
    </div>
  )
}

export function EmptyState({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn('grid place-items-center gap-3 px-6 py-12 text-center text-muted-foreground', className)}>
      {children}
    </div>
  )
}
