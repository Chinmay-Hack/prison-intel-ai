import { ArrowRight, BellRing, CircleCheck, Info, LoaderCircle, Play, X } from 'lucide-react'
import { Link } from 'react-router'
import { PriorityBadge, StatusLabel } from '@/components/badges'
import { Speaker } from '@/components/speaker'
import { Translation } from '@/components/translation'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Signs } from '@/features/alerts/signs'
import { isOver, type LiveSession } from '@/features/live/use-live-session'
import {
  CLEARED_TITLE,
  FailedNotice,
  Notice,
  RulesNotice,
  SuggestedReview,
  UNCLEAR_TITLE,
  Weighed,
} from '@/features/transcript/analysis-panel'
import { api } from '@/lib/api'
import { formatDuration, plural } from '@/lib/format'
import { AI_DISCLAIMER, CATEGORY_LABEL, engineLabel } from '@/lib/labels'
import type { LiveAlert, Reading } from '@/lib/types'

/** Tells the officer the moment something was raised, without covering the screen. */
export function NewAlert({ alert, onDismiss }: { alert: LiveAlert; onDismiss: () => void }) {
  return (
    <div
      role="alert"
      className="flex animate-fade-in flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-critical/30 bg-critical-soft px-4 py-3"
    >
      <BellRing aria-hidden className="size-5 text-critical" />
      <p className="min-w-0 flex-1">
        <span className="font-semibold">New alert: {CATEGORY_LABEL[alert.category]}</span>, heard at{' '}
        {formatDuration(alert.start_seconds)}. It is now in the Alert Center for review.
      </p>
      <PriorityBadge priority={alert.priority} />
      <Button asChild size="sm">
        <Link to={`/alerts/${alert.alert_code}`}>
          Review alert <ArrowRight />
        </Link>
      </Button>
      <Button variant="ghost" size="icon" aria-label="Dismiss notification" onClick={onDismiss}>
        <X />
      </Button>
    </div>
  )
}

/** What the analysis understands so far, and how that changed while the call went on. */
export function LiveAnalysis({ session }: { session: LiveSession }) {
  const { alerts, readings, lines } = session
  const latest = readings.at(-1)
  return (
    <Card>
      <CardHeader
        title={
          alerts.length
            ? `${plural(alerts.length, 'passage')} to review`
            : latest
              ? latest.failed
                ? 'The AI analysis failed'
                : 'No concern raised so far'
              : 'Analysis'
        }
        description={latest ? engineLabel(latest.engine) : 'Waiting for the first lines'}
        action={
          session.analyzing && (
            <p className="flex items-center gap-1.5 text-[13px] text-muted-foreground">
              <LoaderCircle aria-hidden className="size-3.5 animate-spin" /> Analyzing
            </p>
          )
        }
      />
      <div className="space-y-5 px-5 pb-5">
        {session.notice && <Notice>{session.notice}</Notice>}
        {latest?.note && <Notice>{latest.note}</Notice>}
        {latest?.failed && <FailedNotice />}
        {latest?.engine === 'development-rules' && <RulesNotice />}
        {latest?.summary && <p>{latest.summary}</p>}
        {alerts.toReversed().map((alert) => (
          <Observation
            key={alert.alert_code}
            alert={alert}
            language={session.language}
            // Afterwards the stored recording has the passage, on the page of the alert.
            passage={
              session.kind === 'two_phones' && session.state === 'running'
                ? api.liveSoundUrl(
                    session.code,
                    alert.start_seconds,
                    Math.min(30, alert.end_seconds - alert.start_seconds + 0.5),
                  )
                : undefined
            }
          />
        ))}
        {latest && !latest.failed && !alerts.length && isOver(session) && (
          <p className="flex items-center gap-1.5 font-medium">
            {session.state === 'ended' && session.end_reason !== 'stopped' ? (
              <>
                <CircleCheck aria-hidden className="size-4 text-ok" /> No alert raised
              </>
            ) : (
              'No alert in the part that was heard. The rest was not checked.'
            )}
          </p>
        )}
        {latest && (
          <>
            <Weighed title={UNCLEAR_TITLE} items={latest.unclear} lines={lines} />
            <Weighed title={CLEARED_TITLE} items={latest.considered} lines={lines} />
          </>
        )}
        <History readings={readings} />
        <p className="flex items-start gap-2 border-t pt-4 text-[13px] text-muted-foreground">
          <Info aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          {AI_DISCLAIMER}
        </p>
      </div>
    </Card>
  )
}

function Observation({
  alert,
  language,
  passage,
}: {
  alert: LiveAlert
  language: string | null
  passage?: string
}) {
  return (
    <article className="rounded-md border border-dashed border-navy-300 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[13px] text-muted-foreground">
            {alert.analysis_engine === 'emergency-phrases'
              ? 'Fixed emergency phrase, not AI'
              : alert.analysis_engine === 'development-rules'
                ? 'Development rules, not AI'
                : 'AI Observation'}
          </p>
          <h3 className="font-semibold">{CATEGORY_LABEL[alert.category]}</h3>
        </div>
        <span className="rounded-sm border px-1.5 text-[11px] leading-5 font-semibold tracking-wide">
          NOT VERIFIED
        </span>
      </div>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        <PriorityBadge priority={alert.priority} />
        <StatusLabel status={alert.status} />
      </p>
      <blockquote className="mt-3 rounded-md bg-muted px-3.5 py-2.5">
        <p lang={language ?? undefined}>{alert.evidence}</p>
        {alert.evidence_translation && (
          <p className="mt-1 text-muted-foreground">
            <Translation>{alert.evidence_translation}</Translation>
          </p>
        )}
        <footer className="mt-1 text-[13px] text-muted-foreground">
          <span className="font-mono">
            {formatDuration(alert.start_seconds)} to {formatDuration(alert.end_seconds)}
          </span>
          {alert.speakers.map((side) => (
            <Speaker key={side} value={side} className="ml-2" />
          ))}
        </footer>
      </blockquote>
      <p className="mt-2.5">{alert.reasoning}</p>
      <Signs signs={alert.signs} />
      {alert.uncertainties.length > 0 && (
        <>
          <h4 className="mt-3 text-[13px] font-medium">What is uncertain</h4>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-muted-foreground marker:text-navy-300">
            {alert.uncertainties.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </>
      )}
      <SuggestedReview text={alert.recommended_review} />
      <div className="mt-3 flex flex-wrap gap-2">
        <Button asChild variant="outline" size="sm">
          <Link to={`/alerts/${alert.alert_code}`}>Review {alert.alert_code}</Link>
        </Button>
        {passage && (
          <Button variant="outline" size="sm" onClick={() => new Audio(passage).play()}>
            <Play /> Play passage
          </Button>
        )}
      </div>
    </article>
  )
}

function outcome({ alert_codes, unclear, considered, failed }: Reading): string {
  if (failed) return 'The AI analysis failed'
  if (alert_codes.length) return `Concern found: ${alert_codes.join(', ')}`
  if (unclear.length) return 'Something noticed, but not enough evidence'
  return considered.length ? 'Strong wording weighed, no concern' : 'No concern'
}

/** Each time the reading changed, with the moment it was reached. Equal readings are one step. */
function History({ readings }: { readings: Reading[] }) {
  const steps = readings
    .map((reading) => ({ at: reading.heard_seconds, text: outcome(reading) }))
    .filter((step, i, all) => step.text !== all[i - 1]?.text)
  if (readings.length < 2) return null
  return (
    <section className="border-t pt-4">
      <h3 className="font-semibold">How the reading changed</h3>
      <p className="text-[13px] text-muted-foreground">
        The whole conversation so far was read {readings.length} times.
      </p>
      <ol className="mt-2 space-y-1">
        {steps.map(({ at, text }) => (
          <li key={at} className="grid grid-cols-[6.5rem_1fr] gap-2">
            <span className="pt-px text-[13px] text-muted-foreground">
              From <span className="font-mono tabular-nums">{formatDuration(at)}</span>
            </span>
            <span>{text}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}
