import { ArrowLeft, FileText, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Station } from '@/components/station'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { CallSides } from '@/features/live/call-sides'
import { LiveAnalysis, NewAlert } from '@/features/live/live-analysis'
import { JoinPanel } from '@/features/live/join-panel'
import { PhoneCallLabel, SimulatedLabel } from '@/features/live/live-label'
import { LiveTranscript } from '@/features/live/live-transcript'
import { MonitorPanel } from '@/features/live/monitor-panel'
import { PhoneCallPanel } from '@/features/live/phone-call-panel'
import { isOver, type LiveSession, useHeard, useLiveSession } from '@/features/live/use-live-session'
import { liveStateLabel } from '@/lib/labels'

export default function LiveSessionPage() {
  const { code = '' } = useParams()
  const live = useLiveSession(code)
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button asChild variant="ghost" size="sm" className="-ml-3">
          <Link to="/live">
            <ArrowLeft /> All telephones
          </Link>
        </Button>
        {live.session &&
          (live.session.kind === 'two_phones' ? <PhoneCallLabel /> : <SimulatedLabel />)}
      </div>
      {live.session ? (
        <Session key={code} {...live} session={live.session} />
      ) : live.error ? (
        <Card>
          <ErrorState error={live.error} onRetry={() => live.refetch()} />
        </Card>
      ) : (
        <Skeleton className="h-[32rem]" />
      )}
    </div>
  )
}

function Session({
  session,
  lost,
  control,
}: Omit<ReturnType<typeof useLiveSession>, 'session'> & { session: LiveSession }) {
  const { state } = useLocation()
  const heard = useHeard(session)
  // Only alerts raised while this page is open are news.
  const [known, setKnown] = useState(() => session.alerts.map((alert) => alert.alert_code))
  const two_phones = session.kind === 'two_phones'
  // A place is free, or a phone is gone and may have to be replaced.
  const joining =
    two_phones &&
    session.can_control &&
    (session.state === 'waiting' ||
      (session.state === 'running' && session.phones.some((phone) => phone.state !== 'connected')))
  const fresh = session.alerts.findLast((alert) => !known.includes(alert.alert_code))

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-semibold tracking-tight">{session.name}</h1>
          <p className="mt-0.5 flex flex-wrap items-center gap-2.5 text-[13px] text-muted-foreground">
            <Station telephone={session.telephone} />
            <span className="font-mono">{session.code}</span>
          </p>
        </div>
        {isOver(session) && session.recording_code && (
          <Button asChild variant="outline">
            <Link to={`/transcripts/${session.recording_code}`}>
              <FileText /> Play back and read again
            </Link>
          </Button>
        )}
      </header>
      <p role="status" className="sr-only">
        Session {liveStateLabel(session).toLowerCase()}
      </p>

      {session.state === 'failed' && (
        <Card className="flex items-start gap-2.5 p-4">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-high" />
          <p role="alert">
            {session.error_message ?? 'The session failed.'} Everything heard before that is kept
            below.
          </p>
        </Card>
      )}
      {two_phones && !session.recording_code ? (
        <>
          <PhoneCallPanel session={session} lost={lost} control={control} />
          {joining && <JoinPanel session={session} />}
          <CallSides session={session} heard={heard} />
          {isOver(session) && (
            <Card>
              <EmptyState>
                <p>The two phones were never connected, so nothing was recorded.</p>
              </EmptyState>
            </Card>
          )}
        </>
      ) : session.recording_code ? (
        <>
          {two_phones ? (
            <PhoneCallPanel session={session} lost={lost} control={control} />
          ) : (
            <MonitorPanel
              session={session}
              lost={lost}
              control={control}
              startWithSound={Boolean((state as { sound?: boolean } | null)?.sound)}
            />
          )}
          {joining && <JoinPanel session={session} />}
          <CallSides session={session} heard={heard} />
          {fresh && (
            <NewAlert
              key={fresh.alert_code}
              alert={fresh}
              onDismiss={() => setKnown(session.alerts.map((alert) => alert.alert_code))}
            />
          )}
          <div className="grid items-start gap-5 xl:grid-cols-[1fr_440px]">
            <LiveTranscript session={session} />
            <LiveAnalysis session={session} />
          </div>
        </>
      ) : (
        <Card>
          <EmptyState>
            <p>This older demo session stored no conversation.</p>
          </EmptyState>
        </Card>
      )}
    </>
  )
}
