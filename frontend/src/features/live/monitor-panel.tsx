import type { UseMutationResult } from '@tanstack/react-query'
import { LoaderCircle, Pause, Play, Square, Volume2, VolumeX, WifiOff } from 'lucide-react'
import { memo, useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { LiveStateLabel } from '@/features/live/live-label'
import { isOver, type LiveSession, useHeard } from '@/features/live/use-live-session'
import { workText } from '@/features/live/work-text'
import { api, errorMessage } from '@/lib/api'
import { formatDuration, plural } from '@/lib/format'
import { CATEGORY_LABEL, PRIORITY_ON_DARK } from '@/lib/labels'
import { cn } from '@/lib/utils'

type Step = 'pause' | 'resume' | 'stop'
const ON_DARK = 'border-navy-600 bg-transparent text-white hover:bg-navy-800'
/** The sound may run this far from the server's clock before it is moved. */
const DRIFT_SECONDS = 0.6

/** The clock, the outline of the audio and the controls of one session. */
export function MonitorPanel({
  session,
  lost,
  control,
  startWithSound,
}: {
  session: LiveSession
  lost: boolean
  control: UseMutationResult<unknown, Error, Step>
  startWithSound: boolean
}) {
  const heard = useHeard(session)
  const duration = session.duration_seconds ?? 0
  const { state } = session
  const over = isOver(session)
  const controllable = session.can_control && (state === 'running' || state === 'paused' || state === 'disconnected')
  return (
    <section
      aria-label="Session"
      className="rounded-lg bg-navy-900 p-4 text-white shadow-card sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1">
          <LiveStateLabel session={session} className="text-[15px]" />
          <p className="font-mono text-2xl font-medium tabular-nums">
            <span className="sr-only">Elapsed </span>
            {formatDuration(heard)}
            <span className="text-base text-navy-300"> / {formatDuration(duration)}</span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {!over && <Sound session={session} heard={heard} startOn={startWithSound} />}
          {controllable && (
            <>
              <Button
                variant="inverse"
                disabled={control.isPending || state === 'disconnected'}
                onClick={() => control.mutate(state === 'paused' ? 'resume' : 'pause')}
              >
                {state === 'paused' ? <Play /> : <Pause />}
                {state === 'paused' ? 'Resume' : 'Pause'}
              </Button>
              <Button
                variant="outline"
                className={ON_DARK}
                disabled={control.isPending}
                onClick={() => control.mutate('stop')}
              >
                <Square /> Stop
              </Button>
            </>
          )}
        </div>
      </div>

      <div
        role="progressbar"
        aria-label="Audio heard"
        aria-valuemin={0}
        aria-valuemax={Math.round(duration)}
        aria-valuenow={Math.round(heard)}
        aria-valuetext={`${formatDuration(heard)} of ${formatDuration(duration)}`}
        className="relative mt-4 h-20"
      >
        <Outline peaks={session.waveform} />
        {/* Covers what has not been heard, as it would be on a real line. */}
        <div
          className="absolute inset-y-0 right-0 border-l-2 border-white bg-navy-900"
          style={{ left: `${(100 * heard) / (duration || 1)}%` }}
        >
          <div className="mt-[2.4375rem] h-px bg-navy-600" />
        </div>
        {session.alerts.map((alert) => (
          <span
            key={alert.alert_code}
            title={`${CATEGORY_LABEL[alert.category]}, ${formatDuration(alert.start_seconds)}`}
            className={cn('absolute -bottom-1.5 h-1.5 rounded-full', PRIORITY_ON_DARK[alert.priority])}
            style={{
              left: `${(100 * alert.start_seconds) / (duration || 1)}%`,
              width: `${(100 * (alert.end_seconds - alert.start_seconds)) / (duration || 1)}%`,
            }}
          />
        ))}
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-1.5 text-[13px] text-navy-200">
        {over ? (
          <p>
            {plural(session.chunks_processed, 'audio chunk')} transcribed,{' '}
            {plural(session.readings.length, 'analysis', 'analyses')} made
          </p>
        ) : (
          <>
            <Work
              busy={session.transcribing}
              doing="Transcribing the latest audio"
              waiting={state === 'running' ? 'Listening for more speech' : 'Transcription is up to date'}
              queue={session.work?.speech_queue}
            />
            <Work
              busy={session.analyzing}
              doing="Analyzing the conversation so far"
              waiting={session.readings.length ? 'Analysis is up to date' : 'Analysis starts with the first line'}
              queue={session.work?.analysis_queue}
            />
          </>
        )}
        {session.work && workText(session.work).late && (
          <p className="text-white">
            {Math.round(session.work.behind_seconds)} s behind the call. No audio is lost.
          </p>
        )}
        {state === 'disconnected' && (
          <p role="status" className="text-white">
            The audio feed of {session.telephone?.code ?? 'this telephone'} is disconnected. The
            session continues when it is connected again.
          </p>
        )}
        {lost && (
          <p role="status" className="flex items-center gap-1.5 text-white">
            <WifiOff aria-hidden className="size-3.5" /> Connection lost. Trying again
          </p>
        )}
        {!session.can_control && !over && (
          <p>Only {session.started_by} or a senior officer can control this session.</p>
        )}
      </div>
      {control.error && (
        <p role="alert" className="mt-3 rounded-md bg-white px-3 py-2 text-destructive">
          {errorMessage(control.error)}
        </p>
      )}
    </section>
  )
}

function Work({
  busy,
  doing,
  waiting,
  queue,
}: {
  busy: boolean
  doing: string
  waiting: string
  /** Place in the queue while other calls are served first. */
  queue: number | null | undefined
}) {
  return (
    <p className="flex min-w-56 items-center gap-1.5">
      {busy ? (
        <LoaderCircle aria-hidden className="size-3.5 animate-spin text-white" />
      ) : (
        <span aria-hidden className="mx-1 size-1.5 rounded-full bg-navy-300" />
      )}
      {busy ? doing : waiting}
      {queue ? `, place ${queue} in the queue` : ''}
    </p>
  )
}

const BARS = 160

/** Bars across the whole recording. Scaled to its loudest moment, so quiet audio is visible. */
const Outline = memo(function Outline({ peaks }: { peaks: number[] | null }) {
  if (!peaks?.length) return null
  const step = peaks.length / BARS
  const heights = Array.from({ length: BARS }, (_, i) =>
    Math.max(...peaks.slice(Math.floor(i * step), Math.max(Math.floor((i + 1) * step), Math.floor(i * step) + 1))),
  )
  const loudest = Math.max(...heights) || 1
  return (
    <svg
      aria-hidden
      viewBox={`0 0 ${BARS * 4} 100`}
      preserveAspectRatio="none"
      className="size-full fill-navy-300"
    >
      {heights.map((height, i) => {
        const size = Math.max(2, (96 * height) / loudest)
        return <rect key={i} x={i * 4 + 0.7} y={50 - size / 2} width={2.6} height={size} rx={1} />
      })}
    </svg>
  )
})

/** Plays the recording in step with the session. The server's clock leads, the sound follows. */
export function Sound({
  session,
  heard,
  startOn,
  plain = false,
}: {
  session: LiveSession
  heard: number
  startOn: boolean
  /** On a white card instead of the dark panel. */
  plain?: boolean
}) {
  const audio = useRef<HTMLAudioElement>(null)
  const [on, setOn] = useState(startOn)
  const playing = on && session.state === 'running'

  useEffect(() => {
    const element = audio.current
    if (!element) return
    if (!playing) return element.pause()
    // A browser refuses sound until the page has been clicked. The switch then shows "off".
    element.play().catch((error: DOMException) => {
      if (error.name === 'NotAllowedError') setOn(false)
    })
  }, [playing])

  useEffect(() => {
    const element = audio.current
    if (element && playing && Math.abs(element.currentTime - heard) > DRIFT_SECONDS)
      element.currentTime = heard
  }, [playing, heard])

  if (!session.recording_code) return null
  return (
    <>
      <audio ref={audio} src={api.recordingAudioUrl(session.recording_code)} preload="auto" />
      <Button
        variant="outline"
        size={plain ? 'sm' : undefined}
        className={plain ? undefined : ON_DARK}
        aria-pressed={on}
        onClick={() => setOn((now) => !now)}
      >
        {on ? <Volume2 /> : <VolumeX />} {on ? 'Sound on' : 'Sound off'}
      </Button>
    </>
  )
}
