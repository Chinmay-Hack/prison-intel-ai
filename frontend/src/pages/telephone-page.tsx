import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Pencil } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { AlertTable } from '@/features/alerts/alert-table'
import { useCan } from '@/features/auth/use-auth'
import { EditTelephoneModal } from '@/features/telephones/telephone-modals'
import {
  ActiveButton,
  FeedButton,
  TelephoneStatusLabel,
} from '@/features/telephones/telephone-status'
import { api } from '@/lib/api'
import { addDays, formatDateTime, formatDuration, list, plural, today } from '@/lib/format'
import { languageLabel, SOURCE_LABEL } from '@/lib/labels'
import { ALERT_STATUSES, type TelephoneDetail } from '@/lib/types'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'

const RESULT = { completed: '', failed: 'Failed', processing: 'In progress', queued: 'Waiting' }

export default function TelephonePage() {
  const { code = '' } = useParams()
  const { data, error, refetch } = useQuery({
    queryKey: ['telephone', code],
    queryFn: () => api.telephone(code),
    refetchInterval: 5000,
  })
  return (
    <div className="space-y-5">
      <Button asChild variant="ghost" size="sm" className="-ml-3">
        <Link to="/telephones">
          <ArrowLeft /> All telephones
        </Link>
      </Button>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : data ? (
        <Phone phone={data} />
      ) : (
        <Skeleton className="h-[32rem]" />
      )}
    </div>
  )
}

function Phone({ phone }: { phone: TelephoneDetail }) {
  const can = useCan()
  const navigate = useNavigate()
  const [search, update] = useUrlParams()
  const [editing, setEditing] = useState(false)
  const facts: [string, string][] = [
    ['Prison', phone.prison],
    ['Block', phone.block],
    ['Station number', phone.station_number],
    ['Location', phone.location],
    ['Access number', phone.access_number ?? ''],
    ['Audio feed', phone.feed_connected ? 'Ready for calls' : 'Disconnected'],
    ['Monitoring', phone.monitoring_authorized ? 'Authorized' : 'Not authorized'],
    ['Authorization', phone.authorization_reference],
    ['Registered', formatDateTime(phone.created_at)],
    ['Description', phone.description],
  ]
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-mono text-[22px] font-semibold tracking-tight">{phone.code}</h1>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1">
            {phone.name} <TelephoneStatusLabel status={phone.status} />
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {phone.call && can('live.view') && (
            <Button asChild size="sm">
              <Link to={`/live/${phone.call.code}`}>Open the call</Link>
            </Button>
          )}
          {can('telephones.manage') && (
            <Button size="sm" variant="outline" onClick={() => setEditing(true)}>
              <Pencil /> Edit
            </Button>
          )}
          <FeedButton telephone={phone} />
          <ActiveButton telephone={phone} />
        </div>
      </header>
      <div className="grid items-start gap-5 xl:grid-cols-[1fr_380px]">
        <Card>
          <CardHeader
            title="Calls"
            description={
              phone.call_count > phone.calls.length
                ? `The latest ${phone.calls.length} of ${phone.call_count}`
                : plural(phone.call_count, 'call')
            }
          />
          {phone.calls.length === 0 ? (
            <EmptyState>
              <p>No call from this telephone yet.</p>
            </EmptyState>
          ) : (
            <ul className="max-h-[26rem] divide-y overflow-y-auto border-t">
              {phone.calls.map((call) => (
                <li key={call.recording_code} className="flex justify-between gap-4 px-5 py-2.5">
                  <div className="min-w-0">
                    <Link
                      to={`/transcripts/${call.recording_code}`}
                      className="font-medium text-primary hover:underline"
                    >
                      {call.title}
                    </Link>
                    <p className="text-[13px] text-muted-foreground">
                      <span className="font-mono">{call.session_code ?? call.recording_code}</span>,{' '}
                      {list(
                        SOURCE_LABEL[call.source],
                        call.language && languageLabel(call.language),
                        call.duration_seconds ? formatDuration(call.duration_seconds) : null,
                        RESULT[call.status],
                      )}
                    </p>
                  </div>
                  <p className="shrink-0 text-right text-[13px]">
                    {plural(call.alert_count, 'alert')}
                    <span className="block text-muted-foreground tabular-nums">
                      {formatDateTime(call.recorded_at)}
                    </span>
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <CardHeader title="Station" />
          <dl className="grid grid-cols-[7.5rem_1fr] gap-y-1.5 px-5 pb-5">
            {facts.map(
              ([label, value]) =>
                value && (
                  <div key={label} className="contents">
                    <dt className="text-muted-foreground">{label}</dt>
                    <dd className="min-w-0 break-words">{value}</dd>
                  </div>
                ),
            )}
          </dl>
        </Card>
      </div>
      {can('alerts.view') && (
        <AlertTable
          title="Alerts from this telephone"
          query={{
            start: addDays(today(), -364),
            end: today(),
            telephone: phone.code,
            status: oneOf(search.get('status'), ALERT_STATUSES),
            q: search.get('q') || undefined,
            sort: oneOf(search.get('sort'), ['newest', 'oldest', 'priority']) ?? 'newest',
            page: pageFrom(search),
            page_size: 8,
          }}
          update={update}
          onOpen={(alert) => navigate(`/alerts/${alert}`)}
        />
      )}
      {editing && <EditTelephoneModal telephone={phone} onClose={() => setEditing(false)} />}
    </>
  )
}
