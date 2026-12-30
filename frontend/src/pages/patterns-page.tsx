import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { RecurringTable } from '@/features/analysis/recurring-table'
import { FilterBar } from '@/features/dashboard/filter-bar'
import { PageTitle } from '@/features/dashboard/figures'
import { useDashboardParams } from '@/features/dashboard/use-dashboard-params'
import { api } from '@/lib/api'
import { formatDateTime, plural } from '@/lib/format'
import { CATEGORY_LABEL, INCIDENT_STATUS_LABEL, languageLabel } from '@/lib/labels'
import type { IncidentComparison } from '@/lib/types'

export default function PatternsPage() {
  const { params, filters, update } = useDashboardParams()
  const { data, error, refetch } = useQuery({
    queryKey: ['patterns', filters],
    queryFn: () => api.patterns(filters),
    placeholderData: keepPreviousData,
  })
  return (
    <div className="space-y-5">
      <PageTitle title="Patterns and Comparison">
        Counts telephones and categories, never people. A telephone is shared by many callers.
      </PageTitle>
      <FilterBar params={params} place={filters} update={update} />
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader
              title="Recurring patterns"
              description="The same category in more than one conversation of a telephone"
            />
            <RecurringTable rows={data?.recurring} />
          </Card>
          <Card>
            <CardHeader
              title="When flagged calls took place"
              description={data ? `${plural(data.alerts, 'alert')}, by weekday and hour of the call` : 'Loading'}
            />
            {data ? <Hours counts={data.by_hour} /> : <Skeleton className="mx-5 mb-5 h-56" />}
          </Card>
        </>
      )}
      <Compare />
    </div>
  )
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** Darker means more. The number is in every cell that has one. */
function Hours({ counts }: { counts: number[][] }) {
  const most = Math.max(1, ...counts.flat())
  return (
    <div className="overflow-x-auto px-5 pb-5">
      <table className="w-full min-w-[760px] table-fixed border-separate border-spacing-0.5 text-center text-xs">
        <thead className="text-muted-foreground">
          <tr>
            <th className="w-10">
              <span className="sr-only">Day</span>
            </th>
            {Array.from({ length: 24 }, (_, hour) => (
              <th key={hour} className="font-normal tabular-nums">
                {String(hour).padStart(2, '0')}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {counts.map((row, day) => (
            <tr key={DAYS[day]}>
              <th scope="row" className="text-left font-normal text-muted-foreground">
                {DAYS[day]}
              </th>
              {row.map((count, hour) => {
                const share = count / most
                return (
                  <td
                    key={hour}
                    title={`${DAYS[day]}, ${String(hour).padStart(2, '0')}:00 to ${String(hour).padStart(2, '0')}:59: ${plural(count, 'alert')}`}
                    className="h-7 rounded-sm tabular-nums"
                    style={{
                      background: count
                        ? `color-mix(in oklab, var(--color-primary) ${15 + share * 85}%, var(--color-card))`
                        : 'var(--color-muted)',
                      color: share > 0.45 ? 'white' : undefined,
                    }}
                  >
                    {count || ''}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const MOST = 4

function Compare() {
  const [chosen, setChosen] = useState<string[]>([])
  const query = { page_size: 100, sort: 'newest' as const }
  const incidents = useQuery({ queryKey: ['incidents', query], queryFn: () => api.incidents(query) })
  const result = useQuery({
    queryKey: ['comparison', chosen],
    queryFn: () => api.compareIncidents(chosen),
    enabled: chosen.length >= 2,
  })
  return (
    <Card>
      <CardHeader title="Compare incidents" description={`Choose two to ${MOST}`} />
      {incidents.error && !incidents.data ? (
        <ErrorState error={incidents.error} onRetry={() => incidents.refetch()} />
      ) : !incidents.data ? (
        <Skeleton className="mx-5 mb-5 h-40" />
      ) : incidents.data.items.length < 2 ? (
        <EmptyState className="py-8">
          <p>There are not enough incidents to compare yet.</p>
        </EmptyState>
      ) : (
        <div className="grid items-start border-t lg:grid-cols-[340px_1fr]">
          <ul className="max-h-96 divide-y overflow-y-auto border-r">
            {incidents.data.items.map((item) => (
              <li key={item.code}>
                <label className="flex cursor-pointer items-start gap-3 px-5 py-2.5 hover:bg-accent has-checked:bg-accent has-disabled:cursor-default has-disabled:opacity-50">
                  <input
                    type="checkbox"
                    className="mt-0.5 size-4 accent-primary"
                    checked={chosen.includes(item.code)}
                    disabled={!chosen.includes(item.code) && chosen.length >= MOST}
                    onChange={(event) =>
                      setChosen(
                        event.target.checked
                          ? [...chosen, item.code]
                          : chosen.filter((code) => code !== item.code),
                      )
                    }
                  />
                  <span className="min-w-0">
                    <span className="block font-medium">{item.title}</span>
                    <span className="font-mono text-[13px] text-muted-foreground">{item.code}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <div className="min-w-0 overflow-x-auto p-5">
            {chosen.length < 2 ? (
              <p className="text-muted-foreground">Choose at least two incidents to see them side by side.</p>
            ) : result.error ? (
              <ErrorState error={result.error} onRetry={() => result.refetch()} />
            ) : result.data ? (
              <Comparison result={result.data} />
            ) : (
              <Skeleton className="h-48" />
            )}
          </div>
        </div>
      )}
    </Card>
  )
}

function Comparison({ result }: { result: IncidentComparison }) {
  const { items, shared_categories: categories, shared_telephones: phones } = result
  const rows: [string, (item: IncidentComparison['items'][number]) => string][] = [
    ['Status', (item) => INCIDENT_STATUS_LABEL[item.status]],
    ['Opened', (item) => formatDateTime(item.created_at)],
    ['Closed', (item) => (item.resolved_at ? formatDateTime(item.resolved_at) : 'Not yet')],
    ['Alerts', (item) => `${item.alerts}, ${item.confirmed} confirmed by an officer`],
    ['Categories', (item) => item.categories.map((name) => CATEGORY_LABEL[name]).join(', ')],
    ['Telephones', (item) => item.telephone_codes.join(', ') || 'Not recorded'],
    ['Languages', (item) => item.languages.map(languageLabel).join(', ') || 'Unknown'],
  ]
  return (
    <>
      <p className="mb-3 font-medium">
        {categories.length || phones.length
          ? `In common: ${[...categories.map((name) => CATEGORY_LABEL[name]), ...phones].join(', ')}`
          : 'No category or telephone is common to all of them.'}
      </p>
      <table className="w-full min-w-[480px] text-left">
        <thead>
          <tr className="border-b align-top">
            <td />
            {items.map((item) => (
              <th key={item.code} className="py-2 pr-4 font-medium">
                <Link to={`/incidents/${item.code}`} className="text-primary hover:underline">
                  {item.title}
                </Link>
                <span className="block font-mono text-[13px] font-normal text-muted-foreground">{item.code}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, text]) => (
            <tr key={label} className="border-b align-top last:border-0">
              <th scope="row" className="w-28 py-2 font-normal text-muted-foreground">
                {label}
              </th>
              {items.map((item) => (
                <td key={item.code} className="py-2 pr-4">
                  {text(item)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
