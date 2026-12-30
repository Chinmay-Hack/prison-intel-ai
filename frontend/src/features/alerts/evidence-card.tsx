import { useQuery } from '@tanstack/react-query'
import { FileText, Play, VolumeOff } from 'lucide-react'
import { useCallback, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { Speaker } from '@/components/speaker'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Player, type PlayerHandle } from '@/features/transcript/player'
import { TranscriptRow } from '@/features/transcript/transcript'
import { api } from '@/lib/api'
import { formatDuration, list } from '@/lib/format'
import { languageLabel } from '@/lib/labels'
import type { AlertDetail } from '@/lib/types'

/** Lines shown before and after the evidence, so it is never read out of context. */
const CONTEXT = 2

/** The original audio beside the passage the alert is based on. */
export function EvidenceCard({ alert }: { alert: AlertDetail }) {
  const player = useRef<PlayerHandle>(null)
  const [active, setActive] = useState<number | null>(null)
  const { data, error, refetch } = useQuery({
    queryKey: ['recording', alert.recording_code],
    queryFn: () => api.recording(alert.recording_code),
  })
  const { start_seconds: start, end_seconds: end, priority } = alert
  const marks = useMemo(() => [{ start, end, priority }], [start, end, priority])
  const lines = data?.lines
  const follow = useCallback(
    (seconds: number) =>
      setActive(
        lines?.find((item) => seconds >= item.start_seconds && seconds < item.end_seconds)
          ?.position ?? null,
      ),
    [lines],
  )

  const cited = data?.findings.find((finding) => finding.alert_code === alert.code)?.lines ?? []
  const excerpt = cited.length
    ? data!.lines.slice(Math.max(0, Math.min(...cited) - CONTEXT), Math.max(...cited) + CONTEXT + 1)
    : []
  const playable = data?.has_audio && data.waveform
  const speakersKnown = excerpt.some((line) => line.speaker && line.speaker !== 'unknown')

  return (
    <Card>
      <CardHeader
        title="Evidence"
        description={list(alert.recording_title, alert.location, languageLabel(alert.language))}
        action={
          playable ? (
            <Button size="sm" onClick={() => player.current?.playRange(start, end)}>
              <Play /> Play evidence, {formatDuration(start)} to {formatDuration(end)}
            </Button>
          ) : (
            <p className="font-mono text-[13px] text-muted-foreground">
              {formatDuration(start)} to {formatDuration(end)}
            </p>
          )
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !data ? (
        <Skeleton className="mx-5 mb-5 h-56" />
      ) : (
        <>
          {playable ? (
            <Player
              ref={player}
              code={data.code}
              peaks={data.waveform!}
              duration={data.duration_seconds}
              marks={marks}
              onTime={follow}
            />
          ) : (
            <p className="flex items-start gap-2 px-5 pb-4 text-muted-foreground">
              <VolumeOff aria-hidden className="mt-0.5 size-4 shrink-0" />
              This demo record has a written transcript but no audio file. Alerts from uploaded
              recordings can be played here.
            </p>
          )}
          {alert.speakers.length > 0 && (
            <p className="flex flex-wrap items-center gap-2 px-5 pb-4 text-[13px] text-muted-foreground">
              Evidence spoken by
              {alert.speakers.map((side) => (
                <Speaker key={side} value={side} />
              ))}
            </p>
          )}
          <ol aria-label="Transcript excerpt" className="divide-y border-t">
            {excerpt.map((line) => (
              <TranscriptRow
                key={line.position}
                line={line}
                language={data.language}
                priority={cited.includes(line.position) ? priority : undefined}
                isActive={line.position === active}
                onSelect={
                  playable ? (item) => player.current?.seek(item.start_seconds, true) : undefined
                }
              />
            ))}
          </ol>
          {!excerpt.length && (
            <blockquote lang={data.language ?? undefined} className="px-5 py-4 text-base">
              {alert.evidence}
            </blockquote>
          )}
          <footer className="flex flex-wrap items-center justify-between gap-3 border-t px-5 py-3">
            <p className="max-w-md text-[13px] text-muted-foreground">
              Shaded lines are the evidence.{' '}
              {speakersKnown
                ? 'A label names the end of the line or a voice. It does not prove who is talking.'
                : 'Speaker: Unknown. Voices are not told apart in this recording.'}
            </p>
            <Button asChild variant="outline" size="sm">
              <Link to={`/transcripts/${alert.recording_code}?focus=${alert.code}`}>
                <FileText /> Full conversation
              </Link>
            </Button>
          </footer>
        </>
      )}
    </Card>
  )
}
