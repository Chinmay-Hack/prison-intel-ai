import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Download, Printer } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { IncidentStatusLabel, PriorityBadge } from '@/components/badges'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { FilterBar } from '@/features/dashboard/filter-bar'
import { useDashboardParams } from '@/features/dashboard/use-dashboard-params'
import { type AlertFilters, api } from '@/lib/api'
import { formatDateTime, formatDay, formatDuration, list } from '@/lib/format'
import { CATEGORY_LABEL, END_LABEL } from '@/lib/labels'
import type { PlaceReport, Report, ReportSection } from '@/lib/types'
import { cn } from '@/lib/utils'

const SESSION_STATUS = { active: 'In progress', completed: 'Finished', failed: 'Failed' }

export default function ReportsPage() {
  const { params, filters, update } = useDashboardParams()
  const { data, error, isPlaceholderData, refetch } = useQuery({
    queryKey: ['report', filters],
    queryFn: () => api.report(filters),
    placeholderData: keepPreviousData,
  })
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[22px] font-semibold tracking-tight">Reports</h1>
          <p className="text-muted-foreground">
            {formatDay(params.start)} to {formatDay(params.end)}. No report contains conversation
            text.
          </p>
        </div>
        <Button variant="outline" onClick={() => window.print()} className="print:hidden">
          <Printer /> Print
        </Button>
      </div>
      <div className="print:hidden">
        <FilterBar params={params} place={filters} update={update} />
      </div>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : data ? (
        <div className={cn('space-y-5 transition-opacity', isPlaceholderData && 'opacity-60')}>
          <Sections report={data} filters={filters} />
        </div>
      ) : (
        <Skeleton className="h-[40rem]" />
      )}
    </div>
  )
}

function Sections({ report, filters }: { report: Report; filters: AlertFilters }) {
  const can = useCan()
  const reviews = can('alerts.view')
  const place = (row: PlaceReport) => [
    row.conversations,
    row.live_calls,
    row.minutes,
    row.flagged,
    row.alerts,
    row.urgent,
    row.pending,
  ]
  const PLACE = ['Calls', 'Live', 'Minutes', 'Flagged', 'Alerts', 'High or critical', 'Pending']
  return (
    <>
      <Table
        section="telephones"
        title="By telephone"
        filters={filters}
        head={['Telephone', 'Block', ...PLACE]}
        text={2}
        rows={report.telephones.map((row) => [
          row.telephone_code ? (
            <span key="code">
              <span className="font-mono">{row.telephone_code}</span>
              <span className="block text-[13px] text-muted-foreground">{row.name}</span>
            </span>
          ) : (
            'No telephone recorded'
          ),
          row.telephone_code && list(row.block, row.prison),
          ...place(row),
        ])}
      />
      <Table
        section="blocks"
        title="By block"
        filters={filters}
        head={['Block', 'Prison', ...PLACE]}
        text={2}
        rows={report.blocks.map((row) => [row.block, row.prison, ...place(row)])}
      />
      <Table
        section="categories"
        title="By category"
        description="What the analysis raised, and what officers concluded"
        filters={filters}
        head={['Category', 'Alerts', 'Critical', 'High', 'Pending', 'Resolved', 'Confirmed by officer', 'Not confirmed']}
        text={1}
        rows={report.categories.map((row) => [
          CATEGORY_LABEL[row.category],
          row.total,
          row.by_priority.critical,
          row.by_priority.high,
          row.by_status.pending,
          row.by_status.resolved,
          row.confirmed,
          row.not_confirmed,
        ])}
      />
      <Table
        section="pending"
        title="Pending reviews"
        description="Oldest first"
        filters={filters}
        empty="Nothing is waiting for a review."
        head={['Alert', 'Priority', 'Category', 'Telephone', 'Assigned to', 'Raised']}
        text={6}
        rows={report.pending.map((row) => [
          reviews ? (
            <Link key="link" to={`/alerts/${row.alert_code}`} className="font-mono text-primary hover:underline">
              {row.alert_code}
            </Link>
          ) : (
            row.alert_code
          ),
          <PriorityBadge key="priority" priority={row.priority} />,
          CATEGORY_LABEL[row.category],
          list(row.telephone_code, row.block) || 'Not recorded',
          row.assigned_to ?? 'Unassigned',
          formatDateTime(row.created_at),
        ])}
      />
      <Table
        section="incidents"
        title="Incidents"
        filters={filters}
        empty="No incident was opened in this period."
        head={['Incident', 'Status', 'Alerts', 'Telephones', 'Officers', 'Opened', 'Resolved']}
        text={7}
        rows={report.incidents.map((row) => [
          <span key="incident">
            {reviews ? (
              <Link to={`/incidents/${row.code}`} className="font-mono text-primary hover:underline">
                {row.code}
              </Link>
            ) : (
              <span className="font-mono">{row.code}</span>
            )}{' '}
            <span className="block text-[13px]">{row.title ?? 'Title hidden for your role'}</span>
          </span>,
          <IncidentStatusLabel key="status" status={row.status} />,
          row.alert_codes.length,
          row.telephone_codes.join(', ') || 'Not recorded',
          row.officers.join(', ') || 'Nobody',
          formatDateTime(row.created_at),
          row.resolved_at ? formatDateTime(row.resolved_at) : 'Not yet',
        ])}
      />
      {report.officers && (<Table
        section="officers"
        title="Officer actions"
        description="Everything done in this period. The telephone, category and priority filters do not apply."
        filters={filters}
        empty="No officer action in this period."
        head={['Officer', 'Acknowledged', 'Assigned', 'Findings', 'Remarks', 'Escalated', 'Resolved', 'Reopened', 'Incidents opened', 'Calls started']}
        text={1}
        rows={report.officers.map((row) => [
          <span key="officer">
            {row.officer}
            <span className="block text-[13px] text-muted-foreground">{row.role}</span>
          </span>,
          row.acknowledged,
          row.assigned,
          row.findings,
          row.remarks,
          row.escalated,
          row.resolved,
          row.reopened,
          row.incidents_opened,
          row.sessions_started,
        ])}
      />)}
      <Table
        section="monitoring"
        title="Monitoring activity"
        description="Calls between two phones and prerecorded demonstrations, newest first"
        filters={filters}
        empty="No call was monitored in this period."
        head={['Session', 'Telephone', 'Started by', 'Started', 'Status', 'Heard', 'Alerts']}
        text={5}
        rows={report.monitoring.map((row) => [
          <span key="code" className="font-mono whitespace-nowrap">
            {row.session_code}
          </span>,
          list(row.telephone_code, row.block) || 'Not recorded',
          row.started_by,
          formatDateTime(row.started_at),
          row.end_reason ? END_LABEL[row.end_reason] : SESSION_STATUS[row.status],
          row.heard_seconds === null ? '' : formatDuration(row.heard_seconds),
          row.alerts,
        ])}
      />
    </>
  )
}

function Table({
  section,
  title,
  description,
  filters,
  head,
  text,
  rows,
  empty = 'No records in this period.',
}: {
  section: ReportSection
  title: string
  description?: string
  filters: AlertFilters
  head: string[]
  /** This many columns hold text. The others hold numbers and align right. */
  text: number
  rows: ReactNode[][]
  empty?: string
}) {
  const align = (column: number) =>
    cn('px-3 first:pl-5 last:pr-5', column >= text && 'text-right tabular-nums')
  return (
    <Card className="print:break-inside-avoid">
      <CardHeader
        title={title}
        description={description}
        action={
          <Button asChild size="sm" variant="outline" className="print:hidden">
            <a href={api.reportUrl(section, filters)} download aria-label={`Download ${title} as CSV`}>
              <Download /> CSV
            </a>
          </Button>
        }
      />
      {rows.length === 0 ? (
        <EmptyState className="py-8">
          <p>{empty}</p>
        </EmptyState>
      ) : (
        <div className="max-h-[32rem] overflow-auto border-t print:max-h-none">
          <table className="w-full min-w-[760px] text-left">
            <thead className="sticky top-0 bg-card text-[13px] text-muted-foreground">
              <tr className="border-b">
                {head.map((name, column) => (
                  <th key={name} className={cn('py-2 font-medium', align(column))}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((cells, row) => (
                <tr key={row} className="border-b align-top last:border-0">
                  {cells.map((cell, column) => (
                    <td key={head[column]} className={cn('py-2', align(column))}>
                      {cell}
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
