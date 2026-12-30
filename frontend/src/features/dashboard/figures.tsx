import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'

export interface Figure {
  label: string
  value: ReactNode
  hint?: ReactNode
  /** Where the number can be acted on. */
  to?: string
  /** Marks a number that waits for this person. */
  urgent?: boolean
}

/** Full rows for every length in use, so that no cell stays empty. */
const COLUMNS: Record<number, string> = {
  5: 'lg:grid-cols-5',
  6: 'sm:grid-cols-3 xl:grid-cols-6',
  8: 'sm:grid-cols-4',
}

/** A strip of numbers. Each one leads to the list behind it when there is one. */
export function Figures({ label, items }: { label: string; items: Figure[] | undefined }) {
  return (
    <section aria-label={label}>
      <dl
        className={cn(
          'grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border shadow-card *:last:odd:col-span-2 lg:*:last:odd:col-span-1',
          COLUMNS[items?.length ?? 6],
        )}
      >
        {!items &&
          Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="bg-card px-4 py-4">
              <Skeleton className="h-14" />
            </div>
          ))}
        {items?.map((item) => (
          <div key={item.label} className="relative bg-card px-4 py-4">
            <dt className="text-[13px] text-muted-foreground">
              {item.to ? (
                <Link to={item.to} className="after:absolute after:inset-0 hover:text-primary hover:underline">
                  {item.label}
                </Link>
              ) : (
                item.label
              )}
            </dt>
            <dd
              className={cn(
                'mt-1.5 text-[28px] leading-none font-semibold tracking-tight tabular-nums',
                item.urgent && Boolean(item.value) && 'text-critical',
              )}
            >
              {typeof item.value === 'number' ? item.value.toLocaleString('en-IN') : item.value}
            </dd>
            {item.hint && <dd className="mt-1.5 text-[13px] text-muted-foreground">{item.hint}</dd>}
          </div>
        ))}
      </dl>
    </section>
  )
}

export function PageTitle({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">{title}</h1>
        <p className="text-muted-foreground">{children}</p>
      </div>
      {action}
    </div>
  )
}
