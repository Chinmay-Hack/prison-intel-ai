import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { CATEGORY_LABEL } from '@/lib/labels'
import type { Category, CategoryCount } from '@/lib/types'
import { cn } from '@/lib/utils'

/** Ranked bars. Choosing a row filters the whole dashboard. */
export function CategoryCard({
  categories,
  selected,
  onSelect,
}: {
  categories: CategoryCount[] | undefined
  selected?: Category
  onSelect: (category: Category | undefined) => void
}) {
  const largest = Math.max(1, ...(categories ?? []).map((item) => item.total))
  return (
    <Card className="flex flex-col">
      <CardHeader title="Category distribution" description="Select a category to filter" />
      <ul className="flex gap-5 px-5 pb-1 text-[13px] text-muted-foreground">
        <li className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-[3px] bg-chart" /> Open
        </li>
        <li className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-[3px] bg-chart-soft" /> Resolved
        </li>
      </ul>
      <ul className="flex flex-1 flex-col justify-around px-3 pb-3">
        {!categories &&
          Array.from({ length: 7 }, (_, i) => (
            <li key={i} className="px-2 py-2">
              <Skeleton className="h-6" />
            </li>
          ))}
        {categories?.map(({ category, total, open }) => {
          const isSelected = category === selected
          return (
            <li key={category}>
              <button
                type="button"
                aria-pressed={isSelected}
                title={`${open} open, ${total - open} resolved`}
                onClick={() => onSelect(isSelected ? undefined : category)}
                className={cn(
                  'block w-full rounded-md px-2 py-1.5 text-left transition-colors hover:bg-accent',
                  isSelected && 'bg-secondary',
                )}
              >
                <span className="flex justify-between gap-3 text-[13px]">
                  <span className={cn(isSelected && 'font-medium')}>{CATEGORY_LABEL[category]}</span>
                  <span className="font-medium tabular-nums">{total}</span>
                </span>
                <span aria-hidden className="mt-1 flex h-2 gap-0.5">
                  {open > 0 && (
                    <span
                      style={{ width: `${(open / largest) * 100}%` }}
                      className={cn('bg-chart', open === total && 'rounded-r-sm')}
                    />
                  )}
                  {total > open && (
                    <span
                      style={{ width: `${((total - open) / largest) * 100}%` }}
                      className="rounded-r-sm bg-chart-soft"
                    />
                  )}
                </span>
                <span className="sr-only">
                  {open} open, {total - open} resolved
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
