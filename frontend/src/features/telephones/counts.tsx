import { Skeleton } from '@/components/ui/skeleton'
import type { TelephoneCounts } from '@/lib/types'

const FIGURES: [keyof TelephoneCounts, string][] = [
  ['total', 'Telephones'],
  ['active', 'Active'],
  ['inactive', 'Inactive'],
  ['connected', 'Feeds connected'],
  ['disconnected', 'Feeds disconnected'],
  ['calls', 'Calls now'],
]

export function Counts({ counts }: { counts: TelephoneCounts | undefined }) {
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border shadow-card sm:grid-cols-3 lg:grid-cols-6">
      {FIGURES.map(([key, label]) => (
        <div key={key} className="flex flex-col-reverse bg-card px-4 py-3">
          <dt className="text-[13px] text-muted-foreground">{label}</dt>
          <dd className="text-2xl font-semibold tracking-tight">
            {counts ? counts[key] : <Skeleton className="h-8 w-10" />}
          </dd>
        </div>
      ))}
    </dl>
  )
}
