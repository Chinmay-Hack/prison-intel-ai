import { ChevronDown, ChevronUp, TriangleAlert, WifiOff } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { PriorityBadge } from '@/components/badges'
import { Speaker } from '@/components/speaker'
import { Button } from '@/components/ui/button'
import { CallSides } from '@/features/live/call-sides'
import { LiveTranscript } from '@/features/live/live-transcript'
import { Sound } from '@/features/live/monitor-panel'
import { ListenButton } from '@/features/live/phone-call-panel'
import { isOver, type LiveSession, useHeard, useLiveSession } from '@/features/live/use-live-session'
import { formatDuration, plural } from '@/lib/format'
import { CATEGORY_LABEL, languageLabel } from '@/lib/labels'

/** One call on its telephone's card. It follows the call over a connection of its own. */
export function CallMonitor({ code }: { code: string }) {
  const { session, error, lost } = useLiveSession(code)
  if (session) return <Monitor session={session} lost={lost} />
  return (
    <p className="text-[13px] text-muted-foreground">
      {error ? 'The conversation could not be loaded. The call itself goes on.' : 'Loading the conversation'}
    </p>
  )
}

function Monitor({ session, lost }: { session: LiveSession; lost: boolean }) {
  const [open, setOpen] = useState(false)
  const heard = useHeard(session)
  const { alerts, readings, languages, work } = session
  const latest = readings.at(-1)
  return (
    <div className="space-y-3">
      {lost && (
        <p role="status" className="flex items-center gap-1.5 text-[13px] font-medium">
          <WifiOff aria-hidden className="size-3.5" /> Connection lost. Trying again
        </p>
      )}
      {session.state === 'disconnected' && (
        <p role="status" className="text-[13px] font-medium">
          The audio feed is disconnected. The call continues when it is connected again.
        </p>
      )}
      <CallSides session={session} heard={heard} />
      {alerts.length > 0 && (
        <ul aria-label="Flags" className="space-y-1.5">
          {alerts.toReversed().map((alert) => (
            <li
              key={alert.alert_code}
              className="flex flex-wrap items-center gap-x-2.5 gap-y-1 rounded-md bg-critical-soft px-3 py-2"
            >
              <TriangleAlert aria-hidden className="size-4 text-critical" />
              <Link to={`/alerts/${alert.alert_code}`} className="font-medium hover:underline">
                {CATEGORY_LABEL[alert.category]}
              </Link>
              <PriorityBadge priority={alert.priority} />
              {alert.speakers.map((side) => (
                <Speaker key={side} value={side} />
              ))}
              <span className="font-mono text-[13px]">{formatDuration(alert.start_seconds)}</span>
              <span className="text-[13px] text-muted-foreground">Not verified</span>
            </li>
          ))}
        </ul>
      )}
      <div className="rounded-md bg-muted px-3 py-2">
        <p className="text-[13px] text-muted-foreground">
          AI assessment so far
          {latest && `, after ${formatDuration(latest.heard_seconds)}`}
        </p>
        <p>
          {latest
            ? latest.failed
              ? 'The AI analysis failed. This part was not checked.'
              : (latest.summary ?? (alerts.length ? 'See the flags above.' : 'No concern raised so far.'))
            : 'Waiting for the first lines'}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[13px] text-muted-foreground">
        <Button size="sm" variant="outline" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? <ChevronUp /> : <ChevronDown />} {open ? 'Hide' : 'Show'} transcript
        </Button>
        {session.kind === 'two_phones' && session.state === 'running' && (
          <ListenButton code={session.code} heard={heard} plain />
        )}
        {session.kind === 'prerecorded' && !isOver(session) && <Sound session={session} heard={heard} startOn={false} plain />}
        <span>{plural(session.lines.length, 'line')}</span>
        {languages.length > 0 && <span>{languages.map(languageLabel).join(' + ')}</span>}
        {work?.speech_delay != null && <span>Text after {Math.round(work.speech_delay)} s</span>}
        {work?.analysis_seconds != null && <span>AI took {Math.round(work.analysis_seconds)} s</span>}
      </div>
      {open && <LiveTranscript session={session} />}
    </div>
  )
}
