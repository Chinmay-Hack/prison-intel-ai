import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, LoaderCircle, TriangleAlert, VolumeOff } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Station } from '@/components/station'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { AlertSheet } from '@/features/alerts/alert-sheet'
import { useCan } from '@/features/auth/use-auth'
import { AnalysisPanel, RecordingFacts } from '@/features/transcript/analysis-panel'
import { Player, type PlayerHandle } from '@/features/transcript/player'
import { Transcript } from '@/features/transcript/transcript'
import { api } from '@/lib/api'
import { PRIORITIES, type Priority, type RecordingDetail } from '@/lib/types'

const isWorking = (recording: RecordingDetail | undefined) =>
  recording?.status === 'queued' || recording?.status === 'processing'

export default function TranscriptPage() {
  const { code = '' } = useParams()
  const client = useQueryClient()
  const { data, error, refetch } = useQuery({
    queryKey: ['recording', code],
    queryFn: () => api.recording(code),
    refetchInterval: ({ state }) => (isWorking(state.data) ? 1500 : false),
  })

  // A finished analysis can add alerts, which other screens count.
  const working = isWorking(data)
  const wasWorking = useRef(false)
  useEffect(() => {
    if (wasWorking.current && !working)
      for (const key of ['recordings', 'overview', 'alerts', 'activity', 'intelligence'])
        client.invalidateQueries({ queryKey: [key] })
    wasWorking.current = working
  }, [working, client])

  return (
    <div className="space-y-5">
      <Button asChild variant="ghost" size="sm" className="-ml-3">
        <Link to="/transcripts">
          <ArrowLeft /> All transcripts
        </Link>
      </Button>
      {error ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : data ? (
        <Conversation key={data.code} recording={data} />
      ) : (
        <Skeleton className="h-[32rem]" />
      )}
    </div>
  )
}

function Conversation({ recording }: { recording: RecordingDetail }) {
  const [search] = useSearchParams()
  const submits = useCan()('findings.submit')
  const player = useRef<PlayerHandle>(null)
  const [active, setActive] = useState<number | null>(null)
  const [openAlert, setOpenAlert] = useState<string>()
  const { lines, findings, waveform, duration_seconds: duration } = recording

  // An alert elsewhere in the app links here with ?focus=<alert id>.
  const linked = findings.find((finding) => finding.alert_code === search.get('focus'))
  const [focused, setFocused] = useState<number | null>(linked?.lines[0] ?? null)

  const evidence = useMemo(() => {
    const cited = new Map<number, Priority>()
    // Least urgent first, so the most urgent finding decides the colour of a shared line.
    for (const priority of PRIORITIES.toReversed())
      for (const finding of findings)
        if (finding.priority === priority) for (const line of finding.lines) cited.set(line, priority)
    return cited
  }, [findings])

  const marks = useMemo(
    () =>
      [...evidence].map(([number, priority]) => ({
        start: lines[number].start_seconds,
        end: lines[number].end_seconds,
        priority,
      })),
    [evidence, lines],
  )

  const follow = useCallback(
    (seconds: number) => {
      const line = lines.find((item) => seconds >= item.start_seconds && seconds < item.end_seconds)
      setActive(line?.position ?? null)
    },
    [lines],
  )

  const playable = recording.has_audio && waveform
  const start = focused === null ? 0 : (lines[focused]?.start_seconds ?? 0)
  useEffect(() => {
    if (start) player.current?.seek(start)
  }, [start])

  return (
    <>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
        <h1 className="text-[22px] font-semibold tracking-tight">{recording.title}</h1>
        <p className="mt-0.5 flex items-center gap-2.5">
          <span className="font-mono text-[13px] text-muted-foreground">{recording.code}</span>
          <Station telephone={recording.telephone} session={recording.session_code} />
        </p>
        </div>
        {submits && (
          <Button asChild variant="outline">
            <Link to={`/findings?recording=${recording.code}`}>Report a finding</Link>
          </Button>
        )}
      </header>

      {recording.status === 'failed' && (
        <Card className="flex items-start gap-2.5 p-4">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-high" />
          <p role="alert">{recording.error_message ?? 'Processing failed.'}</p>
        </Card>
      )}
      {isWorking(recording) && (
        <Card className="flex items-center gap-2.5 p-4">
          <LoaderCircle aria-hidden className="size-4 animate-spin text-primary" />
          <p role="status">
            {recording.stage === 'analyzing'
              ? 'Analyzing the conversation'
              : 'Transcribing the recording'}
          </p>
        </Card>
      )}

      <div className="grid items-start gap-5 xl:grid-cols-[1fr_400px]">
        <div className="min-w-0 space-y-5">
          <Card>
            {playable ? (
              <Player
                ref={player}
                code={recording.code}
                peaks={waveform}
                duration={duration}
                marks={marks}
                onTime={follow}
              />
            ) : (
              <EmptyState className="py-7">
                <VolumeOff aria-hidden className="size-5" />
                <p>
                  {recording.has_audio
                    ? 'The audio can be played once processing finishes.'
                    : 'This demo record has a written transcript but no audio file.'}
                </p>
              </EmptyState>
            )}
          </Card>
          <Transcript
            lines={lines}
            language={recording.language}
            evidence={evidence}
            active={active}
            focused={focused}
            onSelect={playable ? (line) => player.current?.seek(line.start_seconds, true) : undefined}
          />
        </div>
        <div className="min-w-0 space-y-5">
          <AnalysisPanel
            recording={recording}
            onShowLines={([first]) => {
              setFocused(first)
              player.current?.seek(lines[first].start_seconds)
            }}
            onOpenAlert={setOpenAlert}
          />
          <RecordingFacts recording={recording} />
        </div>
      </div>
      <AlertSheet code={openAlert} onClose={() => setOpenAlert(undefined)} />
    </>
  )
}
