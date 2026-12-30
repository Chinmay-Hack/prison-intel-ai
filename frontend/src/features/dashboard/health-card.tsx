import { useQuery } from '@tanstack/react-query'
import { CircleCheck, CircleDashed, CircleX, TriangleAlert } from 'lucide-react'
import { ErrorState } from '@/components/feedback'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { COMPONENT_STATUS_LABEL } from '@/lib/labels'
import type { ComponentStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

const LOOK: Record<ComponentStatus, { icon: typeof CircleCheck; color: string }> = {
  operational: { icon: CircleCheck, color: 'text-ok' },
  degraded: { icon: TriangleAlert, color: 'text-high' },
  down: { icon: CircleX, color: 'text-critical' },
  not_configured: { icon: CircleDashed, color: 'text-muted-foreground' },
}

export function HealthCard() {
  const { data, error, refetch } = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 30_000,
  })
  return (
    <Card>
      <CardHeader
        title="System health"
        description={data ? `Live check, ${formatDateTime(data.checked_at)}` : 'Checking'}
      />
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : (
        <ul className="px-5 pb-3">
          {!data &&
            Array.from({ length: 5 }, (_, i) => (
              <li key={i} className="py-2">
                <Skeleton className="h-8" />
              </li>
            ))}
          {data?.components.map(({ key, label, status, detail, latency_ms }) => {
            const { icon: Icon, color } = LOOK[status]
            return (
              <li key={key} className="flex items-start gap-3 border-b py-2.5 last:border-0">
                <Icon aria-hidden className={cn('mt-0.5 size-4 shrink-0', color)} />
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{label}</p>
                  <p className="text-[13px] text-muted-foreground">
                    {detail}
                    {latency_ms !== null && `, ${latency_ms} ms`}
                  </p>
                </div>
                <span className="text-[13px] whitespace-nowrap">
                  {COMPONENT_STATUS_LABEL[status]}
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}
