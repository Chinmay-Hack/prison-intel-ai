import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { api } from '@/lib/api'
import { formatRelative } from '@/lib/format'
import { ACTION_VERB, CATEGORY_LABEL, INCIDENT_VERB } from '@/lib/labels'

const CODE = 'font-mono text-[13px] font-medium text-primary hover:underline'

export function ActivityCard({
  mine = false,
  onOpenAlert,
}: {
  /** The server lists only an officer's own steps, so the title says so. */
  mine?: boolean
  onOpenAlert: (code: string) => void
}) {
  const can = useCan()
  const { data, error, refetch } = useQuery({
    queryKey: ['activity'],
    queryFn: () => api.activity(9),
    refetchInterval: 30_000,
  })
  return (
    <Card>
      <CardHeader title={mine ? 'Your recent activity' : 'Recent officer activity'}
        description="Latest steps on alerts, incidents and live sessions" />
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : (
        <ul className="px-5 pb-4">
          {!data &&
            Array.from({ length: 7 }, (_, i) => (
              <li key={i} className="py-2.5">
                <Skeleton className="h-9" />
              </li>
            ))}
          {data?.length === 0 && (
            <li className="py-8 text-center text-muted-foreground">Nothing has happened yet.</li>
          )}
          {data?.map((item) => (
            <li key={`${item.record}-${item.id}`} className="border-b py-2.5 last:border-0">
              <p>
                <span className="font-medium">{item.actor}</span>{' '}
                {item.record === 'alert'
                  ? ACTION_VERB[item.action]
                  : item.record === 'incident'
                    ? INCIDENT_VERB[item.action]
                    : 'started call'}{' '}
                {item.record === 'alert' ? (
                  <button type="button" onClick={() => onOpenAlert(item.code)} className={CODE}>
                    {item.code}
                  </button>
                ) : can(item.record === 'live' ? 'live.view' : 'alerts.view') ? (
                  <Link
                    to={`/${item.record === 'live' ? 'live' : 'incidents'}/${item.code}`}
                    className={CODE}
                  >
                    {item.code}
                  </Link>
                ) : (
                  <span className="font-mono text-[13px]">{item.code}</span>
                )}
              </p>
              <p className="flex justify-between gap-3 text-[13px] text-muted-foreground">
                <span className="truncate">
                  {item.note ||
                    (item.record === 'alert' ? CATEGORY_LABEL[item.category] : item.title)}
                </span>
                <time dateTime={item.created_at} className="whitespace-nowrap">
                  {formatRelative(item.created_at)}
                </time>
              </p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
