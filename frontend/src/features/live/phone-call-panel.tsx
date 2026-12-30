import { PhoneOff, Volume2, VolumeX, WifiOff } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { LiveStateLabel } from '@/features/live/live-label'
import { isOver, type LiveSession, useHeard } from '@/features/live/use-live-session'
import { WorkStatus } from '@/features/live/work-status'
import { api, errorMessage } from '@/lib/api'
import { formatDuration } from '@/lib/format'
import { SIDE_LABEL } from '@/lib/labels'

/** The state, the clock and the controls of a call between two phones. */
export function PhoneCallPanel({
  session,
  lost,
  control,
}: {
  session: LiveSession
  lost: boolean
  control: { isPending: boolean; error: Error | null; mutate: (step: 'stop') => void }
}) {
  const heard = useHeard(session)
  const { state, phones, work } = session
  const talking = state === 'running'
  const voices = phones.length === 2 && phones.every((phone) => phone.link === 'connected' && phone.state === 'connected')
  const trouble = phones.filter((phone) => phone.missing_seconds >= 1)
  return (
    <section aria-label="Call" className="rounded-lg bg-navy-900 p-4 text-white shadow-card sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1">
          <LiveStateLabel session={session} className="text-[15px]" />
          <p className="font-mono text-2xl font-medium tabular-nums">
            <span className="sr-only">Duration </span>
            {formatDuration(heard)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {talking && <ListenButton code={session.code} heard={heard} />}
          {session.can_control && (talking || state === 'waiting') && (
            <Button variant="inverse" disabled={control.isPending} onClick={() => control.mutate('stop')}>
              <PhoneOff /> {talking ? 'End call' : 'Cancel call'}
            </Button>
          )}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-start gap-x-8 gap-y-1.5 text-[13px] text-navy-200">
        {state === 'waiting' && <p>Nothing is recorded before both sides have joined.</p>}
        {talking && (
          <p role="status" className={voices ? undefined : 'font-medium text-white'}>
            {voices
              ? 'The two phones hear each other.'
              : 'The phones are still connecting their voices. If this stays, they may be kept apart by the Wi-Fi.'}
          </p>
        )}
        {work && !isOver(session) && (
          <WorkStatus work={work} className="text-navy-200 [&_.text-foreground]:text-white [&_.text-primary]:text-white" />
        )}
        {trouble.map((phone) => (
          <p key={phone.side} role="status" className="font-medium text-white">
            {Math.round(phone.missing_seconds)} s of sound missing from {SIDE_LABEL[phone.side]}.
          </p>
        ))}
        {lost && (
          <p role="status" className="flex items-center gap-1.5 text-white">
            <WifiOff aria-hidden className="size-3.5" /> Connection lost. Trying again
          </p>
        )}
        {!session.can_control && !isOver(session) && (
          <p>Only {session.started_by} or a senior officer can control this call.</p>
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

const PIECE_SECONDS = 1
/** Far enough back that both phones have delivered their sound. */
const DELAY_SECONDS = 3
const TOO_LATE_SECONDS = 9
const WAV_HEADER = 44

/** Plays both sides while the call goes on, a few seconds late. */
export function ListenButton({ code, heard, plain }: { code: string; heard: number; plain?: boolean }) {
  const [on, setOn] = useState(false)
  const [error, setError] = useState<string>()
  const now = useRef(heard)
  useEffect(() => {
    now.current = heard
  }, [heard])
  useEffect(() => {
    if (!on) return
    const context = new AudioContext()
    let left = false
    let at = Math.max(0, now.current - DELAY_SECONDS)
    let free = 0 // when the last piece will have been played
    const play = async () => {
      while (!left) {
        try {
          if (now.current - at > TOO_LATE_SECONDS) at = now.current - DELAY_SECONDS
          const sound = await api.liveSound(code, at, PIECE_SECONDS)
          if (left) return
          if (sound.byteLength > WAV_HEADER) {
            const buffer = await context.decodeAudioData(sound)
            const source = context.createBufferSource()
            source.buffer = buffer
            source.connect(context.destination)
            free = Math.max(free, context.currentTime + 0.05)
            source.start(free)
            free += buffer.duration
            at += buffer.duration
          }
          setError(undefined)
          const ahead = free - context.currentTime
          await new Promise((done) => setTimeout(done, Math.max(200, (ahead - 0.8) * 1000)))
        } catch (reason) {
          if (left) return
          setError(errorMessage(reason))
          await new Promise((done) => setTimeout(done, 1500))
        }
      }
    }
    play()
    return () => {
      left = true
      context.close()
    }
  }, [on, code])
  return (
    <>
      <Button
        variant="outline"
        size={plain ? 'sm' : undefined}
        className={plain ? undefined : 'border-navy-600 bg-transparent text-white hover:bg-navy-800'}
        aria-pressed={on}
        onClick={() => setOn((before) => !before)}
      >
        {on ? <Volume2 /> : <VolumeX />} {on ? 'Listening' : 'Listen'}
      </Button>
      {on && error && <span role="alert">The sound could not be loaded. {error}</span>}
    </>
  )
}
