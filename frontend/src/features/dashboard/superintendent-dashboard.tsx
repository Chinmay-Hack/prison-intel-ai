import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { Link } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { AlertSheet } from '@/features/alerts/alert-sheet'
import { AlertTable } from '@/features/alerts/alert-table'
import { ActivityCard } from '@/features/dashboard/activity-card'
import { CategoryCard } from '@/features/dashboard/category-card'
import { FilterBar } from '@/features/dashboard/filter-bar'
import { KpiStrip } from '@/features/dashboard/kpi-strip'
import { TrendCard } from '@/features/dashboard/trend-card'
import { useDashboardParams } from '@/features/dashboard/use-dashboard-params'
import { api } from '@/lib/api'
import { daysBetween, formatDay, formatRelative } from '@/lib/format'
import type { SuperintendentDashboard as Data } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Figures, PageTitle } from './figures'
import { AlertList, IncidentList } from './work-lists'

/** What is open in every facility, who works on it, and what waits for a decision. */
export function SuperintendentDashboard() {
  const { params, filters, query, update } = useDashboardParams()
  const { data, error, refetch } = useQuery({
    queryKey: ['role-dashboard', 'superintendent'],
    queryFn: api.superintendentDashboard,
    refetchInterval: 5000,
  })
  const overview = useQuery({
    queryKey: ['overview', filters],
    queryFn: () => api.overview(filters),
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
  })
  return (
    <div className="space-y-5">
      <PageTitle title="Operations Overview">
        Open work in your facilities, and the decisions that wait for you.
      </PageTitle>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : (
        <Figures
          label="Waiting for decisions"
          items={
            data && [
              { label: 'Escalated to you', value: data.escalated, to: '/alerts?status=escalated', urgent: true },
              {
                label: 'Closures to approve',
                value: data.awaiting_approval,
                to: '/incidents?awaiting=1',
                urgent: true,
              },
              { label: 'Critical alerts open', value: data.open_critical, urgent: true },
              { label: 'Without an officer', value: data.unassigned, to: '/alerts?assigned=nobody' },
              {
                label: 'All open alerts',
                value: data.open_alerts,
                hint: data.oldest_open_alert && `Oldest from ${formatRelative(data.oldest_open_alert)}`,
              },
              { label: 'Open incidents', value: data.open_incidents, to: '/incidents' },
              { label: 'Calls now', value: data.active_calls, to: '/live' },
              { label: 'Findings to answer', value: data.open_findings, to: '/findings?open=1' },
            ]
          }
        />
      )}
      <Facilities data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <div className="min-w-0 space-y-5">
          <AlertList
            title="Escalated to you"
            description="An officer needs your decision"
            to="/alerts?status=escalated"
            empty="Nothing is escalated."
            query={{ status: 'escalated' }}
          />
          <AlertList
            title="Critical, not yet acknowledged"
            description="Assign these to a monitoring officer first"
            to="/alerts?priority=critical&status=pending"
            empty="No critical alert is waiting."
            query={{ status: 'pending', priority: 'critical' }}
          />
        </div>
        <div className="min-w-0 space-y-5">
          <IncidentList
            title="Closures to approve"
            description="Approve the closure, or ask for further investigation"
            to="/incidents?awaiting=1"
            empty="No closure is waiting."
            query={{ awaiting: true }}
          />
          <Workload />
        </div>
      </div>

      <h2 className="pt-3 text-lg font-semibold tracking-tight">
        Performance, {formatDay(params.start)} to {formatDay(params.end)}
      </h2>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <FilterBar params={params} place={filters} update={update} />
        <Button asChild variant="outline">
          <a href={api.alertExportUrl(query)} download>
            <Download /> Export CSV
          </a>
        </Button>
      </div>
      <div className={cn('space-y-5 transition-opacity', overview.isPlaceholderData && 'opacity-60')}>
        {overview.error && !overview.data ? (
          <Card>
            <ErrorState error={overview.error} onRetry={() => overview.refetch()} />
          </Card>
        ) : (
          <>
            <KpiStrip
              kpis={overview.data?.kpis}
              days={daysBetween(params.start, params.end)}
              onShow={(status) => {
                update({ status, sort: 'priority' })
                document.getElementById('alerts')?.scrollIntoView({ behavior: 'smooth' })
              }}
            />
            <div className="grid gap-5 xl:grid-cols-[1fr_380px]">
              <TrendCard data={overview.data} />
              <CategoryCard
                categories={overview.data?.categories}
                selected={params.category}
                onSelect={(category) => update({ category })}
              />
            </div>
          </>
        )}
      </div>
      <AlertTable
        title="Alerts in this period"
        query={query}
        update={update}
        onOpen={(alert) => update({ alert })}
      />
      <ActivityCard onOpenAlert={(alert) => update({ alert })} />
      <AlertSheet code={params.alert} onClose={() => update({ alert: undefined })} />
    </div>
  )
}

function Facilities({ data }: { data: Data | undefined }) {
  const head = ['Telephones', 'Calls now', 'Open alerts', 'High or critical', 'Without an officer', 'Escalated']
  return (
    <Card>
      <CardHeader title="Facilities" description="Open work in each prison right now" />
      {!data ? (
        <Skeleton className="mx-5 mb-5 h-28" />
      ) : (
        <div className="overflow-x-auto border-t">
          <table className="w-full min-w-[760px] text-left">
            <thead className="text-[13px] text-muted-foreground">
              <tr className="border-b">
                <th className="py-2 pl-5 font-medium">Facility</th>
                {head.map((name) => (
                  <th key={name} className="px-3 py-2 text-right font-medium last:pr-5">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.facilities.map((place) => (
                <tr key={place.name} className="border-b last:border-0">
                  <th scope="row" className="py-2.5 pl-5 font-medium">
                    {place.name}
                  </th>
                  {[
                    place.telephones,
                    place.active_calls,
                    place.open_alerts,
                    place.urgent_alerts,
                    place.unassigned_alerts,
                    place.escalated_alerts,
                  ].map((value, i) => (
                    <td key={head[i]} className="px-3 py-2.5 text-right tabular-nums last:pr-5">
                      {value}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

function Workload() {
  const { data, error, refetch } = useQuery({
    queryKey: ['officers'],
    queryFn: api.officers,
    refetchInterval: 15_000,
  })
  const most = Math.max(1, ...(data?.map((officer) => officer.open_alerts) ?? []))
  return (
    <Card>
      <CardHeader
        title="Officer workload"
        description="Open alerts assigned to each person"
        action={
          <Link to="/reports" className="text-[13px] text-primary hover:underline">
            Officer actions
          </Link>
        }
      />
      {error && !data ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !data ? (
        <Skeleton className="mx-5 mb-5 h-40" />
      ) : (
        <ul className="space-y-3 px-5 pb-5">
          {data.map((officer) => (
            <li key={officer.id}>
              <p className="flex justify-between gap-3">
                <span className="font-medium">
                  {officer.full_name}
                  {!officer.can_be_assigned && (
                    <span className="font-normal text-muted-foreground"> (cannot take new work)</span>
                  )}
                </span>
                <span className="tabular-nums">{officer.open_alerts}</span>
              </p>
              <div aria-hidden className="mt-1 h-1.5 rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-primary"
                  style={{ width: `${(officer.open_alerts / most) * 100}%` }}
                />
              </div>
              <p className="mt-1 text-[13px] text-muted-foreground">
                {officer.pending_alerts} not acknowledged, {officer.open_incidents} open{' '}
                {officer.open_incidents === 1 ? 'incident' : 'incidents'}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
