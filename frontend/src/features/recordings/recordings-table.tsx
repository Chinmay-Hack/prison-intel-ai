import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleCheck, LoaderCircle, RotateCw, TriangleAlert } from 'lucide-react'
import { type ReactNode, useEffect, useRef } from 'react'
import { Link, useNavigate } from 'react-router'
import { PriorityBadge } from '@/components/badges'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Pager } from '@/components/pager'
import { Station } from '@/components/station'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { api, errorMessage, type RecordingQuery } from '@/lib/api'
import { formatDateTime, formatDuration, plural } from '@/lib/format'
import { CATEGORY_LABEL, languageLabel } from '@/lib/labels'
import type { RecordingRow } from '@/lib/types'
import { cn } from '@/lib/utils'

/** Refreshes itself while anything is being processed, then updates the rest of the app. */
function useRecordings(query: RecordingQuery) {
  const client = useQueryClient()
  const result = useQuery({
    queryKey: ['recordings', query],
    queryFn: () => api.recordings(query),
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) => (state.data?.in_progress ? 1500 : false),
  })
  const running = result.data?.in_progress ?? 0
  const before = useRef(running)
  useEffect(() => {
    if (running < before.current)
      for (const key of ['overview', 'alerts', 'activity', 'intelligence', 'recording'])
        client.invalidateQueries({ queryKey: [key] })
    before.current = running
  }, [running, client])
  return result
}

export function RecordingsTable({
  title,
  query,
  onPage,
  action,
  empty,
}: {
  title: string
  query: RecordingQuery
  onPage: (page: number) => void
  action?: ReactNode
  empty: string
}) {
  const { data, error, isPlaceholderData, refetch } = useRecordings(query)
  const page = query.page ?? 1
  const size = query.page_size ?? 10
  const pages = data ? Math.max(1, Math.ceil(data.total / size)) : 1

  return (
    <Card>
      <CardHeader
        title={title}
        description={data ? `${plural(data.total, 'recording')} found` : 'Loading'}
        action={action}
      />
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : data?.items.length === 0 ? (
        <EmptyState>
          <p>{empty}</p>
        </EmptyState>
      ) : (
        <div className="overflow-x-auto border-t">
          <table
            className={cn(
              'w-full min-w-[900px] table-fixed text-left transition-opacity',
              isPlaceholderData && 'opacity-60',
            )}
          >
            <thead className="text-[13px] text-muted-foreground">
              <tr className="border-b">
                <th className="py-2 pl-5 font-medium">Recording</th>
                <th className="w-52 py-2 font-medium">Processing</th>
                <th className="w-64 py-2 font-medium">Result</th>
                <th className="w-26 py-2 font-medium">Language</th>
                <th className="w-22 py-2 text-right font-medium">Length</th>
                <th className="w-40 py-2 pr-5 text-right font-medium">Added</th>
              </tr>
            </thead>
            <tbody>
              {data
                ? data.items.map((recording) => <Row key={recording.code} recording={recording} />)
                : Array.from({ length: size }, (_, i) => (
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
      <Pager page={page} pages={pages} onPage={onPage} />
    </Card>
  )
}

function Row({ recording }: { recording: RecordingRow }) {
  const navigate = useNavigate()
  const { code, title, status, alerts } = recording
  const done = status === 'completed'
  const path = `/transcripts/${code}`
  return (
    // The whole row opens the transcript with a mouse; the title link does the same by keyboard.
    <tr
      onClick={done ? () => navigate(path) : undefined}
      className={cn(
        'border-b align-top transition-colors last:border-0',
        done && 'cursor-pointer hover:bg-accent',
      )}
    >
      <td className="py-3 pr-4 pl-5">
        <p className="truncate font-medium">
          {done ? (
            <Link
              to={path}
              onClick={(event) => event.stopPropagation()}
              className="text-primary hover:underline"
            >
              {title}
            </Link>
          ) : (
            title
          )}
        </p>
        <p className="mt-0.5 flex items-center gap-2 text-[13px] text-muted-foreground">
          <span className="font-mono whitespace-nowrap">{code}</span>
          {recording.location && <span className="truncate">{recording.location}</span>}
        </p>
        <Station telephone={recording.telephone} session={recording.session_code} />
      </td>
      <td className="py-3 pr-4">
        <ProcessingState recording={recording} />
      </td>
      <td className="py-3 pr-4">
        {done &&
          (alerts.length ? (
            <ul className="space-y-1">
              {alerts.map((alert) => (
                <li key={alert.code} className="flex items-center gap-2 text-[13px]">
                  <PriorityBadge priority={alert.priority} />
                  <span className="truncate">{CATEGORY_LABEL[alert.category]}</span>
                </li>
              ))}
            </ul>
          ) : (
            <span className="text-[13px] text-muted-foreground">No alert raised</span>
          ))}
      </td>
      <td className="py-3 text-[13px]">{recording.language && languageLabel(recording.language)}</td>
      <td className="py-3 text-right text-[13px] tabular-nums">
        {recording.duration_seconds > 0 && formatDuration(recording.duration_seconds)}
      </td>
      <td className="py-3 pr-5 text-right text-[13px] text-muted-foreground">
        <span className="whitespace-nowrap tabular-nums">{formatDateTime(recording.created_at)}</span>
        {recording.uploaded_by && <span className="block truncate">{recording.uploaded_by}</span>}
      </td>
    </tr>
  )
}

function ProcessingState({ recording }: { recording: RecordingRow }) {
  const { status, stage, progress, error_message: error } = recording
  if (status === 'completed')
    return (
      <span className="inline-flex items-center gap-1.5 text-[13px]">
        <CircleCheck aria-hidden className="size-3.5 text-ok" /> Transcribed
      </span>
    )
  if (status === 'failed')
    return (
      <div className="text-[13px]">
        <p className="flex items-start gap-1.5">
          <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0 text-high" />
          <span>{error ?? 'Processing failed'}</span>
        </p>
        {recording.has_audio && <RetryButton code={recording.code} />}
      </div>
    )
  return (
    <div className="text-[13px]">
      <p className="flex items-center gap-1.5">
        <LoaderCircle aria-hidden className="size-3.5 animate-spin text-primary" />
        {status === 'queued'
          ? 'Waiting to start'
          : stage === 'analyzing'
            ? 'Analyzing the conversation'
            : 'Transcribing'}
      </p>
      {stage === 'transcribing' && (
        <div aria-hidden className="mt-1.5 h-1 w-36 overflow-hidden rounded-full bg-muted">
          <div
            className="h-full bg-primary transition-[width] duration-700"
            style={{ width: `${Math.max(4, (progress ?? 0) * 100)}%` }}
          />
        </div>
      )}
    </div>
  )
}

function RetryButton({ code }: { code: string }) {
  const can = useCan()
  const client = useQueryClient()
  const retry = useMutation({
    mutationFn: () => api.processRecording(code),
    onSettled: () => client.invalidateQueries({ queryKey: ['recordings'] }),
  })
  if (!can('recordings.upload')) return null
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        className="mt-2"
        disabled={retry.isPending}
        onClick={() => retry.mutate()}
      >
        <RotateCw /> Try again
      </Button>
      {retry.error && <p className="mt-1 text-destructive">{errorMessage(retry.error)}</p>}
    </>
  )
}
