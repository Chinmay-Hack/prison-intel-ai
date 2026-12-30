import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Info, RotateCw } from 'lucide-react'
import type { ReactNode } from 'react'
import { PriorityBadge, ReviewStatusLabel, StatusLabel } from '@/components/badges'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Signs } from '@/features/alerts/signs'
import { useCan } from '@/features/auth/use-auth'
import { api, errorMessage } from '@/lib/api'
import { formatDateTime, formatDuration, formatSize, list, plural } from '@/lib/format'
import { AI_DISCLAIMER, CATEGORY_LABEL, engineLabel, languageLabel } from '@/lib/labels'
import type { Category, Considered, RecordingDetail, Sign, TranscriptLine } from '@/lib/types'

/** Findings, wording that was weighed and dropped, and where the analysis came from. */
export function AnalysisPanel({
  recording,
  onShowLines,
  onOpenAlert,
}: {
  recording: RecordingDetail
  onShowLines: (lines: number[]) => void
  onOpenAlert: (code: string) => void
}) {
  const { findings, analysis, summary, notice } = recording
  const considered = analysis?.considered ?? []
  const engine = analysis?.engine ?? 'demo-seed'
  const at = (lines: number[]) => formatDuration(recording.lines[lines[0]]?.start_seconds ?? 0)

  return (
    <Card>
      <CardHeader
        title={
          findings.length
            ? `${plural(findings.length, 'passage')} to review`
            : analysis?.failed
              ? 'Not analyzed'
              : 'No alert raised'
        }
        description={engineLabel(engine)}
        action={<AnalyzeAgain recording={recording} />}
      />
      <div className="space-y-5 px-5 pb-5">
        {notice && <Notice>{notice}</Notice>}
        {analysis?.note && <Notice>{analysis.note}</Notice>}
        {analysis?.failed && <FailedNotice />}
        {engine === 'development-rules' && <RulesNotice />}
        {summary && <p>{summary}</p>}

        {findings.map((finding) => (
          <article key={finding.alert_code} className="border-t pt-4">
            <h3 className="font-semibold">{CATEGORY_LABEL[finding.category]}</h3>
            <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
              <PriorityBadge priority={finding.priority} />
              <StatusLabel status={finding.status} />
            </p>
            <p className="mt-2.5">{finding.reasoning}</p>
            <Signs signs={finding.signs} />
            {finding.uncertainties.length > 0 && (
              <>
                <h4 className="mt-3 text-[13px] font-medium">What is uncertain</h4>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-muted-foreground marker:text-navy-300">
                  {finding.uncertainties.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </>
            )}
            <SuggestedReview text={finding.recommended_review} />
            <div className="mt-3 flex flex-wrap gap-2">
              {finding.lines.length > 0 && (
                <Button variant="outline" size="sm" onClick={() => onShowLines(finding.lines)}>
                  Go to {at(finding.lines)}
                </Button>
              )}
              <Button variant="ghost" size="sm" onClick={() => onOpenAlert(finding.alert_code)}>
                {finding.alert_code}
              </Button>
            </div>
          </article>
        ))}

        <Weighed title={UNCLEAR_TITLE} items={analysis?.unclear ?? []} lines={recording.lines} />
        <Weighed title={CLEARED_TITLE} items={considered} lines={recording.lines} />

        <p className="flex items-start gap-2 border-t pt-4 text-[13px] text-muted-foreground">
          <Info aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          {AI_DISCLAIMER}
        </p>
      </div>
    </Card>
  )
}

export const UNCLEAR_TITLE = 'Not enough evidence, no alert raised'
export const CLEARED_TITLE = 'Weighed and not flagged'

/** Passages that raised no alert, and why. */
export function Weighed({
  title,
  items,
  lines,
}: {
  title: string
  items: (Considered & { category?: Category; signs?: Sign[] })[]
  lines: TranscriptLine[]
}) {
  if (!items.length) return null
  return (
    <section className="border-t pt-4">
      <h3 className="font-semibold">{title}</h3>
      <ul className="mt-2 space-y-3">
        {items.map((item) => (
          <li key={`${item.category}-${item.lines.join()}`}>
            {item.category && (
              <p className="flex flex-wrap items-center gap-x-3 font-medium">
                {CATEGORY_LABEL[item.category]} <ReviewStatusLabel status="ai_observation" />
              </p>
            )}
            <p className="text-muted-foreground">
              {item.lines.map((number) => `“${lines[number]?.text}”`).join(' ')}
            </p>
            <p className="mt-0.5">{item.reason}</p>
            <Signs signs={item.signs} title={false} />
          </li>
        ))}
      </ul>
    </section>
  )
}

export function SuggestedReview({ text }: { text: string | null }) {
  if (!text) return null
  return (
    <>
      <h4 className="mt-3 text-[13px] font-medium">Suggested review</h4>
      <p className="mt-1 text-[13px]">{text}</p>
    </>
  )
}

export function FailedNotice() {
  return (
    <Notice>
      The AI analysis failed, so no alert here does not mean the conversation is safe. Only fixed
      emergency phrases were checked. Read the transcript, or analyze it again.
    </Notice>
  )
}

export function RulesNotice() {
  return (
    <Notice>
      Fixed patterns made this result, not AI. They know only a few phrasings and miss most real
      concerns, so no alert here does not mean the conversation is safe.
    </Notice>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return <p className="rounded-md bg-medium-soft px-3 py-2.5 text-[13px]">{children}</p>
}

function AnalyzeAgain({ recording }: { recording: RecordingDetail }) {
  const can = useCan()
  const client = useQueryClient()
  const run = useMutation({
    mutationFn: () => api.processRecording(recording.code),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['recording', recording.code] })
      client.invalidateQueries({ queryKey: ['recordings'] })
    },
  })
  if (!can('recordings.upload') || recording.lines.length === 0) return null
  return (
    <div className="text-right">
      <Button variant="outline" size="sm" disabled={run.isPending} onClick={() => run.mutate()}>
        <RotateCw /> {recording.analysis ? 'Analyze again' : 'Analyze'}
      </Button>
      {run.error && <p className="mt-1 text-[13px] text-destructive">{errorMessage(run.error)}</p>}
    </div>
  )
}

export function RecordingFacts({ recording }: { recording: RecordingDetail }) {
  const facts: [string, ReactNode][] = [
    ['Telephone', recording.telephone && list(recording.telephone.code, recording.telephone.block)],
    ['Live session', recording.session_code],
    ['Location', recording.location],
    ['Language', recording.language && languageLabel(recording.language)],
    ['Length', formatDuration(recording.duration_seconds)],
    ['File', recording.original_filename],
    ['Size', recording.size_bytes && formatSize(recording.size_bytes)],
    ['Authorization', recording.authorization_reference],
    ['Added by', recording.uploaded_by],
    ['Added', formatDateTime(recording.created_at)],
    [
      'Transcribed by',
      recording.speech_model === 'demo-seed' ? 'Written by hand' : recording.speech_model,
    ],
    [
      'Processing time',
      recording.has_audio && recording.processing_seconds && `${recording.processing_seconds} s`,
    ],
  ]
  return (
    <Card>
      <CardHeader title="Recording" />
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
  )
}
