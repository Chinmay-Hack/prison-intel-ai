import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowRight, Pause, PhoneCall, Play, Square, TriangleAlert } from 'lucide-react'
import { useCallback } from 'react'
import { Link, useNavigate } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { SearchBox } from '@/components/search-box'
import { Station } from '@/components/station'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { AiMonitoring } from '@/features/analysis/ai-monitoring'
import { useCan } from '@/features/auth/use-auth'
import { LiveStateLabel, PhoneCallLabel, SimulatedLabel } from '@/features/live/live-label'
import { CallMonitor } from '@/features/live/call-monitor'
import { LoadCard } from '@/features/live/load-card'
import { WorkStatus } from '@/features/live/work-status'
import { PlaceFilter } from '@/features/telephones/place-filter'
import { placeFrom } from '@/features/telephones/places'
import { FeedButton, TelephoneStatusLabel } from '@/features/telephones/telephone-status'
import { api, errorMessage } from '@/lib/api'
import { formatDuration, formatRelative, list, plural } from '@/lib/format'
import { languageLabel } from '@/lib/labels'
import type { LiveRow, Telephone, TelephoneCall } from '@/lib/types'
import { oneOf, useUrlParams } from '@/lib/url-params'
import { useSave } from '@/lib/use-save'
import { cn } from '@/lib/utils'

const CALL_OPTIONS = [
  { value: 'all', label: 'With and without a call' },
  { value: 'call', label: 'In a call' },
  { value: 'flagged', label: 'In a call with an alert' },
  { value: 'free', label: 'Ready' },
  { value: 'disconnected', label: 'Feed disconnected' },
] as const
const CALL_FILTERS = CALL_OPTIONS.map((option) => option.value)

const inStatus = (phone: Telephone, wanted: (typeof CALL_FILTERS)[number]) =>
  ({
    all: true,
    call: phone.call !== null,
    flagged: (phone.call?.alert_count ?? 0) > 0,
    free: phone.status === 'idle',
    disconnected: !phone.feed_connected,
  })[wanted]

export default function LivePage() {
  const [search, update] = useUrlParams()
  const place = placeFrom(search)
  const facility = search.get('facility') || 'all'
  const wanted = oneOf(search.get('call'), CALL_FILTERS) ?? 'all'
  const q = search.get('q') ?? ''
  const find = useCallback((next: string) => update({ q: next || undefined }), [update])
  const starts = useCan()('monitoring.manage')
  const phones = useQuery({
    queryKey: ['telephones', { wall: true }],
    queryFn: () => api.telephones(),
    refetchInterval: 2000,
  })
  const sessions = useQuery({
    queryKey: ['live-sessions'],
    queryFn: api.liveSessions,
    refetchInterval: 5000,
  })
  const shown = phones.data?.items.filter(
    (phone) =>
      phone.is_active &&
      inStatus(phone, wanted) &&
      (facility === 'all' || phone.prison === facility) &&
      [phone.code, phone.name, phone.block, phone.location, phone.call?.code, phone.call?.name].some(
        (text) => text?.toLowerCase().includes(q.toLowerCase()),
      ) &&
      (!place.telephone || phone.code === place.telephone) &&
      (!place.block || (phone.block === place.block && phone.prison === place.prison)),
  )
  const facilities = [...new Set(phones.data?.items.map((phone) => phone.prison))]
  if (facility !== 'all' && !facilities.includes(facility)) facilities.push(facility)
  // Calls first, so a new one never hides below idle telephones.
  shown?.sort((a, b) => Number(b.call !== null) - Number(a.call !== null))
  return (
    <div className="space-y-5">
      <div>
        <PhoneCallLabel />
        <h1 className="mt-3 text-[22px] font-semibold tracking-tight">
          {starts ? 'Live Monitoring' : 'Live Calls'}
        </h1>
        <p className="max-w-3xl text-muted-foreground">
          {starts ? (
            <>
              Choose a telephone and press Start call. Each side scans its own QR code and taps Start
              Call. Both sides are transcribed and analyzed during the call. Prerecorded examples are under{' '}
              <Link to="/demo" className="text-primary hover:underline">
                Demo and Testing
              </Link>
              .
            </>
          ) : (
            'Every call in progress in your facilities, with its transcript and alerts. Monitoring officers start the calls.'
          )}
        </p>
      </div>

      <Card className="p-4 empty:hidden">
        <AiMonitoring />
      </Card>

      <LoadCard />

      <section aria-label="Telephones" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p>
            {phones.data &&
              `${plural(phones.data.counts.calls, 'call')} now on ${plural(phones.data.counts.active, 'active telephone')}`}
          </p>
          <div className="flex flex-wrap gap-2">
            <SearchBox
              value={q}
              onChange={find}
              label="Search telephones and calls"
              placeholder="Search ID, name or call"
            />
            <Select
              label="Facility"
              value={facility}
              options={[
                { value: 'all', label: 'All facilities' },
                ...facilities.map((name) => ({ value: name, label: name })),
              ]}
              onValueChange={(next) => update({ facility: next === 'all' ? undefined : next })}
              className="max-w-64 min-w-34"
            />
            <PlaceFilter value={place} update={update} />
            <Select
              label="Call status"
              value={wanted}
              options={CALL_OPTIONS}
              onValueChange={(next) => update({ call: next === 'all' ? undefined : next })}
              className="min-w-44"
            />
          </div>
        </div>
        {phones.error && !phones.data ? (
          <Card>
            <ErrorState error={phones.error} onRetry={() => phones.refetch()} />
          </Card>
        ) : !shown ? (
          <Skeleton className="h-64" />
        ) : shown.length === 0 ? (
          <Card>
            <EmptyState>
              <p>No active telephone matches.</p>
              <Button asChild variant="outline">
                <Link to="/telephones">See all telephones</Link>
              </Button>
            </EmptyState>
          </Card>
        ) : (
          <ul className="grid gap-4 md:grid-cols-2 wide:grid-cols-3">
            {shown.map((phone) => (
              <PhoneCard key={phone.code} phone={phone} />
            ))}
          </ul>
        )}
      </section>

      <Card>
        <CardHeader title="Calls" description="In progress, then the latest ones" />
        {sessions.error ? (
          <ErrorState error={sessions.error} onRetry={() => sessions.refetch()} />
        ) : !sessions.data ? (
          <Skeleton className="mx-5 mb-5 h-40" />
        ) : (
          <SessionList rows={[...sessions.data.active, ...sessions.data.recent]} />
        )}
      </Card>
    </div>
  )
}

function PhoneCard({ phone }: { phone: Telephone }) {
  const can = useCan()
  const { code, call, status } = phone
  return (
    <li
      aria-label={code}
      className={cn(
        'flex min-w-0 flex-col gap-3 rounded-lg border bg-card p-4 shadow-card',
        call && 'border-primary md:col-span-2 wide:col-span-3',
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Link to={`/telephones/${code}`} className="font-mono font-semibold hover:underline">
            {code}
          </Link>
          <p className="truncate text-[13px] text-muted-foreground">
            {list(phone.prison, phone.block, phone.location)}
          </p>
        </div>
        {call ? (
          <LiveStateLabel
            session={{ ...call, end_reason: null }}
            className={cn('text-[13px]', call.state === 'running' && 'text-primary')}
          />
        ) : (
          <TelephoneStatusLabel status={status} />
        )}
      </div>
      {call ? (
        <>
          {call.kind === 'prerecorded' && <SimulatedLabel className="self-start" />}
          <CallStatus call={call} />
          {call.state === 'waiting' ? (
            <p>Open the call to show the QR codes.</p>
          ) : (
            <CallMonitor code={call.code} />
          )}
        </>
      ) : (
        <p className="grow text-[13px] text-muted-foreground">
          {phone.monitoring_authorized
            ? phone.last_activity_at
              ? `Last call ${formatRelative(phone.last_activity_at)}`
              : 'No call yet'
            : 'Monitoring is not authorized for this telephone.'}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-1.5">
        {call ? (
          <CallButtons call={call} />
        ) : (
          can('monitoring.manage') && <StartButton phone={phone} />
        )}
        {call?.kind !== 'two_phones' && <FeedButton telephone={phone} />}
      </div>
    </li>
  )
}

/** Opens the call. Only from then on does the number of the telephone let a visitor in. */
function StartButton({ phone }: { phone: Telephone }) {
  const save = useSave()
  const navigate = useNavigate()
  const start = useMutation({
    mutationFn: () => save(api.startCall(phone.code)),
    onSuccess: (session) => navigate(`/live/${session.code}`),
  })
  return (
    <>
      <Button
        size="sm"
        aria-label={`Start a call on ${phone.code}`}
        disabled={phone.status !== 'idle' || !phone.monitoring_authorized || start.isPending}
        onClick={() => start.mutate()}
      >
        <PhoneCall /> Start call
      </Button>
      {start.error && (
        <p role="alert" className="w-full text-[13px] text-destructive">
          {errorMessage(start.error)}
        </p>
      )}
    </>
  )
}

function CallStatus({ call }: { call: TelephoneCall }) {
  return (
    <div className="grow space-y-2">
      <p className="truncate font-medium">{call.name}</p>
      <p className="flex flex-wrap gap-x-4 text-[13px]">
        <span className="font-mono tabular-nums">
          {formatDuration(call.heard_seconds ?? 0)}
          {call.kind === 'prerecorded' && ` / ${formatDuration(call.duration_seconds ?? 0)}`}
        </span>
        {call.state !== 'waiting' && (
          <span>{call.language ? languageLabel(call.language) : 'Detecting the language'}</span>
        )}
        <span className="font-mono text-muted-foreground">{call.code}</span>
      </p>
      {call.alert_count > 0 && (
        <p className="flex items-center gap-1.5 rounded-sm bg-critical-soft px-2 py-1 font-medium">
          <TriangleAlert aria-hidden className="size-4 text-critical" />
          {plural(call.alert_count, 'alert')} to review
        </p>
      )}
      {call.work && <WorkStatus work={call.work} />}
    </div>
  )
}

function CallButtons({ call }: { call: TelephoneCall }) {
  const save = useSave()
  const step = useMutation({
    mutationFn: (name: 'pause' | 'resume' | 'stop') => save(api.liveStep(call.code, name)),
  })
  const { state } = call
  return (
    <>
      <Button asChild size="sm">
        {/* The click that opens the call also allows the browser to play its sound. */}
        <Link to={`/live/${call.code}`} state={{ sound: true }}>
          Open <ArrowRight />
        </Link>
      </Button>
      {call.can_control && call.kind === 'prerecorded' && (state === 'running' || state === 'paused') && (
        <Button
          size="sm"
          variant="outline"
          disabled={step.isPending}
          onClick={() => step.mutate(state === 'paused' ? 'resume' : 'pause')}
        >
          {state === 'paused' ? <Play /> : <Pause />} {state === 'paused' ? 'Resume' : 'Pause'}
        </Button>
      )}
      {call.can_control && state !== 'finishing' && (
        <Button size="sm" variant="outline" disabled={step.isPending} onClick={() => step.mutate('stop')}>
          <Square /> {state === 'waiting' ? 'Cancel' : call.kind === 'two_phones' ? 'End call' : 'Stop'}
        </Button>
      )}
      {step.error && (
        <p role="alert" className="w-full text-[13px] text-destructive">
          {errorMessage(step.error)}
        </p>
      )}
    </>
  )
}

function SessionList({ rows }: { rows: LiveRow[] }) {
  if (!rows.length)
    return (
      <EmptyState>
        <p>No call yet. Start one above.</p>
      </EmptyState>
    )
  return (
    <ul className="divide-y border-t">
      {rows.map((row) => (
        <li
          key={row.code}
          className="grid gap-x-6 gap-y-1 px-5 py-3 sm:grid-cols-[1fr_11rem_9rem_9rem] sm:items-center"
        >
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-x-2.5">
              {row.recording_code || row.kind === 'two_phones' ? (
                <Link to={`/live/${row.code}`} className="font-medium text-primary hover:underline">
                  {row.name}
                </Link>
              ) : (
                <span className="font-medium">{row.name}</span>
              )}
            </p>
            <p className="text-[13px] text-muted-foreground">
              <span className="font-mono">{row.code}</span>,{' '}
              {list(row.started_by, formatRelative(row.started_at))}
            </p>
          </div>
          <Station telephone={row.telephone} />
          <LiveStateLabel
            session={row}
            className={cn(
              'text-[13px]',
              row.state === 'running' ? 'text-primary' : 'text-muted-foreground',
            )}
          />
          <p className="text-[13px]">
            {row.recording_code
              ? plural(row.alert_count, 'alert')
              : row.state === 'waiting'
                ? 'Not begun'
                : 'No conversation stored'}
          </p>
        </li>
      ))}
    </ul>
  )
}
