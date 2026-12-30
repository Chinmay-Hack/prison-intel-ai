import { cn } from '@/lib/utils'

/** Status filter with a count on each choice. */
export function StatusTabs<T extends string>({
  label,
  statuses,
  names,
  counts,
  value,
  onChange,
}: {
  /** Read by screen readers. */
  label: string
  statuses: readonly T[]
  names: Record<T, string>
  counts: Record<T, number> | undefined
  value: T | undefined
  onChange: (value: T | undefined) => void
}) {
  const total = counts && statuses.reduce((sum, status) => sum + counts[status], 0)
  return (
    <div
      role="group"
      aria-label={label}
      className="flex gap-5 overflow-x-auto overflow-y-hidden border-b px-5"
    >
      {[undefined, ...statuses].map((status) => (
        <button
          key={status ?? 'all'}
          type="button"
          aria-pressed={value === status}
          onClick={() => onChange(status)}
          className={cn(
            'border-b-2 border-transparent py-2 whitespace-nowrap text-muted-foreground hover:text-foreground',
            value === status && 'border-primary font-medium text-foreground',
          )}
        >
          {status ? names[status] : 'All'}{' '}
          <span className="font-normal text-muted-foreground tabular-nums">
            {status ? counts?.[status] : total}
          </span>
        </button>
      ))}
    </div>
  )
}
