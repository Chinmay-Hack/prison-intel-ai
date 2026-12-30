import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { PriorityBadge } from '@/components/badges'
import { ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Signs } from '@/features/alerts/signs'
import { TranscriptRow } from '@/features/transcript/transcript'
import { api } from '@/lib/api'
import { formatDateTime, formatDuration, plural } from '@/lib/format'
import { CATEGORY_LABEL } from '@/lib/labels'
import type { AlertDetail, Assessment } from '@/lib/types'

const OUTCOME: Record<Assessment['outcome'], string> = {
  concern: 'Reported as a concern',
  unclear: 'Noticed, but not enough evidence',
  harmless: 'Weighed and read as harmless',
  not_mentioned: 'No longer mentioned',
}

/** How the software's view of this passage changed while more of the call was heard. */
export function AssessmentHistory({ alert }: { alert: AlertDetail }) {
  if (!alert.assessments.length) return null
  return (
    <Card>
      <CardHeader
        title="How the assessment changed"
        description="Each reading that differed from the one before. Nothing here closes the alert."
      />
      <ol className="divide-y border-t">
        {alert.assessments.map((step, i) => (
          <li key={`${step.created_at}-${i}`} className="px-5 py-3">
            <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="font-medium">{OUTCOME[step.outcome]}</span>
              {step.category && <span>{CATEGORY_LABEL[step.category]}</span>}
              {step.priority && <PriorityBadge priority={step.priority} />}
            </p>
            {step.explanation && <p className="mt-1">{step.explanation}</p>}
            <Signs signs={step.signs} title={false} />
            <p className="mt-1 text-[13px] text-muted-foreground">
              {step.heard_seconds === null
                ? 'After reading the whole recording'
                : `After ${formatDuration(step.heard_seconds)} of the call`}
              , {formatDateTime(step.created_at)}
            </p>
          </li>
        ))}
      </ol>
    </Card>
  )
}

/** Loaded only when asked for, because opening other conversations is written to the audit log. */
export function EarlierCallsCard({ alert }: { alert: AlertDetail }) {
  const [open, setOpen] = useState(false)
  const { data, error, refetch } = useQuery({
    queryKey: ['alert', alert.code, 'earlier-calls'],
    queryFn: () => api.earlierCalls(alert.code),
    enabled: open,
    staleTime: Infinity,
  })
  if (!alert.telephone) return null
  return (
    <Card>
      <CardHeader
        title="Earlier calls of this telephone"
        description={`Expressions from the evidence that were also used before on ${alert.telephone.code}`}
        action={
          !open && (
            <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
              Compare
            </Button>
          )
        }
      />
      {open && (
        <div className="pb-4">
          {error ? (
            <ErrorState error={error} onRetry={() => refetch()} />
          ) : !data ? (
            <Skeleton className="mx-5 h-24" />
          ) : data.echoes.length === 0 ? (
            <p className="px-5 text-muted-foreground">
              {data.calls_compared
                ? `Compared with ${plural(data.calls_compared, 'earlier call')}. None uses the same unusual words.`
                : 'There is no earlier call to compare with.'}
            </p>
          ) : (
            <ul className="divide-y border-y">
              {data.echoes.map((echo) => (
                <li key={echo.recording_code} className="py-2">
                  <p className="flex flex-wrap items-baseline gap-x-3 px-5 text-[13px]">
                    <Link
                      to={`/transcripts/${echo.recording_code}`}
                      className="font-mono text-primary hover:underline"
                    >
                      {echo.recording_code}
                    </Link>
                    <span className="text-muted-foreground">{formatDateTime(echo.recorded_at)}</span>
                    <span>Same words: {echo.words.join(', ')}</span>
                  </p>
                  <ol>
                    {echo.lines.map((line) => (
                      <TranscriptRow key={line.position} line={line} language={line.language} isActive={false} />
                    ))}
                  </ol>
                </li>
              ))}
            </ul>
          )}
          <p className="px-5 pt-3 text-[13px] text-muted-foreground">
            Prison telephones are shared. The same words do not mean the same people, and they prove
            nothing about what was meant.
          </p>
        </div>
      )}
    </Card>
  )
}
