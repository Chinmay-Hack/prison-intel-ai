import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useCallback } from 'react'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Pager } from '@/components/pager'
import { SearchBox } from '@/components/search-box'
import { Card, CardHeader } from '@/components/ui/card'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { api, type AuditQuery } from '@/lib/api'
import { formatDateTime, plural } from '@/lib/format'
import { actionLabel } from '@/lib/labels'
import type { AuditEntry } from '@/lib/types'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'

const PAGE_SIZE = 20
const AREAS = ['alert', 'incident', 'live', 'recording', 'telephone', 'report', 'settings', 'auth', 'profile', 'user', 'facility', 'finding', 'access'] as const
const AREA_OPTIONS = [
  { value: 'all', label: 'All actions' },
  { value: 'alert', label: 'Alerts' },
  { value: 'incident', label: 'Incidents' },
  { value: 'live', label: 'Live sessions' },
  { value: 'recording', label: 'Recordings' },
  { value: 'telephone', label: 'Telephones' },
  { value: 'report', label: 'Report exports' },
  { value: 'settings', label: 'Settings' },
  { value: 'auth', label: 'Sign-ins' },
  { value: 'profile', label: 'Profiles' },
  { value: 'user', label: 'Accounts' },
  { value: 'facility', label: 'Facilities' },
  { value: 'finding', label: 'Findings' },
  { value: 'access', label: 'Refused access' },
] as const

const words = (value: string) => value.replaceAll('_', ' ')

function detailText({ from, to, ...rest }: AuditEntry['detail']): string {
  const parts = Object.entries(rest).map(([key, value]) =>
    // A changed field holds what it was and what it is now.
    value && typeof value === 'object' && 'to' in value && 'from' in value
      ? `${words(key)}: ${value.from || 'empty'} to ${value.to || 'empty'}`
      : `${words(key)}: ${words(String(value))}`,
  )
  if (from && to && typeof from === 'object')
    return `${JSON.stringify(from)} to ${JSON.stringify(to)}`.replace(/["{}]/g, '').replaceAll(':', ' ')
  if (from && to) parts.unshift(`${words(String(from))} to ${words(String(to))}`)
  return parts.join(', ')
}

/** The audit trail. */
export default function AdministrationPage() {
  const [search, update] = useUrlParams()
  const query: AuditQuery = {
    area: oneOf(search.get('area'), AREAS),
    q: search.get('q') || undefined,
    page: pageFrom(search),
    page_size: PAGE_SIZE,
  }
  const { data, error, refetch } = useQuery({
    queryKey: ['audit', query],
    queryFn: () => api.audit(query),
    placeholderData: keepPreviousData,
  })
  const find = useCallback((q: string) => update({ q }), [update])
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">Audit and Security</h1>
        <p className="text-muted-foreground">
          Who did what, and when. Attempts that were refused are listed too.
        </p>
      </div>
      <Card>
        <CardHeader
          title="Audit trail"
          description={
            data
              ? `${plural(data.total, 'entry', 'entries')}. Nobody can edit or delete them, and the database refuses it too.`
              : 'Loading'
          }
          action={
            <div className="flex flex-wrap gap-2">
              <SearchBox
                value={query.q ?? ''}
                onChange={find}
                label="Search the audit trail"
                placeholder="Search person or record ID"
              />
              <Select
                label="Kind of action"
                value={query.area ?? 'all'}
                options={AREA_OPTIONS}
                onValueChange={(area) => update({ area: area === 'all' ? undefined : area })}
                className="w-36"
              />
            </div>
          }
        />
        {error ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : !data ? (
          <Skeleton className="mx-5 mb-5 h-80" />
        ) : data.items.length === 0 ? (
          <EmptyState>
            <p>No entries match.</p>
          </EmptyState>
        ) : (
          <div className="overflow-x-auto border-t">
            <table className="w-full min-w-[820px] text-left">
              <thead className="text-[13px] text-muted-foreground">
                <tr className="border-b">
                  <th className="w-34 py-2 pl-5 font-medium">Time</th>
                  <th className="w-44 py-2 font-medium">User</th>
                  <th className="w-52 py-2 font-medium">Action</th>
                  <th className="w-38 py-2 font-medium">Record</th>
                  <th className="py-2 pr-5 font-medium">Details</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((entry) => (
                  <tr key={entry.id} className="border-b align-top last:border-0">
                    <td className="py-2.5 pl-5 text-[13px] whitespace-nowrap text-muted-foreground tabular-nums">
                      {formatDateTime(entry.created_at)}
                    </td>
                    <td className="py-2.5 pr-3">
                      {entry.user ?? (
                        <span className="text-muted-foreground">
                          {entry.action.startsWith('auth.') ? 'Not signed in' : 'System'}
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pr-3">
                      {actionLabel(entry.action)}
                      {!entry.success && (
                        <span className="ml-2 rounded-sm bg-critical-soft px-1.5 text-xs font-medium text-critical">
                          Refused
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[13px] whitespace-nowrap">
                      {entry.entity_id}
                    </td>
                    <td className="py-2.5 pr-5 text-[13px] text-muted-foreground">
                      {detailText(entry.detail)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager
          page={query.page ?? 1}
          pages={pages}
          onPage={(page) => update({ page: String(page) })}
        />
      </Card>
    </div>
  )
}
