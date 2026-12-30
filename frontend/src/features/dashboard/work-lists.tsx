import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { IncidentStatusLabel, PriorityBadge, StatusLabel } from '@/components/badges'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { type AlertQuery, api, type IncidentQuery } from '@/lib/api'
import { addDays, formatRelative, list, plural, today } from '@/lib/format'
import { CATEGORY_LABEL } from '@/lib/labels'

const ROWS = 6

function ListCard({
  title,
  description,
  to,
  total,
  empty,
  error,
  onRetry,
  children,
}: {
  title: string
  description: string
  to: string
  total: number | undefined
  empty: string
  error: unknown
  onRetry: () => void
  children: ReactNode
}) {
  return (
    <Card>
      <CardHeader
        title={title}
        description={description}
        action={
          Boolean(total) && (
            <Link to={to} className="text-[13px] text-primary hover:underline">
              {total! > ROWS ? `Show all ${total}` : 'Open the list'}
            </Link>
          )
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : total === undefined ? (
        <Skeleton className="mx-5 mb-5 h-40" />
      ) : total === 0 ? (
        <EmptyState className="py-8">
          <p>{empty}</p>
        </EmptyState>
      ) : (
        <ul className="divide-y border-t">{children}</ul>
      )}
    </Card>
  )
}

/** The first alerts of one kind, most urgent on top. */
export function AlertList({
  query,
  ...card
}: {
  title: string
  description: string
  to: string
  empty: string
  query: Partial<AlertQuery>
}) {
  const full: AlertQuery = {
    start: addDays(today(), -364),
    end: today(),
    sort: 'priority',
    page_size: ROWS,
    ...query,
  }
  const { data, error, refetch } = useQuery({
    queryKey: ['alerts', full],
    queryFn: () => api.alerts(full),
    refetchInterval: 5000,
  })
  return (
    <ListCard {...card} total={data?.total} error={data ? null : error} onRetry={() => refetch()}>
      {data?.items.map((alert) => (
        <li key={alert.code} className="px-5 py-3">
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <Link to={`/alerts/${alert.code}`} className="font-medium text-primary hover:underline">
              {CATEGORY_LABEL[alert.category]}
            </Link>
            <PriorityBadge priority={alert.priority} />
            <StatusLabel status={alert.status} />
            {alert.call_active && <span className="text-[13px] font-medium">Call in progress</span>}
          </p>
          {alert.evidence && (
            <p lang={alert.language ?? undefined} className="mt-0.5 truncate">
              {alert.evidence}
            </p>
          )}
          <p className="mt-0.5 text-[13px] text-muted-foreground">
            <span className="font-mono">{alert.code}</span>,{' '}
            {list(alert.telephone?.code, alert.telephone?.block, alert.assigned_to ?? 'Unassigned')},{' '}
            {formatRelative(alert.created_at)}
          </p>
        </li>
      ))}
    </ListCard>
  )
}

export function IncidentList({
  query,
  ...card
}: {
  title: string
  description: string
  to: string
  empty: string
  query: IncidentQuery
}) {
  const full = { ...query, page_size: ROWS }
  const { data, error, refetch } = useQuery({
    queryKey: ['incidents', full],
    queryFn: () => api.incidents(full),
    refetchInterval: 15_000,
  })
  return (
    <ListCard {...card} total={data?.total} error={data ? null : error} onRetry={() => refetch()}>
      {data?.items.map((incident) => (
        <li key={incident.code} className="px-5 py-3">
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <Link to={`/incidents/${incident.code}`} className="font-medium text-primary hover:underline">
              {incident.title}
            </Link>
            <IncidentStatusLabel status={incident.status} waiting={incident.closure_requested_at !== null} />
          </p>
          <p className="mt-0.5 text-[13px] text-muted-foreground">
            <span className="font-mono">{incident.code}</span>, {plural(incident.alert_count, 'alert')},{' '}
            {list(...incident.officers.map((officer) => officer.full_name))}
          </p>
        </li>
      ))}
    </ListCard>
  )
}
