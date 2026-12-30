import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { IncidentStatusLabel, PriorityBadge } from '@/components/badges'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Pager } from '@/components/pager'
import { SearchBox } from '@/components/search-box'
import { StatusTabs } from '@/components/status-tabs'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { CreateIncidentModal } from '@/features/incidents/incident-modals'
import { api, type IncidentQuery } from '@/lib/api'
import { formatDateTime, plural } from '@/lib/format'
import { INCIDENT_STATUS_LABEL } from '@/lib/labels'
import { INCIDENT_STATUSES, type IncidentRow } from '@/lib/types'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'
import { cn } from '@/lib/utils'

const PAGE_SIZE = 10
const SORT_OPTIONS = [
  { value: 'updated', label: 'Last changed' },
  { value: 'newest', label: 'Newest first' },
  { value: 'priority', label: 'Most urgent first' },
] as const
const HOLDERS = [
  { value: 'all', label: 'All incidents' },
  { value: 'mine', label: 'I am responsible' },
  { value: 'awaiting', label: 'Waiting for approval' },
] as const

export default function IncidentsPage() {
  const [search, update] = useUrlParams()
  const [creating, setCreating] = useState(false)
  const opens = useCan()('alerts.respond')
  const holder = search.get('awaiting') === '1' ? 'awaiting' : search.get('mine') === '1' ? 'mine' : 'all'
  const query: IncidentQuery = {
    status: oneOf(search.get('status'), INCIDENT_STATUSES),
    q: search.get('q') || undefined,
    mine: holder === 'mine' || undefined,
    awaiting: holder === 'awaiting' || undefined,
    sort: oneOf(search.get('sort'), ['updated', 'newest', 'priority']) ?? 'updated',
    page: pageFrom(search),
    page_size: PAGE_SIZE,
  }
  const { data, error, isPlaceholderData, refetch } = useQuery({
    queryKey: ['incidents', query],
    queryFn: () => api.incidents(query),
    placeholderData: keepPreviousData,
  })
  const find = useCallback((q: string) => update({ q }), [update])
  const page = query.page ?? 1
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1
  useEffect(() => {
    if (data && !isPlaceholderData && page > pages) update({ page: String(pages) })
  }, [data, isPlaceholderData, page, pages, update])

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[22px] font-semibold tracking-tight">{opens ? 'My Incidents' : 'Incidents'}</h1>
          <p className="text-muted-foreground">
            {opens
              ? 'Investigations you opened, are responsible for or hold an alert of.'
              : 'Related alerts, investigated together by the officers responsible for them.'}
          </p>
        </div>
        {opens && (
          <Button onClick={() => setCreating(true)}>
            <Plus /> New incident
          </Button>
        )}
      </div>
      <Card>
        <CardHeader
          title="All incidents"
          description={data ? `${plural(data.total, 'incident')} found` : 'Loading'}
          action={
            <div className="flex flex-wrap gap-2">
              <SearchBox
                value={query.q ?? ''}
                onChange={find}
                label="Search incidents"
                placeholder="Search ID, title or alert"
              />
              <Select
                label="Which incidents"
                value={holder}
                options={opens ? HOLDERS : HOLDERS.filter((item) => item.value !== 'mine')}
                onValueChange={(value) =>
                  update({
                    mine: value === 'mine' ? '1' : undefined,
                    awaiting: value === 'awaiting' ? '1' : undefined,
                  })
                }
                className="w-48"
              />
              <Select
                label="Sort incidents"
                value={query.sort ?? 'updated'}
                options={SORT_OPTIONS}
                onValueChange={(sort) => update({ sort })}
                className="w-44"
              />
            </div>
          }
        />
        <StatusTabs
          label="Incident status"
          statuses={INCIDENT_STATUSES}
          names={INCIDENT_STATUS_LABEL}
          counts={data?.status_counts}
          value={query.status}
          onChange={(status) => update({ status })}
        />
        {error ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : data?.items.length === 0 ? (
          <EmptyState>
            <p>
              {query.q || query.status || holder !== 'all'
                ? 'No incidents match these filters.'
                : opens
                  ? 'No incidents yet. Create one from an alert, or with New incident.'
                  : 'No incidents yet. Monitoring officers open them.'}
            </p>
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table
              className={cn(
                'w-full min-w-[820px] table-fixed text-left transition-opacity',
                isPlaceholderData && 'opacity-60',
              )}
            >
              <thead className="text-[13px] text-muted-foreground">
                <tr className="border-b">
                  <th className="w-30 py-2 pl-5 font-medium">Priority</th>
                  <th className="py-2 font-medium">Incident</th>
                  <th className="w-36 py-2 font-medium">Status</th>
                  <th className="w-36 py-2 font-medium">Alerts</th>
                  <th className="w-48 py-2 font-medium">Officers</th>
                  <th className="w-34 py-2 pr-5 text-right font-medium">Last changed</th>
                </tr>
              </thead>
              <tbody>
                {data
                  ? data.items.map((incident) => <Row key={incident.code} incident={incident} />)
                  : Array.from({ length: 4 }, (_, i) => (
                      <tr key={i} className="border-b last:border-0">
                        <td colSpan={6} className="px-5 py-3.5">
                          <Skeleton className="h-9" />
                        </td>
                      </tr>
                    ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager page={page} pages={pages} onPage={(next) => update({ page: String(next) })} />
      </Card>
      {creating && <CreateIncidentModal onClose={() => setCreating(false)} />}
    </div>
  )
}

function Row({ incident }: { incident: IncidentRow }) {
  const navigate = useNavigate()
  const path = `/incidents/${incident.code}`
  return (
    // The whole row opens the incident with a mouse; the title does the same by keyboard.
    <tr
      onClick={() => navigate(path)}
      className="cursor-pointer border-b align-top transition-colors last:border-0 hover:bg-accent"
    >
      <td className="py-3 pl-5">
        <PriorityBadge priority={incident.priority} />
      </td>
      <td className="py-3 pr-5">
        <Link
          to={path}
          onClick={(event) => event.stopPropagation()}
          className="font-medium text-primary hover:underline"
        >
          {incident.title}
        </Link>
        <p className="mt-0.5 flex items-center gap-2 font-mono text-[13px] text-muted-foreground">
          {incident.code}
        </p>
      </td>
      <td className="py-3">
        <IncidentStatusLabel status={incident.status} waiting={incident.closure_requested_at !== null} />
      </td>
      <td className="py-3 text-[13px]">
        {plural(incident.alert_count, 'alert')}
        <p className="text-muted-foreground">
          {incident.open_alerts ? `${incident.open_alerts} still open` : 'All resolved'}
        </p>
      </td>
      <td className="py-3 pr-3 text-[13px]">
        {incident.officers.map((officer) => officer.full_name).join(', ')}
      </td>
      <td className="py-3 pr-5 text-right text-[13px] whitespace-nowrap text-muted-foreground tabular-nums">
        {formatDateTime(incident.updated_at)}
      </td>
    </tr>
  )
}
