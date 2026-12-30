import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Lock } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { PriorityBadge, StatusLabel, VerdictLabel } from '@/components/badges'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Pager } from '@/components/pager'
import { SearchBox } from '@/components/search-box'
import { Station } from '@/components/station'
import { StatusTabs } from '@/components/status-tabs'
import { Translation } from '@/components/translation'
import { Card, CardHeader } from '@/components/ui/card'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { type AlertQuery, api } from '@/lib/api'
import { formatDateTime, list, plural } from '@/lib/format'
import { CATEGORY_LABEL, STATUS_LABEL } from '@/lib/labels'
import { ALERT_STATUSES, type AlertRow } from '@/lib/types'
import { cn } from '@/lib/utils'
import { useMarkRead, usePageVisible } from './use-notices'

const SORT_OPTIONS = [
  { value: 'newest', label: 'Newest first' },
  { value: 'oldest', label: 'Oldest first' },
  { value: 'priority', label: 'Most urgent first' },
] as const

type Changes = Partial<Record<'q' | 'sort' | 'status' | 'page', string | undefined>>

export function AlertTable({
  title,
  query,
  update,
  onOpen,
  marksRead = false,
}: {
  title: string
  query: AlertQuery & { page_size: number }
  update: (changes: Changes) => void
  onOpen: (code: string) => void
  /** The alerts on the screen count as read by this user. For the Alert Center. */
  marksRead?: boolean
}) {
  const { data, dataUpdatedAt, error, isPlaceholderData, refetch } = useQuery({
    queryKey: ['alerts', query],
    queryFn: () => api.alerts(query),
    placeholderData: keepPreviousData,
    refetchInterval: 5000, // a live session can raise an alert at any moment
  })
  const search = useCallback((q: string) => update({ q }), [update])
  const page = query.page ?? 1
  const pages = data ? Math.max(1, Math.ceil(data.total / query.page_size)) : 1

  // A shared link or a narrower filter can point past the last page.
  useEffect(() => {
    if (data && !isPlaceholderData && page > pages) update({ page: String(pages) })
  }, [data, isPlaceholderData, page, pages, update])

  // Every answer from the server is another chance, so a failed attempt is made up for.
  const { mutate: markRead } = useMarkRead()
  const visible = usePageVisible()
  // Still marked as new until the officer leaves, although the badge has already gone down.
  const [justRead, setJustRead] = useState<string[]>([])
  useEffect(() => {
    if (!marksRead || !visible || !data || isPlaceholderData) return
    const codes = data.items.filter((alert) => alert.unread).map((alert) => alert.code)
    if (!codes.length) return
    markRead(
      { codes },
      { onSuccess: () => setJustRead((before) => [...new Set([...before, ...codes])]) },
    )
  }, [marksRead, visible, data, dataUpdatedAt, isPlaceholderData, markRead])

  return (
    <Card id="alerts" className="scroll-mt-20">
      <CardHeader
        title={title}
        description={data ? `${plural(data.total, 'alert')} found` : 'Loading'}
        action={
          <div className="flex flex-wrap gap-2">
            <SearchBox
              value={query.q ?? ''}
              onChange={search}
              label="Search alerts"
              placeholder="Search ID, text or telephone"
            />
            <Select
              label="Sort alerts"
              value={query.sort ?? 'newest'}
              options={SORT_OPTIONS}
              onValueChange={(sort) => update({ sort: sort === 'newest' ? undefined : sort })}
              className="w-44"
            />
          </div>
        }
      />
      <StatusTabs
        label="Review status"
        statuses={ALERT_STATUSES}
        names={STATUS_LABEL}
        counts={data?.status_counts}
        value={query.status}
        onChange={(status) => update({ status })}
      />

      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : data?.items.length === 0 ? (
        <EmptyState>
          <p>No alerts match these filters.</p>
        </EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table
            className={cn(
              'w-full min-w-[860px] table-fixed text-left transition-opacity',
              isPlaceholderData && 'opacity-60',
            )}
          >
            <thead className="text-[13px] text-muted-foreground">
              <tr className="border-b">
                <th className="w-30 py-2 pl-5 font-medium">Priority</th>
                <th className="w-52 py-2 font-medium">Alert</th>
                <th className="py-2 font-medium">Evidence</th>
                <th className="w-48 py-2 font-medium">Status</th>
                <th className="w-38 py-2 font-medium">Assigned to</th>
                <th className="w-32 py-2 pr-5 text-right font-medium">Raised</th>
              </tr>
            </thead>
            <tbody>
              {data
                ? data.items.map((alert) => (
                    <Row
                      key={alert.code}
                      alert={alert}
                      isNew={alert.unread || justRead.includes(alert.code)}
                      onOpen={() => onOpen(alert.code)}
                    />
                  ))
                : Array.from({ length: query.page_size }, (_, i) => (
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
  )
}

function Row({
  alert,
  isNew,
  onOpen,
}: {
  alert: AlertRow
  isNew: boolean
  onOpen: () => void
}) {
  return (
    // The whole row opens the alert with a mouse; the ID button does the same by keyboard.
    <tr
      onClick={onOpen}
      className="cursor-pointer border-b align-top transition-colors last:border-0 hover:bg-accent"
    >
      <td className="py-3 pl-5">
        <PriorityBadge priority={alert.priority} />
      </td>
      <td className="py-3 pr-4">
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation()
            onOpen()
          }}
          className="font-mono text-[13px] font-medium text-primary hover:underline"
        >
          {alert.code}
        </button>
        {isNew && (
          <span className="ml-2 rounded-sm bg-critical-soft px-1.5 py-0.5 text-xs font-medium text-critical">
            New
          </span>
        )}
        <p className="text-[13px]">{CATEGORY_LABEL[alert.category]}</p>
        <Station telephone={alert.telephone} />
      </td>
      <td className="py-3 pr-5">
        {alert.evidence_restricted ? (
          <p className="flex items-center gap-1.5 text-muted-foreground">
            <Lock aria-hidden className="size-3.5" /> Hidden for your role
          </p>
        ) : (
          <>
            <p lang={alert.language ?? undefined} className="truncate">
              {alert.evidence}
            </p>
            <p className="truncate text-[13px] text-muted-foreground">
              {alert.evidence_translation ? (
                <Translation>{alert.evidence_translation}</Translation>
              ) : (
                list(alert.recording_title, alert.location)
              )}
            </p>
          </>
        )}
      </td>
      <td className="py-3">
        <StatusLabel status={alert.status} />
        {alert.verdict && (
          <p>
            <VerdictLabel verdict={alert.verdict} className="text-[13px] text-muted-foreground" />
          </p>
        )}
      </td>
      <td className="truncate py-3 pr-3 text-[13px]">
        {alert.assigned_to ?? <span className="text-muted-foreground">Unassigned</span>}
        {alert.incident_code && <p className="font-mono text-muted-foreground">{alert.incident_code}</p>}
      </td>
      <td className="py-3 pr-5 text-right text-[13px] whitespace-nowrap text-muted-foreground tabular-nums">
        {formatDateTime(alert.created_at)}
        {alert.call_active && <p className="font-medium text-primary">Call in progress</p>}
      </td>
    </tr>
  )
}
